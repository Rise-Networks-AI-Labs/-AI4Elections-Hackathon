"""24-hour deletion of uploads (model card B5). Run on a schedule, e.g. hourly cron:

    0 * * * *  cd /path/to/eri && .venv/bin/python -m eri.retention

A reviewer 'saves' an upload by moving it into data/uploads/saved/, which is skipped.
Guests (eri.guests) keep nothing: their reports and practice decisions go after the same 24 hours. With guest access
on, the app also runs this by itself every few minutes (`keep_clean`).
"""
from __future__ import annotations

import logging
import os
import sqlite3
import threading
import time
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from eri.config import load_env
from eri.guests import PREFIX, is_guest

load_env()

ARCHIVE_DB = Path(os.getenv("ERI_ARCHIVE", "data/archive")) / "archive.db"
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


def _delete_reports(db: sqlite3.Connection, uploads: Path, ids: list[str]) -> int:
    for rid in ids:
        for ext in ("bin", "txt"):
            (uploads / f"{rid}.{ext}").unlink(missing_ok=True)
        db.execute("DELETE FROM audit_log WHERE report_id=?", (rid,))
        db.execute("DELETE FROM reports WHERE id=?", (rid,))
    db.commit()
    return len(ids)


def purge_guests(archive_db: Path = ARCHIVE_DB, uploads: Path = UPLOADS, max_age_hours: float = MAX_AGE_HOURS,
                 now: float | None = None) -> int:
    """Delete guests' reports, uploads and practice decisions older than the limit. Reviewers' are never touched."""
    if not archive_db.is_file():
        return 0
    cutoff = datetime.fromtimestamp((now or time.time()) - max_age_hours * 3600, UTC).isoformat(timespec="seconds")
    with closing(sqlite3.connect(archive_db)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='reports'").fetchone():
            return 0
        ids = [r[0] for r in db.execute("SELECT id FROM reports WHERE substr(reviewer, 1, ?)=? AND created_at<?",
                                        (len(PREFIX), PREFIX, cutoff))]
        return _delete_reports(db, uploads, ids)


def forget_guest(name: str, archive_db: Path, uploads: Path) -> int:
    """Delete everything one guest sent, at once (they signed out)."""
    if not is_guest(name):
        raise ValueError("only a guest's reports can be deleted this way")
    with closing(sqlite3.connect(archive_db)) as db:
        ids = [r[0] for r in db.execute("SELECT id FROM reports WHERE reviewer=?", (name,))]
        return _delete_reports(db, uploads, ids)


def keep_clean(archive_db: Path, uploads: Path, stop: threading.Event, every_s: float = 600) -> None:
    """Run both deletions now and every few minutes until `stop` is set."""
    while True:
        try:
            purge(uploads)
            purge_guests(archive_db, uploads)
        except (OSError, sqlite3.Error):
            logging.getLogger("eri.retention").exception("deletion failed; trying again later")
        if stop.wait(every_s):
            return


if __name__ == "__main__":
    print("removed:", purge())
    print("guest reports removed:", purge_guests())
