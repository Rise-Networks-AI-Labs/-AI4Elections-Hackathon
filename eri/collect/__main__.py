"""Collect the archive from public election fact-checks.

    python -m eri.collect --outlets dubawa,cdd,icir,thecable,roundcheck --since 2023-01-01 \
        --max-articles 300 --out data [--dry-run]

Then build:
    python -m eri.cli build --manifest data/manifest.csv --images data/images --archive data/archive
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .collector import OutletStats, run
from .http import PoliteClient
from .sources import DEFAULT_TERMS, make_sources

ALL_OUTLETS = "dubawa,cdd,icir,thecable,roundcheck"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m eri.collect", description=__doc__.split("\n")[0])
    p.add_argument("--outlets", default=ALL_OUTLETS, help=f"comma separated (default: {ALL_OUTLETS})")
    p.add_argument("--since", default="2023-01-01", type=date.fromisoformat, help="YYYY-MM-DD")
    p.add_argument("--until", type=date.fromisoformat, help="YYYY-MM-DD, inclusive (default: no end date)")
    p.add_argument("--max-articles", type=int, default=300, help="per outlet")
    p.add_argument("--out", default="data", type=Path)
    p.add_argument("--terms", default=",".join(DEFAULT_TERMS), help="comma separated search terms")
    p.add_argument("--dry-run", action="store_true", help="list articles and counts; download nothing")
    a = p.parse_args(argv)

    client = PoliteClient()
    sources = make_sources(client)
    outlets = [o.strip() for o in a.outlets.split(",") if o.strip()]
    unknown = [o for o in outlets if o not in sources]
    if unknown:
        p.error(f"unknown outlet(s): {', '.join(unknown)}. Known: {', '.join(sources)}")
    terms = [t.strip() for t in a.terms.split(",") if t.strip()]
    try:
        results = run(sources, outlets, terms, a.since, a.max_articles, a.out, client, dry_run=a.dry_run,
                      until=a.until)
    except KeyboardInterrupt:
        print("\nStopped. Progress so far is saved; rerun the same command to resume.", file=sys.stderr)
        return 130
    finally:
        client.close()

    print(f"\n{'DRY RUN: ' if a.dry_run else ''}summary (since {a.since}"
          f"{f' until {a.until}' if a.until else ''}, max {a.max_articles} per outlet, "
          f"{client.requests} requests)")
    for name, r in results.items():
        if isinstance(r, str):
            print(f"  {name:<11} skipped: {r}")
        elif a.dry_run:
            print(f"  {name:<11} articles found: {r.found}  new: {r.new}" + (f"  errors: {len(r.errors)}"
                                                                              if r.errors else ""))
        else:
            assert isinstance(r, OutletStats)
            print(f"  {name:<11} articles: {r.new} new of {r.found}  images saved: {r.images_saved}  skipped: "
                  f"{r.skipped_small} small, {r.skipped_duplicate} duplicate, {r.skipped_other} other"
                  + (f"  errors: {len(r.errors)}" if r.errors else "")
                  + (f"\n      {r.titles_to_check} row(s) still have a verdict word mid-title; review them in the"
                     " manifest" if r.titles_to_check else ""))
        for e in (r.errors if isinstance(r, OutletStats) else [])[:5]:
            print(f"      {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
