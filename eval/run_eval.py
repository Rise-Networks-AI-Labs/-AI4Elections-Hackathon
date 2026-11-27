"""Evaluate the matcher: recall@1, recall@5, found, wrong match, false match rate.

    python -m eval.run_eval --archive data/archive --images data/images --negatives data/negatives

--images is the folder the archive was built from (filenames must match the manifest).
--sample N evaluates a seeded random sample of N archive items (spread across outlets), instead of
--limit N, which takes the first N in archive order.
--negatives holds images NOT in the archive. Keep same-article copies and the same
photo published by two outlets OUT of the negatives (model card A5).
"""
from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

from eri.matcher.archive import Archive
from eri.matcher.features import load_image
from eri.matcher.match import match

from .degrade import DEGRADATIONS, degrade

IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def evaluate(archive: Archive, images_dir: Path, negatives_dir: Path | None, limit: int | None = None,
             sample: int | None = None, seed: int = 0):
    items = [it for it in archive.items() if it.meta.get("file")]
    if sample and sample < len(items):
        items = sorted(random.Random(seed).sample(items, sample), key=lambda it: it.id)
    elif limit:
        items = items[:limit]
    stats = defaultdict(lambda: {"n": 0, "r1": 0, "r5": 0, "found": 0, "wrong": 0})
    for it in items:
        original = load_image(images_dir / it.meta["file"])
        for name in DEGRADATIONS:
            rep = match(archive, degrade(original, name), top=5)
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
        files = [p for p in sorted(negatives_dir.iterdir()) if p.suffix.lower() in IMG_EXT]
        labels = {p.name: match(archive, load_image(p))["label"] for p in files}
        hits = {k: v for k, v in labels.items() if v != "not_found"}
        strong = [k for k, v in hits.items() if v == "strong"]
        neg = {"n": len(files),
               "false_match_rate": len(hits) / len(files) if files else None,
               "false_strong_rate": len(strong) / len(files) if files else None,
               "matched": hits}
    return {"archive_size": len(archive), "evaluated_items": len(items), "degradations": table, "negatives": neg}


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
        print(f"negatives: {ng['n']}  false match (any): {ng['false_match_rate']:.0%}"
              f"  false strong: {ng['false_strong_rate']:.0%}  matched: {ng['matched']}")


if __name__ == "__main__":
    main()
