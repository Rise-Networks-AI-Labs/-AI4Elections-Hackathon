"""python -m eri.demo [build | serve]: see eri/demo/__init__.py."""
from __future__ import annotations

import argparse
import os
import secrets
from pathlib import Path

from eri.demo import DEFAULT_OUT, build, is_built


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m eri.demo", description="Try Ẹ̀rí on a small sample archive.")
    p.add_argument("command", nargs="?", choices=["build", "serve"], default="build")
    p.add_argument("--out", type=Path, default=DEFAULT_OUT, help="folder for the sample (default: data/demo)")
    p.add_argument("--port", type=int, default=8000)
    a = p.parse_args(argv)

    if a.command == "build" or not is_built(a.out):
        print("Building the sample archive…")
        print(f"{len(build(a.out))} photos in {a.out / 'archive'}. Photos to check: {a.out / 'try'}")
    if a.command == "build":
        print("Next: python -m eri.demo serve")
        return

    # Set before the app is imported. The environment wins over .env, so the team's archive and keys stay out of it.
    key = secrets.token_urlsafe(12)
    os.environ.update(ERI_ARCHIVE=str(a.out / "archive"), ERI_UPLOADS=str(a.out / "uploads"),
                      ERI_REVIEWER_KEYS=f"demo:{key}", ERI_GUESTS="1",
                      ERI_SESSION_SECRET=secrets.token_urlsafe(32))
    import uvicorn

    print(f"\n  Open         http://127.0.0.1:{a.port}/app and press Continue as guest\n"
          f"  Reviewer key {key}   (optional, for this run only)\n"
          f"  Photos       {(a.out / 'try').resolve()}\n  Stop         Ctrl+C\n", flush=True)
    uvicorn.run("eri.api.main:app", host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
