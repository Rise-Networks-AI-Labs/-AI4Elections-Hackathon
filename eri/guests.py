"""Guest access: anyone may try Ẹ̀rí without a reviewer key, on the sample archive only (python -m eri.demo).

Off unless ERI_GUESTS=1 *and* the archive is marked as a sample, so the fact-check archive can't be opened to the
public by a wrong setting. A guest is a random name in the signed session cookie: no account, email or profile.
Guests see only their own checks, nobody else sees theirs, and eri.retention deletes everything about them after
24 hours (or when they sign out).
"""
from __future__ import annotations

import os
import secrets

PREFIX = "guest-"          # no reviewer key can use a name that starts with this


def wanted() -> bool:
    return os.getenv("ERI_GUESTS", "").strip().lower() in ("1", "true", "yes", "on")


def new_name() -> str:
    return PREFIX + secrets.token_hex(4)


def is_guest(name: str | None) -> bool:
    return bool(name) and name.startswith(PREFIX)


def can_see(viewer: str, submitter: str) -> bool:
    """Reviewers share their reports with each other. A guest's report is visible to that guest only."""
    return viewer == submitter or not (is_guest(viewer) or is_guest(submitter))
