"""Evaluate the matcher: recall@1, recall@5, found, wrong match, false match rate.

Every rate comes with a Wilson 95% confidence interval ([low, high], key suffix `_ci`), and the same
queries are also run through a pHash/dHash-only baseline (`baseline`): rank archive items by the
smaller of the two hash distances and count an item as a match at distance <= MAX_HASH_DIST, the
same hash rule the full pipeline uses for `possible`. No ORB, no mirror search.

    python -m eval.run_eval --archive data/archive --images data/images --negatives data/negatives

--images is the folder the archive was built from (filenames must match the manifest).
--sample N evaluates a seeded random sample of N archive items (spread across outlets), instead of
--limit N, which takes the first N in archive order.
--negatives holds images NOT in the archive (subfolders are included). Keep same-article copies and
the same photo published by two outlets OUT of the negatives (model card A5): any negative within
pHash/dHash distance NEG_DUP_DIST of an archive item is left out and counted as `excluded`.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import time
from collections import defaultdict
from pathlib import Path

from eri.matcher.archive import Archive
from eri.matcher.features import load_image, normalise
from eri.matcher.hashing import dhash, hamming, phash
from eri.matcher.match import MAX_HASH_DIST, match

from .degrade import DEGRADATIONS, degrade

IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}
NEG_DUP_DIST = 4   # same threshold the collector uses for "the same photo"


def wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    """Wilson score interval for k successes in n trials (95% by default). None when n == 0."""
    if n == 0:
        return None
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)]


def _new_counts() -> dict:
    return {"n": 0, "r1": 0, "r5": 0, "found": 0, "wrong": 0}


def _rates(v: dict) -> dict:
    n = v["n"]
    out = {"n": n}
    for key, count in (("recall@1", "r1"), ("recall@5", "r5"), ("found", "found"), ("wrong_match", "wrong")):
        out[key] = v[count] / n
        out[f"{key}_ci"] = wilson(v[count], n)
    return out


def _all_row(stats: dict) -> dict:
    keys = ("n", "r1", "r5", "found", "wrong")
    return {k: sum(v[k] for v in stats.values()) for k in keys}


def hash_rank(archive: Archive, img, top: int = 5) -> list[tuple[int, int]]:
    """Baseline: [(item_id, hash distance)] of the nearest items by pHash/dHash, kept only when the
    distance is <= MAX_HASH_DIST."""
    n = normalise(img)
    ph, dh = phash(n), dhash(n)
    scored = sorted((min(hamming(ph, it.phash), hamming(dh, it.dhash)), it.id) for it in archive.items())
    return [(i, d) for d, i in scored[:top] if d <= MAX_HASH_DIST]


def _timed_match(archive, img, times, **kw):
    t = time.perf_counter()
    rep = match(archive, img, **kw)
    times.append(time.perf_counter() - t)
    return rep


def _near_copy(archive, img) -> bool:
    n = normalise(img)
    ph, dh = phash(n), dhash(n)
    return any(min(hamming(ph, it.phash), hamming(dh, it.dhash)) <= NEG_DUP_DIST for it in archive.items())


def evaluate(archive: Archive, images_dir: Path, negatives_dir: Path | None, limit: int | None = None,
             sample: int | None = None, seed: int = 0):
    items = [it for it in archive.items() if it.meta.get("file")]
    if sample and sample < len(items):
        items = sorted(random.Random(seed).sample(items, sample), key=lambda it: it.id)
    elif limit:
        items = items[:limit]
    stats, base = defaultdict(_new_counts), defaultdict(_new_counts)
    times: list[float] = []

    def tally(s: dict, ids: list[int], target: int) -> None:
        s["n"] += 1
        s["r1"] += bool(ids[:1] == [target])
        s["r5"] += target in ids[:5]
        if ids:
            s["found" if ids[0] == target else "wrong"] += 1

    for it in items:
        original = load_image(images_dir / it.meta["file"])
        for name in DEGRADATIONS:
            query = degrade(original, name)
            rep = _timed_match(archive, query, times, top=5)
            tally(stats[name], [c["item_id"] for c in rep["candidates"] if c["label"] != "not_found"], it.id)
            tally(base[name], [i for i, _ in hash_rank(archive, query)], it.id)

    table = {k: _rates(v) for k, v in stats.items()}
    baseline = {k: _rates(v) for k, v in base.items()}
    if stats:
        table["all"] = _rates(_all_row(stats))
        baseline["all"] = _rates(_all_row(base))

    neg = None
    if negatives_dir and negatives_dir.exists():
        files, excluded = [], []
        for p in sorted(negatives_dir.rglob("*")):
            if p.suffix.lower() in IMG_EXT:
                (excluded if _near_copy(archive, load_image(p)) else files).append(p)
        reports = {str(p.relative_to(negatives_dir)): _timed_match(archive, load_image(p), times) for p in files}
        labels = {k: r["label"] for k, r in reports.items()}
        hits = {k: v for k, v in labels.items() if v != "not_found"}
        strong = [k for k, v in hits.items() if v == "strong"]
        # Signals of the top candidate for each hit, so a person can check whether it is the same photo.
        signals = {k: {f: reports[k]["candidates"][0][f] for f in
                       ("item_id", "inliers", "spread", "hash_distance", "mirrored")} for k in hits}
        base_hits = sum(bool(hash_rank(archive, load_image(p), top=1)) for p in files)
        neg = {"n": len(files), "excluded_near_copies": len(excluded),
               "possible": sum(v == "possible" for v in hits.values()), "strong": len(strong),
               "false_match_rate": len(hits) / len(files) if files else None,
               "false_match_rate_ci": wilson(len(hits), len(files)),
               "false_strong_rate": len(strong) / len(files) if files else None,
               "false_strong_rate_ci": wilson(len(strong), len(files)),
               "baseline_false_match_rate": base_hits / len(files) if files else None,
               "baseline_false_match_rate_ci": wilson(base_hits, len(files)),
               "matched": hits, "matched_signals": signals}
    speed = {"queries": len(times), "mean_s": sum(times) / len(times), "max_s": max(times)} if times else None
    return {"archive_size": len(archive), "evaluated_items": len(items), "degradations": table,
            "baseline": {"method": f"pHash/dHash only, match at distance <= {MAX_HASH_DIST}",
                         "degradations": baseline},
            "negatives": neg, "seconds_per_query": speed}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--archive", default="data/archive")
    p.add_argument("--images", required=True)
    p.add_argument("--negatives")
    p.add_argument("--limit", type=int, help="first N archive items")
    p.add_argument("--sample", type=int, help="seeded random sample of N archive items")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", default="data/eval_results.json")
    a = p.parse_args(argv)
    res = evaluate(Archive(a.archive), Path(a.images), Path(a.negatives) if a.negatives else None, a.limit,
                   a.sample, a.seed)
    print(f"archive: {res['archive_size']} items, evaluated: {res['evaluated_items']}")
    Path(a.out).write_text(json.dumps(res, indent=2))
    def ci(v):
        return f"[{v[0]:.0%}-{v[1]:.0%}]" if v else "[n/a]"

    print("recall@1 with Wilson 95% interval; baseline = pHash/dHash only")
    print(f"{'degradation':12} {'R@1':>5} {'95% CI':>11} {'R@5':>5} {'found':>6} {'wrong':>6}"
          f" | {'base R@1':>8} {'95% CI':>11} {'base R@5':>8}")
    for k, v in res["degradations"].items():
        b = res["baseline"]["degradations"][k]
        print(f"{k:12} {v['recall@1']:5.0%} {ci(v['recall@1_ci']):>11} {v['recall@5']:5.0%} {v['found']:6.0%}"
              f" {v['wrong_match']:6.0%} | {b['recall@1']:8.0%} {ci(b['recall@1_ci']):>11} {b['recall@5']:8.0%}")
    if res["negatives"]:
        ng = res["negatives"]
        if ng["n"]:
            print(f"negatives: {ng['n']} (left out as near-copies of archive items: {ng['excluded_near_copies']})"
                  f"  false match (any): {ng['false_match_rate']:.1%} ({ng['possible']} possible, {ng['strong']}"
                  f" strong)  false strong: {ng['false_strong_rate']:.1%} {ci(ng['false_strong_rate_ci'])}"
                  f"  baseline false match: {ng['baseline_false_match_rate']:.1%}"
                  f" {ci(ng['baseline_false_match_rate_ci'])}  (file names in {a.out})")
    if res["seconds_per_query"]:
        sp = res["seconds_per_query"]
        print(f"seconds per query: mean {sp['mean_s']:.2f}, max {sp['max_s']:.2f} over {sp['queries']} queries"
              " (the first includes building the descriptor index)")


if __name__ == "__main__":
    main()
