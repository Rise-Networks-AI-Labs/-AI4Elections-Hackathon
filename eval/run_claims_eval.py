"""Evaluate caption and claim matching per language and per kind, baseline and main side by side.

    python -m eval.run_claims_eval --tune   # choose weight and thresholds on the TUNING split, write them
    python -m eval.run_claims_eval          # report on the TEST split only

Data (synthetic, committed): eval/claims/variants.csv (rewordings of the 16 claim families, in en, pcm and
mixed English-Pidgin), eval/claims/unseen.csv (claims that match no family). Families and unseen claims are
split 50/50 with a fixed seed; thresholds are chosen on the tuning half only and the test half is used only
for the reported numbers.

Per slice (language, kind): precision (top match is the right family, among the queries that got a match),
recall@1 (right family as a `strong` or `possible` top match, among all queries), F1, abstention
(`not_found` share) and wrong `strong` matches. On unseen claims: abstention, false match and false strong
rates. Rates come with a Wilson 95% interval; F1 has none.

baseline = wording (character 3-5-gram TF-IDF) only; main = meaning (sentence embeddings) + wording.
The organisers' true/false labels are not used anywhere.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
from collections import defaultdict
from pathlib import Path

import numpy as np

from eri.claims.embed import OnnxEmbedder, is_downloaded, model_dir
from eri.claims.match import THRESHOLDS_JSON, ClaimMatcher, label_for, load_thresholds

from .run_eval import wilson

HERE = Path(__file__).resolve().parent / "claims"
SEED = 0
WEIGHTS = [round(w * 0.1, 1) for w in range(11)]


# ---------- data and split ----------
def _read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_set(folder: Path = HERE) -> tuple[list[dict], list[dict]]:
    return _read(folder / "variants.csv"), _read(folder / "unseen.csv")


def split(variants: list[dict], unseen: list[dict], seed: int = SEED) -> dict:
    """Seeded 50/50 split of families (with all their variants) and of unseen claims."""
    fams = sorted({v["family_id"] for v in variants})
    random.Random(seed).shuffle(fams)
    tune_fams = set(fams[:len(fams) // 2])
    ids = sorted(u["unseen_id"] for u in unseen)
    random.Random(seed).shuffle(ids)
    tune_unseen = set(ids[:len(ids) // 2])
    return {
        "tuning_families": sorted(tune_fams),
        "test_families": sorted(set(fams) - tune_fams),
        "tune": ([v for v in variants if v["family_id"] in tune_fams],
                 [u for u in unseen if u["unseen_id"] in tune_unseen]),
        "test": ([v for v in variants if v["family_id"] not in tune_fams],
                 [u for u in unseen if u["unseen_id"] not in tune_unseen]),
    }


def drafts(variants: list[dict], unseen: list[dict]) -> int:
    return sum(r["review"].startswith("draft") for r in variants + unseen)


# ---------- scoring ----------
def top1(matcher: ClaimMatcher, signals, mode: str, weight: float) -> tuple[str, float]:
    c = matcher.rank("", top=1, mode=mode, weight=weight, signals=signals)[0]
    return c["family_id"], c["score"]


def _signals(matcher: ClaimMatcher, rows: list[dict], mode: str) -> list:
    return [matcher.signals(r["text"], mode) for r in rows]


def _ceil3(x: float) -> float:
    return math.ceil(x * 1000 + 1e-9) / 1000


def choose_thresholds(pos: list[tuple[str, float, str]], neg: list[float]) -> dict:
    """pos: (predicted family, score, true family) per positive query; neg: top score per unseen query.
    strong = just above the highest score of any wrong or unseen top match (no false strong on tuning);
    possible = the threshold <= strong with the best F1 (ties: the higher threshold)."""
    errors = [s for f, s, t in pos if f != t] + list(neg)
    strong = _ceil3(max(errors) + 1e-3) if errors else _ceil3(min(s for _, s, _ in pos))
    best = None
    for t in sorted({round(s, 3) for _, s, _ in pos} | {round(s, 3) for s in neg}):
        if t > strong:
            break
        correct = sum(f == tr and s >= t for f, s, tr in pos)
        predicted = sum(s >= t for _, s, _ in pos) + sum(s >= t for s in neg)
        p = correct / predicted if predicted else 0.0
        r = correct / len(pos)
        f1 = 2 * p * r / (p + r) if p + r else 0.0
        key = (round(f1, 6), t)
        if best is None or key >= best[0]:
            best = (key, t, f1, sum(s >= t for s in neg))
    possible = best[1] if best else strong
    return {"strong": strong, "possible": min(possible, strong),
            "tuning_f1": round(best[2], 4) if best else None,
            "tuning_unseen_matched": best[3] if best else None}


def tune(matcher: ClaimMatcher, variants: list[dict], unseen: list[dict], mode: str) -> dict:
    vs, us = _signals(matcher, variants, mode), _signals(matcher, unseen, mode)
    best = None
    for w in (WEIGHTS if mode == "main" else [0.0]):
        pos = [(*top1(matcher, s, mode, w), v["family_id"]) for s, v in zip(vs, variants, strict=True)]
        neg = [top1(matcher, s, mode, w)[1] for s in us]
        t = choose_thresholds(pos, neg)
        key = (t["tuning_f1"] or 0, -(t["tuning_unseen_matched"] or 0))
        if best is None or key > best[0]:
            best = (key, {"weight": w, **t})
    return best[1]


# ---------- evaluation ----------
def _counts() -> dict:
    return {"n": 0, "predicted": 0, "correct": 0, "wrong_strong": 0}


def _slice_rates(c: dict) -> dict:
    n, pred, ok = c["n"], c["predicted"], c["correct"]
    p = ok / pred if pred else None
    r = ok / n if n else None
    f1 = 2 * p * r / (p + r) if p and r else 0.0
    return {"n": n, "precision": p, "precision_ci": wilson(ok, pred), "recall@1": r, "recall@1_ci": wilson(ok, n),
            "f1": f1, "abstention": (n - pred) / n if n else None, "abstention_ci": wilson(n - pred, n),
            "wrong_strong": c["wrong_strong"]}


def evaluate(matcher: ClaimMatcher, variants: list[dict], unseen: list[dict], mode: str) -> dict:
    weight, strong, possible = matcher._params(mode)
    slices: dict[str, dict] = defaultdict(_counts)
    for v in variants:
        fam, score = top1(matcher, matcher.signals(v["text"], mode), mode, weight)
        label = label_for(score, strong, possible)
        for key in ("all", f"language={v['language']}", f"kind={v['kind']}"):
            c = slices[key]
            c["n"] += 1
            c["predicted"] += label != "not_found"
            c["correct"] += label != "not_found" and fam == v["family_id"]
            c["wrong_strong"] += label == "strong" and fam != v["family_id"]
    neg: dict[str, dict] = defaultdict(lambda: {"n": 0, "matched": 0, "strong": 0})
    for u in unseen:
        label = label_for(top1(matcher, matcher.signals(u["text"], mode), mode, weight)[1], strong, possible)
        for key in ("all", f"language={u['language']}"):
            neg[key]["n"] += 1
            neg[key]["matched"] += label != "not_found"
            neg[key]["strong"] += label == "strong"
    unseen_rates = {k: {"n": c["n"], "abstention": (c["n"] - c["matched"]) / c["n"],
                        "abstention_ci": wilson(c["n"] - c["matched"], c["n"]),
                        "false_match_rate": c["matched"] / c["n"], "false_match_rate_ci": wilson(c["matched"], c["n"]),
                        "false_strong_rate": c["strong"] / c["n"], "false_strong_rate_ci": wilson(c["strong"], c["n"])}
                    for k, c in neg.items()}
    order = sorted(slices, key=lambda k: (k != "all", not k.startswith("language"), k))
    return {"weight": weight, "strong": strong, "possible": possible,
            "slices": {k: _slice_rates(slices[k]) for k in order}, "unseen": unseen_rates}


def _matcher(baseline_only: bool) -> ClaimMatcher:
    if not baseline_only and is_downloaded():
        return ClaimMatcher(embedder=OnnxEmbedder(), cache_dir=model_dir() / "cache")
    return ClaimMatcher()


# ---------- printing ----------
def _pct(x) -> str:
    return "  n/a" if x is None else f"{x:5.0%}"


def _ci(v) -> str:
    return "[n/a]" if not v else f"[{v[0]:.0%}-{v[1]:.0%}]"


def print_table(res: dict) -> None:
    modes = [m for m in ("main", "baseline") if m in res["results"]]
    print("Test split only. Precision / recall@1 with Wilson 95% intervals. "
          "main = meaning + wording, baseline = wording only.")
    head = f"{'slice':22} {'n':>4}"
    for m in modes:
        head += f" | {m + ' P':>10} {'95% CI':>11} {'R@1':>5} {'95% CI':>11} {'F1':>5} {'abst':>5} {'wrong strong':>4}"
    print(head)
    for k in res["results"][modes[0]]["slices"]:
        row = f"{k:22} {res['results'][modes[0]]['slices'][k]['n']:4d}"
        for m in modes:
            s = res["results"][m]["slices"][k]
            row += (f" | {_pct(s['precision']):>10} {_ci(s['precision_ci']):>11} {_pct(s['recall@1'])}"
                    f" {_ci(s['recall@1_ci']):>11} {s['f1']:5.2f} {_pct(s['abstention'])} {s['wrong_strong']:>12d}")
        print(row)
    print("\nUnseen claims (should be not_found): abstention, false match rate, false strong rate")
    for k in res["results"][modes[0]]["unseen"]:
        row = f"{k:22} {res['results'][modes[0]]['unseen'][k]['n']:4d}"
        for m in modes:
            u = res["results"][m]["unseen"][k]
            row += (f" | {m}: abst {_pct(u['abstention'])} {_ci(u['abstention_ci'])}"
                    f" false match {_pct(u['false_match_rate'])} {_ci(u['false_match_rate_ci'])}"
                    f" false strong {_pct(u['false_strong_rate'])}")
        print(row)
    for m in modes:
        r = res["results"][m]
        print(f"{m}: weight {r['weight']}, strong >= {r['strong']}, possible >= {r['possible']}")


def main(argv=None) -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--tune", action="store_true", help="choose weight and thresholds on the tuning split")
    p.add_argument("--baseline-only", action="store_true", help="skip the embedding model")
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--thresholds", default=str(THRESHOLDS_JSON))
    p.add_argument("--out", default="data/claims_eval_results.json")
    a = p.parse_args(argv)

    variants, unseen = load_set()
    sp = split(variants, unseen, a.seed)
    n_draft = drafts(variants, unseen)
    if n_draft:
        print(f"NOTE: {n_draft} Pidgin/mixed rows are still drafts (not reviewed by a native speaker). "
              "Results are provisional.")
    matcher = _matcher(a.baseline_only)
    modes = ["main", "baseline"] if matcher.mode == "main" else ["baseline"]
    if matcher.mode != "main":
        print("Embedding model not found (python -m eri.claims download): baseline only.")

    if a.tune:
        old = load_thresholds(Path(a.thresholds))
        new = {"tuned": True,
               "note": "Chosen on the tuning split by python -m eval.run_claims_eval --tune",
               "seed": a.seed, "tuning_families": sp["tuning_families"],
               "draft_rows_at_tuning": n_draft,
               "main": old["main"], "baseline": old["baseline"]}
        for m in modes:
            new[m] = tune(matcher, *sp["tune"], m)
            print(f"tuned {m}: {new[m]}")
        Path(a.thresholds).write_text(json.dumps(new, indent=2) + "\n")
        print(f"written to {a.thresholds}")
        matcher.thresholds = new

    res = {"seed": a.seed, "test_families": sp["test_families"], "draft_rows": n_draft,
           "test_queries": len(sp["test"][0]), "test_unseen": len(sp["test"][1]),
           "thresholds_tuned": bool(matcher.thresholds.get("tuned")),
           "results": {m: evaluate(matcher, *sp["test"], m) for m in modes}}
    print_table(res)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2, default=lambda x: float(x) if isinstance(x, np.floating) else x))
    print(f"\nfull results in {out}")


if __name__ == "__main__":
    main()
