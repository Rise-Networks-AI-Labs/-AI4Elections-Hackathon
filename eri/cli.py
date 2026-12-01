"""Command line: build an archive and query it.

    python -m eri.cli build --manifest data/manifest.csv --images data/images --archive data/archive
    python -m eri.cli query path/to/suspicious.jpg --archive data/archive
    python -m eri.cli thumbs --images data/images --archive data/archive   # backfill thumbnails
"""
from __future__ import annotations

import argparse
import json
import time

from .matcher.archive import Archive
from .matcher.features import load_image
from .matcher.match import match


def main(argv=None):
    p = argparse.ArgumentParser(prog="eri")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--manifest", required=True)
    b.add_argument("--images", required=True)
    b.add_argument("--archive", default="data/archive")
    q = sub.add_parser("query")
    q.add_argument("image")
    q.add_argument("--archive", default="data/archive")
    q.add_argument("--top", type=int, default=5)
    t = sub.add_parser("thumbs", help="write missing thumbnails for an existing archive")
    t.add_argument("--images", required=True, help="the folder the archive was built from")
    t.add_argument("--archive", default="data/archive")
    a = p.parse_args(argv)

    if a.cmd == "build":
        n = Archive(a.archive).build_from_manifest(a.manifest, a.images)
        print(f"Built archive with {n} items at {a.archive}")
    elif a.cmd == "thumbs":
        c = Archive(a.archive).backfill_thumbnails(a.images)
        print(f"Thumbnails written: {c['written']}, already present: {c['already']}, "
              f"source image missing: {c['missing_image']}")
    else:
        t = time.perf_counter()
        report = match(Archive(a.archive), load_image(a.image), top=a.top)
        report["seconds"] = round(time.perf_counter() - t, 2)
        print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
