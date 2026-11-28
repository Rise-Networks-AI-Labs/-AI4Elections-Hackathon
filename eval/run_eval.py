"""Evaluate the matcher: recall@1, recall@5, found, wrong match, false match rate.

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
import random
import time
from collections import defaultdict
from pathlib import Path

from eri.matcher.archive import Archive
from eri.matcher.features import load_image, normalise
from eri.matcher.hashing import dhash, hamming, phash
from eri.matcher.match import match

from .degrade import DEGRADATIONS, degrade

IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}
NEG_DUP_DIST = 4   # same threshold the collector uses for "the same photo"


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
    stats = defaultdict(lambda: {"n": 0, "r1": 0, "r5": 0, "found": 0, "wrong": 0})
    times: list[float] = []
    for it in items:
        original = load_image(images_dir / it.meta["file"])
        for name in DEGRADATIONS:
            rep = _timed_match(archive, degrade(original, name), times, top=5)
            ids = [c["item_id"] for c in rep["candidates"] if c["label"] != "not_found"]
            s = stats[name]
            s["n"] += 1
            s["r1"] += bool(ids[:1] == [it.id])
            s["r5"] += it.id in ids[:5]
            if rep["label"] != "not_found":
                s["found" if ids[0] == it.id else "wrong"] += 1

    table = {k: {"n": v["n"], "recall@1": v["r1"] / v["n"], "recall@5": v["r5"] / v["n"],
                 "found": v["found"] / v["n"], "wrong_match": v["wrong"] / v["n"]}
             for k, v in stats.items()}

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
        neg = {"n": len(files), "excluded_near_copies": len(excluded),
               "possible": sum(v == "possible" for v in hits.values()), "strong": len(strong),
               "false_match_rate": len(hits) / len(files) if files else None,
               "false_strong_rate": len(strong) / len(files) if files else None,
               "matched": hits, "matched_signals": signals}
    speed = {"queries": len(times), "mean_s": sum(times) / len(times), "max_s": max(times)} if times else None
    return {"archive_size": len(archive), "evaluated_items": len(items), "degradations": table, "negatives": neg,
            "seconds_per_query": speed}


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
    print(f"{'degradation':12} {'R@1':>6} {'R@5':>6} {'found':>6} {'wrong':>6}")
    for k, v in res["degradations"].items():
        print(f"{k:12} {v['recall@1']:6.0%} {v['recall@5']:6.0%} {v['found']:6.0%} {v['wrong_match']:6.0%}")
    if res["negatives"]:
        ng = res["negatives"]
        if ng["n"]:
            print(f"negatives: {ng['n']} (left out as near-copies of archive items: {ng['excluded_near_copies']})"
                  f"  false match (any): {ng['false_match_rate']:.1%} ({ng['possible']} possible, {ng['strong']}"
                  f" strong)  false strong: {ng['false_strong_rate']:.1%}  (file names in {a.out})")
    if res["seconds_per_query"]:
        sp = res["seconds_per_query"]
        print(f"seconds per query: mean {sp['mean_s']:.2f}, max {sp['max_s']:.2f} over {sp['queries']} queries"
              " (the first includes building the descriptor index)")


if __name__ == "__main__":
    main()
