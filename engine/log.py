"""Request log. It records what happened, never what was said or who said it.

log_request() deliberately has no parameter for message text, transcripts,
audio or sender IDs, so personal data cannot end up here by accident.
"""

from __future__ import annotations

import sqlite3
import sys
import threading
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (ts TEXT NOT NULL, channel TEXT NOT NULL, lang TEXT, card_id TEXT,
  score REAL, refused INTEGER NOT NULL, latency_ms INTEGER NOT NULL, error TEXT);
"""


class RequestLog:
    def __init__(self, path: str):
        self.path = str(path)
        self._lock = threading.Lock()
        self._conn: sqlite3.Connection | None = None
        try:
            self._conn = sqlite3.connect(self.path, check_same_thread=False)
            self._conn.execute(SCHEMA)
            self._conn.commit()
        except sqlite3.Error as exc:
            print(f"warning: request log unavailable ({exc})", file=sys.stderr)
            self._conn = None

    def log_request(
        self,
        channel: str,
        lang: str | None,
        card_id: str | None,
        score: float | None,
        refused: bool,
        latency_ms: int,
        error: str | None = None,
    ) -> None:
        """Record one request. Never raises."""
        try:
            ts = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
            with self._lock:
                if self._conn is None:
                    return
                self._conn.execute(
                    "INSERT INTO requests (ts, channel, lang, card_id, score, refused, latency_ms, error) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        ts,
                        str(channel),
                        lang,
                        card_id,
                        None if score is None else float(score),
                        1 if refused else 0,
                        int(latency_ms),
                        error,
                    ),
                )
                self._conn.commit()
        except Exception as exc:  # noqa: BLE001 - logging must never break a reply
            print(f"warning: could not write request log ({exc})", file=sys.stderr)

    def rows(self, limit: int = 100) -> list[dict]:
        with self._lock:
            if self._conn is None:
                return []
            cur = self._conn.execute("SELECT * FROM requests ORDER BY rowid DESC LIMIT ?", (int(limit),))
            names = [d[0] for d in cur.description]
            return [dict(zip(names, r)) for r in cur.fetchall()]

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
