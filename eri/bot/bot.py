"""Telegram bot: a thin front end to the Ẹ̀rí API (AGENTS.md roadmap item 2).

A registered fact-checker sends a photo in a private chat. The bot downloads it, posts it to
POST /submit with that reviewer's API key, and replies with the report summary.

Rules this module keeps:
- Only Telegram users listed in ERI_BOT_USERS get an answer, and only in private chats. Group and
  channel messages are ignored, so the bot never monitors a group (rule 7).
- Nothing about the sender is stored: no names, usernames or phone numbers. The image is held in
  memory and sent to the API, which deletes uploads after 24 hours (rule 8).
- Replies follow the wording rules (1-3): labels only, each signal on its own, archive size and
  date, the top 5 candidates, and the standing note. No verdicts.
- The bot never confirms, rejects or adds anything. Decisions stay with the reviewer (rule 4).
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import httpx

log = logging.getLogger("eri.bot")

NOTE = "This tool reports evidence. A person decides."
MAX_BYTES = 15 * 1024 * 1024          # same limit as the API
POLL_TIMEOUT = 50                     # seconds, Telegram long polling
HELP = ("Send me a photo (as a photo or as an image file) and I will search the Ẹ̀rí archive of "
        "published Nigerian election fact-checks for where it appeared before.\n\n"
        "I report what I found: the closest candidates, their source and date, and each matching signal. "
        f"I never say whether an item is true or false.\n\n{NOTE}")
NOT_REGISTERED = ("This bot is only for registered fact-checkers. To be added, send the Ẹ̀rí team this "
                  "number: {uid}")
IMAGES_ONLY = "Only photos are supported in this version. Video and result sheets are not built yet."
FAILED = "Sorry, the search failed. Please try again in a minute. Nothing was saved about you."


@dataclass(frozen=True)
class Config:
    token: str
    api_url: str
    users: dict[int, str]        # Telegram user id -> reviewer name
    keys: dict[str, str]         # reviewer name -> API key


def parse_users(raw: str) -> dict[int, str]:
    """ERI_BOT_USERS="123456789:mustapha,987654321:hammed"."""
    out: dict[int, str] = {}
    for pair in raw.split(","):
        uid, _, name = pair.strip().partition(":")
        if uid.strip().isdigit() and name.strip():
            out[int(uid)] = name.strip()
    return out


def parse_keys(raw: str) -> dict[str, str]:
    """ERI_REVIEWER_KEYS="mustapha:key1,hammed:key2" -> {name: key}."""
    out: dict[str, str] = {}
    for pair in raw.split(","):
        name, _, key = pair.strip().partition(":")
        if name and key:
            out[name] = key
    return out


# ---------- formatting ----------
def _pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def _signals(c: dict) -> str:
    return (f"matching points {c['inliers']}, spread {_pct(c['spread'])}, hash distance {c['hash_distance']}"
            + (", mirrored" if c.get("mirrored") else ""))


def format_report(rep: dict) -> str:
    """Plain text for Telegram (no Markdown, so titles cannot break formatting).
    Lists the top 5 candidates (rule 3): matches in full, the rest as one short not_found line each."""
    lines = [rep["summary"], ""]
    top = rep.get("candidates", [])[:5]
    if top:
        lines.append("Top 5 candidates (best first):" if len(top) == 5 else
                     f"Top {len(top)} candidates (best first):")
        for i, c in enumerate(top, 1):
            m = c.get("meta") or {}
            where = f"{m.get('outlet') or 'unknown outlet'}, {m.get('published') or 'unknown date'}"
            if c["label"] == "not_found":
                lines.append(f"{i}. not_found: {where} ({_signals(c)})")
                continue
            lines.append(f"{i}. {c['label']}: {where}")
            if m.get("title"):
                lines.append(f"   {m['title']}")
            if m.get("source_url"):
                lines.append(f"   {m['source_url']}")
            lines.append(f"   {_signals(c)}")
        lines.append("")
    lines.append(f"Archive searched: {rep['archive_size']} items, last updated "
                 f"{(rep.get('archive_updated_at') or 'unknown')[:10]}.")
    if rep.get("id"):
        lines.append(f"Report id: {rep['id']} (status: {rep.get('status', 'unconfirmed')})")
    lines.append(rep.get("note") or NOTE)
    return "\n".join(lines)


# ---------- Telegram and Ẹ̀rí API clients ----------
class _RedactToken(logging.Filter):
    """httpx logs every request URL, and Telegram URLs contain the bot token. Redact it."""

    def __init__(self, token: str):
        super().__init__()
        self.token = token

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        if self.token in msg:
            record.msg, record.args = msg.replace(self.token, "<token>"), ()
        return True


class TelegramError(RuntimeError):
    """A refused Telegram call. The message is safe to log (no URL, no token)."""


def _hint(status: int) -> str:
    if status in (401, 404):
        return " (the bot token is wrong or was revoked: check TELEGRAM_BOT_TOKEN in .env)"
    if status == 409:
        return " (another copy of the bot is running, or a webhook is set: stop the other one)"
    return ""


class Telegram:
    def __init__(self, client: httpx.Client, token: str):
        if token:
            for name in ("httpx", "httpcore"):
                logger = logging.getLogger(name)
                if not any(isinstance(f, _RedactToken) and f.token == token for f in logger.filters):
                    logger.addFilter(_RedactToken(token))
        self.client = client
        self._base = f"https://api.telegram.org/bot{token}"
        self._files = f"https://api.telegram.org/file/bot{token}"

    def _call(self, method: str, **params):
        r = self.client.post(f"{self._base}/{method}", json=params, timeout=POLL_TIMEOUT + 10)
        try:
            body = r.json()
        except ValueError:
            body = {}
        if r.is_error or not body.get("ok"):
            # Status and Telegram's own description only: never the URL, which carries the token.
            raise TelegramError(f"Telegram {method}: HTTP {r.status_code} "
                                f"{body.get('description', 'no description')}{_hint(r.status_code)}")
        return body["result"]

    def updates(self, offset: int | None) -> list[dict]:
        params = {"timeout": POLL_TIMEOUT, "allowed_updates": ["message"]}
        if offset is not None:
            params["offset"] = offset
        return self._call("getUpdates", **params)

    def send(self, chat_id: int, text: str, reply_to: int | None = None) -> None:
        params = {"chat_id": chat_id, "text": text[:4096], "disable_web_page_preview": True}
        if reply_to:
            params["reply_to_message_id"] = reply_to
        self._call("sendMessage", **params)

    def download(self, file_id: str) -> bytes:
        info = self._call("getFile", file_id=file_id)
        if info.get("file_size", 0) > MAX_BYTES:
            raise ValueError("file too large")
        r = self.client.get(f"{self._files}/{info['file_path']}", timeout=60)
        r.raise_for_status()
        return r.content


class EriAPI:
    def __init__(self, client: httpx.Client, base: str):
        self.client, self.base = client, base.rstrip("/")

    def submit(self, data: bytes, filename: str, key: str) -> dict:
        r = self.client.post(f"{self.base}/submit", files={"file": (filename, data)},
                             headers={"X-API-Key": key}, timeout=120)
        r.raise_for_status()
        return r.json()


# ---------- handling ----------
def _image_file(msg: dict) -> tuple[str, str] | None:
    """(file_id, filename) of the photo in a message, or None."""
    if msg.get("photo"):
        return msg["photo"][-1]["file_id"], "photo.jpg"        # largest size Telegram offers
    doc = msg.get("document") or {}
    if str(doc.get("mime_type", "")).startswith("image/"):
        return doc["file_id"], doc.get("file_name") or "image"
    return None


def handle(update: dict, cfg: Config, tg: Telegram, eri: EriAPI) -> str | None:
    """Handle one update. Returns a short outcome for logs (never user details)."""
    msg = update.get("message")
    if not msg:
        return None
    chat, sender = msg.get("chat") or {}, msg.get("from") or {}
    if chat.get("type") != "private":
        return "ignored: not a private chat"
    uid, chat_id, mid = sender.get("id"), chat["id"], msg.get("message_id")
    name = cfg.users.get(uid)
    if name is None or name not in cfg.keys:
        tg.send(chat_id, NOT_REGISTERED.format(uid=uid))
        return "refused: not registered"
    text = (msg.get("text") or "").strip()
    if text.startswith(("/start", "/help")):
        tg.send(chat_id, HELP)
        return "help"
    media = _image_file(msg)
    if media is None:
        if msg.get("video") or msg.get("animation") or msg.get("video_note"):
            tg.send(chat_id, IMAGES_ONLY, reply_to=mid)
            return "refused: video"
        tg.send(chat_id, HELP)
        return "help"
    tg.send(chat_id, "Searching the archive…", reply_to=mid)
    try:
        data = tg.download(media[0])
        report = eri.submit(data, media[1], cfg.keys[name])
    except Exception as e:
        # Log the error type only: httpx messages include URLs, and Telegram URLs carry the token.
        log.warning("submission failed: %s", type(e).__name__)
        tg.send(chat_id, FAILED, reply_to=mid)
        return "failed"
    tg.send(chat_id, format_report(report), reply_to=mid)
    return f"report {report.get('label')}"


def run(cfg: Config, client: httpx.Client | None = None, max_loops: int | None = None) -> None:
    client = client or httpx.Client()
    tg, eri = Telegram(client, cfg.token), EriAPI(client, cfg.api_url)
    offset, loops = None, 0
    log.info("bot running; %d registered user(s); API %s", len(cfg.users), cfg.api_url)
    while max_loops is None or loops < max_loops:
        loops += 1
        try:
            updates = tg.updates(offset)
        except Exception as e:
            log.warning("polling failed: %s; retrying in 5 s",
                        e if isinstance(e, TelegramError) else type(e).__name__)
            time.sleep(5)
            continue
        for u in updates:
            offset = u["update_id"] + 1
            try:
                outcome = handle(u, cfg, tg, eri)
            except Exception as e:
                outcome = f"error: {type(e).__name__}"
            if outcome:
                log.info(outcome)
