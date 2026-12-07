"""Simple limits for a site open to the public. Counts live in memory only and are forgotten when their time is up,
so no address or name is written down. They are per process: run one worker."""
from __future__ import annotations

import threading
import time
from collections import deque

from starlette.responses import PlainTextResponse, RedirectResponse
from starlette.types import ASGIApp, Receive, Scope, Send

MAX_KEYS = 20_000


class Window:
    """At most `limit` events per key in any `seconds`."""

    def __init__(self, limit: int, seconds: float):
        self.limit, self.seconds = limit, seconds
        self._seen: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> deque[float]:
        q = self._seen.get(key, deque())
        while q and q[0] <= now - self.seconds:
            q.popleft()
        return q

    def full(self, key: str, now: float | None = None) -> bool:
        with self._lock:
            return len(self._recent(key, time.monotonic() if now is None else now)) >= self.limit

    def add(self, key: str, now: float | None = None) -> bool:
        """Count one event. False, and not counted, when the key is already at its limit."""
        now = time.monotonic() if now is None else now
        with self._lock:
            if key not in self._seen and len(self._seen) >= MAX_KEYS:
                self._seen = {k: q for k in list(self._seen) if (q := self._recent(k, now))}
                if len(self._seen) >= MAX_KEYS:
                    return False
            q = self._recent(key, now)
            if len(q) >= self.limit:
                return False
            q.append(now)
            self._seen[key] = q
            return True


class BodyLimit:
    """Refuse a request body that is far too large before any of it is read."""

    def __init__(self, app: ASGIApp, max_bytes: int):
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers = dict(scope["headers"])
            length = headers.get(b"content-length", b"")
            refuse = None
            if b"transfer-encoding" in headers:
                refuse = PlainTextResponse("Content-Length is required", 411)
            elif length and (not length.isdigit() or int(length) > self.max_bytes):
                refuse = (RedirectResponse("/app/check?e=err_too_big", 303) if scope["path"] == "/app/check/photo"
                          else PlainTextResponse("Request too large", 413))
            if refuse:
                return await refuse(scope, receive, send)
        await self.app(scope, receive, send)
