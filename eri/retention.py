"""24-hour deletion of uploads (model card B5). Run on a schedule, e.g. hourly cron:

    0 * * * *  cd /path/to/eri && .venv/bin/python -m eri.retention

A reviewer 'saves' an upload by moving it into data/uploads/saved/, which is skipped.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

from eri.config import load_env

load_env()

UPLOADS = Path(os.getenv("ERI_UPLOADS", "data/uploads"))
MAX_AGE_HOURS = float(os.getenv("ERI_UPLOAD_MAX_AGE_HOURS", "24"))


def purge(uploads: Path = UPLOADS, max_age_hours: float = MAX_AGE_HOURS, now: float | None = None) -> list[str]:
    now = now or time.time()
    removed = []
    if not uploads.exists():
        return removed
    for p in uploads.iterdir():
        if p.is_file() and now - p.stat().st_mtime > max_age_hours * 3600:
            p.unlink()
            removed.append(p.name)
    return removed


if __name__ == "__main__":
    print("removed:", purge())
