"""Run the Telegram bot (long polling). Start the API first:

    uvicorn eri.api.main:app
    python -m eri.bot

Settings come from .env: TELEGRAM_BOT_TOKEN, ERI_API_URL, ERI_BOT_USERS, ERI_REVIEWER_KEYS, and optionally
ERI_PUBLIC_URL (the web review screen; replies link to it when set).
"""
from __future__ import annotations

import logging
import os
import sys

from eri.config import load_env

from .bot import Config, parse_keys, parse_users, run


def main() -> int:
    load_env()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)   # its request lines include the bot token
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    users = parse_users(os.getenv("ERI_BOT_USERS", ""))
    keys = parse_keys(os.getenv("ERI_REVIEWER_KEYS", ""))
    problems = []
    if not token:
        problems.append("TELEGRAM_BOT_TOKEN is empty (get one from @BotFather)")
    if not users:
        problems.append("ERI_BOT_USERS is empty (format: telegram_user_id:reviewer_name)")
    missing = sorted({n for n in users.values() if n not in keys})
    if missing:
        problems.append(f"no ERI_REVIEWER_KEYS entry for: {', '.join(missing)}")
    if problems:
        print("Cannot start the bot:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 2
    cfg = Config(token=token, api_url=os.getenv("ERI_API_URL", "http://127.0.0.1:8000"), users=users, keys=keys,
                 public_url=os.getenv("ERI_PUBLIC_URL", "").strip())
    try:
        run(cfg)
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
