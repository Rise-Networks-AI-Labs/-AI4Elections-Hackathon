"""TF-IDF matcher: finds the card whose question or paraphrase is closest to the user's text.

It only ranks cards. It never writes text, and it always returns its best
guess; the refusal threshold is applied in engine.reply.

MATCHER picks the implementation (build_matcher): `tfidf` is this file's
Matcher (v0); `embed` is matcher v1, EmbeddingMatcher in engine/match_embed.py.
v1 must keep the same interface:

    EmbeddingMatcher(store, langs=LANGS, variants=None, exclude=None)
    .languages -> list[str]
    .best(text, lang=None, langs=None) -> Match | None

where `exclude` holds (card_id, lang, normalized_text) keys to leave out (used
by scripts/choose_threshold.py), and Match.score runs from 0.0 to 1.0.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from engine import LANGS
from engine.cards import CardStore
from engine.normalize import normalize

# "no" and "not" are deliberately kept: "I no get PVC" depends on them.
STOP_WORDS = frozenset(
    """
    a an the is are am was were be been i me my mine you your we our they their he she it its this that these those
    to of in on at for with from by about and or but if so then than do does did done can could should would will
    shall may might must have has had get got what when where who whom which why how please still just also any some
    there here tell say talk know pls plz wetin dey na go fit una abeg wey don e dem am make o oh sef abi ehn nah oya
    """.split()
)


@dataclass(frozen=True)
class Match:
    card_id: str
    lang: str
    score: float
    matched_text: str


class _Index:
    def __init__(self, texts: list[str], card_ids: list[str]):
        self.texts = texts
        self.card_ids = card_ids
        self.char = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True)
        self.char_matrix = self.char.fit_transform(texts)
        self.word = TfidfVectorizer(
            analyzer="word",
            ngram_range=(1, 2),
            sublinear_tf=True,
            token_pattern=r"(?u)\b\w+\b",
            stop_words=sorted(STOP_WORDS),
        )
        try:
            self.word_matrix = self.word.fit_transform(texts)
        except ValueError:  # every text is stop words: disable the word view
            self.word = None
            self.word_matrix = None

    def best(self, query: str) -> tuple[str, float, str]:
        scores = linear_kernel(self.char.transform([query]), self.char_matrix).ravel()
        if self.word is not None:
            word_scores = linear_kernel(self.word.transform([query]), self.word_matrix).ravel()
            scores = 0.5 * scores + 0.5 * word_scores
        i = int(np.argmax(scores))
        return self.card_ids[i], float(scores[i]), self.texts[i]


def build_matcher(kind: str, store: CardStore, langs=LANGS, variants: dict | None = None, exclude: set | None = None):
    """The matcher named by MATCHER: `tfidf` (v0) or `embed` (v1)."""
    if kind == "tfidf":
        return Matcher(store, langs=langs, variants=variants, exclude=exclude)
    if kind == "embed":
        try:
            from engine.match_embed import EmbeddingMatcher
        except ModuleNotFoundError as exc:
            if exc.name != "engine.match_embed":
                raise
            from engine.config import ConfigError

            raise ConfigError(
                "MATCHER=embed needs matcher v1 (EmbeddingMatcher in engine/match_embed.py), "
                "which isn't in this build yet. Use MATCHER=tfidf."
            ) from exc
        return EmbeddingMatcher(store, langs=langs, variants=variants, exclude=exclude)
    raise ValueError(f"unknown matcher {kind!r}")


class Matcher:
    def __init__(self, store: CardStore, langs=LANGS, variants: dict | None = None, exclude: set | None = None):
        self.variants = variants or {}
        exclude = exclude or set()
        self.indexes: dict[str, _Index] = {}
        for lang in langs:
            texts: list[str] = []
            ids: list[str] = []
            seen: set[tuple[str, str]] = set()
            for card, entry in store.usable_entries(lang):
                if card.kind == "cant_confirm":
                    continue
                for raw in entry.texts:
                    text = normalize(raw, self.variants)
                    if not text or (card.card_id, lang, text) in exclude or (card.card_id, text) in seen:
                        continue
                    seen.add((card.card_id, text))
                    texts.append(text)
                    ids.append(card.card_id)
            if texts:
                self.indexes[lang] = _Index(texts, ids)

    @property
    def languages(self) -> list[str]:
        return list(self.indexes)

    def best(self, text: str, lang: str | None = None, langs=None) -> Match | None:
        query = normalize(text or "", self.variants)
        if not query:
            return None
        if lang is not None:
            candidates = [lang]
        elif langs is not None:
            candidates = list(langs)
        else:
            candidates = list(self.indexes)
        best: Match | None = None
        for candidate in candidates:
            index = self.indexes.get(candidate)
            if index is None:
                continue
            card_id, score, matched = index.best(query)
            if best is None or score > best.score:
                best = Match(card_id, candidate, score, matched)
        return best
