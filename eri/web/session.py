"""Signed session cookies and CSRF tokens, standard library only.

The cookie holds the reviewer's name, an expiry time and a random CSRF secret, signed with HMAC-SHA256 using
ERI_SESSION_SECRET. The API key itself is never stored in the cookie, a URL or the page.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass

COOKIE = "eri_signin"       # was eri_session, limited to /app: /language and / never saw it, so don't reuse that name
MAX_AGE = 12 * 3600          # brief: sessions expire after 12 hours


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


@dataclass(frozen=True)
class Session:
    reviewer: str
    expires: int
    csrf: str


class Signer:
    def __init__(self, secret: str):
        if not secret:
            raise ValueError("a session secret is required")
        self._key = hashlib.sha256(("eri-session:" + secret).encode()).digest()

    def _sig(self, body: str) -> str:
        return _b64(hmac.new(self._key, body.encode(), hashlib.sha256).digest())

    def issue(self, reviewer: str, now: float | None = None) -> tuple[str, Session]:
        s = Session(reviewer=reviewer, expires=int((now or time.time()) + MAX_AGE), csrf=secrets.token_urlsafe(24))
        body = _b64(json.dumps({"r": s.reviewer, "e": s.expires, "c": s.csrf}, separators=(",", ":")).encode())
        return f"{body}.{self._sig(body)}", s

    def read(self, cookie: str | None, now: float | None = None) -> Session | None:
        if not cookie or cookie.count(".") != 1:
            return None
        body, sig = cookie.split(".")
        if not hmac.compare_digest(sig, self._sig(body)):
            return None
        try:
            d = json.loads(_unb64(body))
            s = Session(reviewer=str(d["r"]), expires=int(d["e"]), csrf=str(d["c"]))
        except (ValueError, KeyError, TypeError):
            return None
        if s.expires < (now or time.time()):
            return None
        return s


def csrf_ok(session: Session | None, token: str | None) -> bool:
    return bool(session and token) and hmac.compare_digest(session.csrf, token)
