"""Command line for claim matching.

    python -m eri.claims download            # once: fetch the embedding model (about 470 MB) into ERI_MODELS
    python -m eri.claims query "some text"   # print the report as JSON
"""
from __future__ import annotations

import argparse
import json

from eri.config import load_env


def main(argv=None) -> None:
    load_env()
    p = argparse.ArgumentParser(prog="python -m eri.claims")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("download", help="download the embedding model once")
    q = sub.add_parser("query", help="match a text against the known claims")
    q.add_argument("text")
    a = p.parse_args(argv)
    if a.cmd == "download":
        from .embed import download
        print(f"model saved in {download()}")
    else:
        from .match import default_matcher
        print(json.dumps(default_matcher().match(a.text), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
