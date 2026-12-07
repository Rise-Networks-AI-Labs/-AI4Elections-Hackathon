"""One SQLite connection per thread.

The web app answers requests in several threads. Threads that share a connection also share its prepared statements,
so two equal queries at the same moment can return each other's rows, or none. Each thread gets its own instead.
"""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path


class ThreadDB:
    def __init__(self, path: str | Path, row_factory=None):
        self._path = str(Path(path).resolve())
        self._row_factory = row_factory
        self._local = threading.local()

    @property
    def _con(self) -> sqlite3.Connection:
        con = getattr(self._local, "con", None)
        if con is None:
            con = sqlite3.connect(self._path, timeout=15, check_same_thread=False)   # closed when the thread ends
            con.row_factory = self._row_factory
            self._local.con = con
        return con

    def execute(self, sql: str, args=()) -> sqlite3.Cursor:
        return self._con.execute(sql, args)

    def executemany(self, sql: str, args) -> sqlite3.Cursor:
        return self._con.executemany(sql, args)

    def executescript(self, sql: str) -> sqlite3.Cursor:
        return self._con.executescript(sql)

    def commit(self) -> None:
        self._con.commit()

    def rollback(self) -> None:
        self._con.rollback()
