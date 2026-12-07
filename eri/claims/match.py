"""Caption and claim matching: which known claims does a text most resemble?

Two signals per candidate, always shown separately:
- wording similarity: cosine similarity of character 3-5-gram TF-IDF vectors (robust to typos and
  shorthand; this alone is the baseline);
- meaning similarity: cosine similarity of multilingual sentence embeddings (robust to paraphrase and to
  English-Pidgin code-switching).

Candidates are ranked, and labelled, by `weight * meaning + (1 - weight) * wording`, with the weight and the
two thresholds read from thresholds.json (chosen on the tuning split by `python -m eval.run_claims_eval
--tune`). Without the embedding model the matcher runs wording-only with the baseline thresholds, and the
report says so.

Labels: strong / possible / not_found. The organisers' true/false labels are not loaded and never shown.
Not found reads "No close match among N known claims." and never implies the claim is new or accurate.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

import numpy as np

from ..wording import strip_verdict
from .known import SOURCE, KnownClaim, load_known

NOTE = "This tool reports evidence. A person decides."
THRESHOLDS_JSON = Path(__file__).resolve().parent / "thresholds.json"
MAX_CHARS = 2000


class Embedder(Protocol):
    name: str

    def encode(self, texts: list[str]) -> np.ndarray: ...


def load_thresholds(path: Path = THRESHOLDS_JSON) -> dict:
    return json.loads(Path(path).read_text())


def label_for(score: float, strong: float, possible: float) -> str:
    if score >= strong:
        return "strong"
    if score >= possible:
        return "possible"
    return "not_found"


class ClaimMatcher:
    def __init__(self, known: Sequence[KnownClaim] | None = None, embedder: Embedder | None = None,
                 thresholds: dict | None = None, cache_dir: Path | None = None):
        self.known = list(known if known is not None else load_known())
        self.texts = [k.text for k in self.known]
        self.families = sorted({k.family_id for k in self.known})
        self.embedder = embedder
        self.thresholds = thresholds or load_thresholds()
        from sklearn.feature_extraction.text import TfidfVectorizer  # slow to load; photo checks don't need it

        self.tfidf = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True, sublinear_tf=True)
        self._tf = self.tfidf.fit_transform(self.texts)
        self._emb = self._known_embeddings(cache_dir) if embedder is not None else None

    def _known_embeddings(self, cache_dir: Path | None) -> np.ndarray:
        key = hashlib.sha256(("\n".join(self.texts) + self.embedder.name).encode()).hexdigest()[:16]
        cache = cache_dir / f"known_{key}.npy" if cache_dir else None
        if cache and cache.is_file():
            return np.load(cache)
        emb = self.embedder.encode(self.texts)
        if cache:
            cache.parent.mkdir(parents=True, exist_ok=True)
            np.save(cache, emb)
        return emb

    @property
    def mode(self) -> str:
        return "main" if self._emb is not None else "baseline"

    def _params(self, mode: str | None) -> tuple[float, float, float]:
        mode = mode or self.mode
        t = self.thresholds[mode]
        return (t["weight"] if mode == "main" else 0.0), t["strong"], t["possible"]

    def signals(self, text: str, mode: str | None = None) -> tuple[np.ndarray, np.ndarray]:
        """(wording, meaning) similarity of `text` to every known text. Meaning is zeros in baseline mode."""
        wording = (self._tf @ self.tfidf.transform([text]).T).toarray().ravel()
        if (mode or self.mode) == "main" and self._emb is not None:
            meaning = self._emb @ self.embedder.encode([text])[0]
        else:
            meaning = np.zeros(len(self.texts))
        return wording, meaning

    def rank(self, text: str, top: int = 5, mode: str | None = None, weight: float | None = None,
             signals: tuple[np.ndarray, np.ndarray] | None = None) -> list[dict]:
        """Best known text per family, best family first."""
        w_default, _, _ = self._params(mode)
        w = w_default if weight is None else weight
        wording, meaning = signals if signals is not None else self.signals(text, mode)
        score = w * meaning + (1 - w) * wording
        best: dict[str, int] = {}
        for i in np.argsort(-score):
            best.setdefault(self.known[i].family_id, int(i))
            if len(best) == len(self.families):
                break
        order = sorted(best.values(), key=lambda i: -score[i])[:top]
        out = []
        for i in order:
            k = self.known[i]
            c = {"family_id": k.family_id, "claim_id": k.claim_id, "text": strip_verdict(k.text),
                 "score": float(score[i]),
                 "meaning_similarity": round(float(meaning[i]), 3) if (mode or self.mode) == "main" else None,
                 "wording_similarity": round(float(wording[i]), 3)}
            if k.fact_check_url:
                c["fact_check_url"] = k.fact_check_url
            out.append(c)
        return out

    def match(self, text: str, top: int = 5) -> dict:
        text = (text or "").strip()[:MAX_CHARS]
        _, strong, possible = self._params(None)
        cands = self.rank(text, top=top) if text else []
        for c in cands:
            c["label"] = label_for(c.pop("score"), strong, possible)
        n = len(self.known)
        label = cands[0]["label"] if cands else "not_found"
        if label == "not_found":
            summary = (f"No close match among {n} known claims. "
                       "This says nothing about whether the claim is new or accurate.")
        else:
            c = cands[0]
            lead = "Closely resembles a known claim" if label == "strong" else "Possibly resembles a known claim"
            summary = f"{lead} ({c['family_id']}): \"{c['text']}\""
        method = ("meaning and wording similarity" if self.mode == "main"
                  else "wording similarity only (the embedding model is not installed)")
        return {
            "kind": "claim",
            "label": label,
            "summary": summary,
            "known_claims": n,
            "known_families": len(self.families),
            "known_claims_source": SOURCE["name"],
            "known_claims_updated_at": SOURCE["updated_at"],
            "method": method,
            "thresholds_tuned": bool(self.thresholds.get("tuned")),
            "candidates": cands,
            "note": NOTE,
        }


def default_matcher() -> ClaimMatcher:
    """The matcher the API and CLI use: embeddings when the model is downloaded, otherwise baseline."""
    from .embed import OnnxEmbedder, is_downloaded, model_dir

    if is_downloaded():
        return ClaimMatcher(embedder=OnnxEmbedder(), cache_dir=model_dir() / "cache")
    return ClaimMatcher()
