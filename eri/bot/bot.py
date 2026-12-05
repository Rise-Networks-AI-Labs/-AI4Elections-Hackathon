"""Telegram bot: a thin front end to the Ẹ̀rí API (AGENTS.md roadmap item 3, build plan B2).

A registered fact-checker sends a photo in a private chat. The bot downloads it, posts it to
POST /submit with that reviewer's API key, and replies with the report. A text message (a caption,
a forwarded message, a typed claim) goes to POST /claims/match and the reply lists the known claims it most
resembles. A photo with a caption runs both and gets two replies, one per report.

Under each report with a `strong` or `possible` candidate the bot shows buttons: "Confirm N" for each such
candidate and one "Reject: none match". A tap records **that reviewer's** decision through
POST /reports/{id}/decision with the reviewer's own key; the API accepts it only from the reviewer who
submitted the item, and only once. The message is then edited to "Confirmed by <reviewer>" or "Rejected by
<reviewer>" and the buttons are removed. The bot records a named reviewer's decision; it never decides,
confirms, rejects or adds anything by itself (rule 4).

Replies are in English or Nigerian Pidgin (`/language`). The choice is stored by the API as a setting of the
reviewer name, never as a Telegram profile. Fixed strings live in strings/<language>.json. The labels
(`strong`, `possible`, `not_found`), the signal names and the note "This tool reports evidence. A person
decides." are the same in both languages.

Rules this module keeps:
- Only Telegram users listed in ERI_BOT_USERS get an answer, and only in private chats. Group and
  channel messages are ignored, so the bot never monitors a group (rule 7).
- Nothing about the sender is stored: no names, usernames or phone numbers. The image or text is held in
  memory and sent to the API, which deletes uploads (images and texts) after 24 hours (rule 8).
- Replies follow the wording rules (1-3): labels only, each signal on its own, archive size and
  date, the top 5 candidates, and the standing note. No verdicts.
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import httpx

log = logging.getLogger("eri.bot")

NOTE = "This tool reports evidence. A person decides."
LANGUAGES = ("en", "pcm")
MAX_BYTES = 15 * 1024 * 1024          # same limit as the API
POLL_TIMEOUT = 50                     # seconds, Telegram long polling
TG_MAX_CHARS = 4096                   # Telegram message limit
STRINGS_DIR = Path(__file__).resolve().parent / "strings"
REJECT_NOTE = "none of the candidates match (Telegram)"
# A message that is only one of these words gets a hint instead of a claim search: reviewers type
# "Confirm" or "Pidgin" when they mean the buttons or /language. Whole-message match only, so a sentence
# such as "Confirm that voting moved" is still searched.
PLAIN_WORDS = {
    **dict.fromkeys(("confirm", "confirmed", "reject", "rejected", "accept", "confam"), "decide"),
    **dict.fromkeys(("english", "pidgin", "pcm", "language"), "language"),
}


def plain_word(text: str) -> str | None:
    """Return "decide" or "language" if the whole message is one control word (any case, edge punctuation)."""
    return PLAIN_WORDS.get(text.strip().strip(".,!?;:'\"").strip().lower())


@cache
def strings(lang: str = "en") -> dict[str, str]:
    """Fixed bot strings for a language; unknown languages fall back to English."""
    lang = lang if lang in LANGUAGES else "en"
    return json.loads((STRINGS_DIR / f"{lang}.json").read_text(encoding="utf-8"))


EN = strings("en")
# Kept for callers and tests that use the English strings directly.
HELP = f"{EN['help']}\n\n{NOTE}"
NOT_REGISTERED = EN["not_registered"]
IMAGES_ONLY = EN["images_only"]
FAILED = EN["failed"]


@dataclass(frozen=True)
class Config:
    token: str
    api_url: str
    users: dict[int, str]        # Telegram user id -> reviewer name
    keys: dict[str, str]         # reviewer name -> API key
    public_url: str = ""         # ERI_PUBLIC_URL: when set, replies link to the web review screen (B3)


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
    """Signal names stay in English in every language, so they read the same everywhere."""
    return (f"matching points {c['inliers']}, spread {_pct(c['spread'])}, hash distance {c['hash_distance']}"
            + (", mirrored" if c.get("mirrored") else ""))


def _where(meta: dict, s: dict) -> str:
    return f"{meta.get('outlet') or s['unknown_outlet']}, {meta.get('published') or s['unknown_date']}"


def _footer(rep: dict, s: dict, public_url: str, note: bool) -> list[str]:
    lines = []
    if rep.get("id"):
        lines.append(s["report_id"].format(id=rep["id"], status=rep.get("status", "unconfirmed")))
        if public_url:
            lines.append(s["view_in_browser"].format(url=f"{public_url.rstrip('/')}/app/reports/{rep['id']}"))
    if note:
        lines.append(NOTE)
    return lines


def image_summary(rep: dict, s: dict) -> str:
    cands = rep.get("candidates") or []
    label = rep.get("label", "not_found")
    if label == "not_found" or not cands:
        return s["summary_not_found_image"].format(n=rep["archive_size"])
    return s[f"summary_{label}_image"].format(where=_where(cands[0].get("meta") or {}, s))


def format_report(rep: dict, s: dict = EN, note: bool = True, public_url: str = "") -> str:
    """Plain text for Telegram (no Markdown, so titles cannot break formatting).
    Lists the top 5 candidates (rule 3): matches in full, the rest as one short not_found line each."""
    lines = [image_summary(rep, s), ""]
    top = rep.get("candidates", [])[:5]
    if top:
        lines.append(s["top_candidates"].format(n=len(top)))
        for i, c in enumerate(top, 1):
            m = c.get("meta") or {}
            if c["label"] == "not_found":
                lines.append(f"{i}. not_found: {_where(m, s)} ({_signals(c)})")
                continue
            lines.append(f"{i}. {c['label']}: {_where(m, s)}")
            if m.get("title"):
                lines.append(f"   {m['title']}")
            if m.get("source_url"):
                lines.append(f"   {m['source_url']}")
            lines.append(f"   {_signals(c)}")
        lines.append("")
    lines.append(s["archive_searched"].format(n=rep["archive_size"],
                                              date=(rep.get("archive_updated_at") or s["unknown_date"])[:10]))
    return "\n".join(lines + _footer(rep, s, public_url, note))


def _sim(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.2f}"


def _claim_signals(c: dict) -> str:
    return f"meaning similarity {_sim(c.get('meaning_similarity'))}, wording similarity {_sim(c['wording_similarity'])}"


def claim_summary(rep: dict, s: dict) -> str:
    cands = rep.get("candidates") or []
    label = rep.get("label", "not_found")
    if label == "not_found" or not cands:
        return s["summary_not_found_claim"].format(n=rep["known_claims"])
    return s[f"summary_{label}_claim"].format(family=cands[0]["family_id"], text=cands[0]["text"])


def format_claim_report(rep: dict, s: dict = EN, note: bool = True, public_url: str = "") -> str:
    """Plain text for a claim report: summary, top 5 known claims with separate signals, the size and
    date of the known-claims set, and the note. Never the organisers' true/false labels (not loaded)."""
    lines = [claim_summary(rep, s), ""]
    top = rep.get("candidates", [])[:5]
    if top:
        lines.append(s["top_claims"].format(n=len(top)))
        for i, c in enumerate(top, 1):
            if c["label"] == "not_found":
                lines.append(f"{i}. not_found: {c['family_id']} ({_claim_signals(c)})")
                continue
            lines.append(f"{i}. {c['label']}: {c['family_id']} \"{c['text']}\"")
            if c.get("fact_check_url"):
                lines.append(f"   {s['fact_check'].format(url=c['fact_check_url'])}")
            lines.append(f"   {_claim_signals(c)}")
        lines.append("")
    lines.append(s["claims_searched"].format(n=rep["known_claims"],
                                             source=rep.get("known_claims_source", "known claims"),
                                             date=rep.get("known_claims_updated_at") or s["unknown_date"]))
    lines.append(s["method_main"] if str(rep.get("method", "")).startswith("meaning") else s["method_baseline"])
    return "\n".join(lines + _footer(rep, s, public_url, note))


def decision_buttons(rep: dict, s: dict) -> list[list[dict]] | None:
    """Inline keyboard: "Confirm N" for each strong/possible candidate in the top 5, then one "Reject: none
    match". None when there is nothing to decide (no id, already decided, or no strong/possible candidate).
    Callback data: d:<report id>:c:<N> or d:<report id>:r (well under Telegram's 64 bytes)."""
    if not rep.get("id") or rep.get("status", "unconfirmed") != "unconfirmed":
        return None
    nums = [i for i, c in enumerate(rep.get("candidates", [])[:5], 1) if c["label"] in ("strong", "possible")]
    if not nums:
        return None
    confirm = [{"text": s["btn_confirm"].format(n=i), "callback_data": f"d:{rep['id']}:c:{i}"} for i in nums]
    rows = [confirm[i:i + 3] for i in range(0, len(confirm), 3)]
    return [*rows, [{"text": s["btn_reject"], "callback_data": f"d:{rep['id']}:r"}]]


def language_buttons() -> list[list[dict]]:
    return [[{"text": "English", "callback_data": "lang:en"}, {"text": "Pidgin", "callback_data": "lang:pcm"}]]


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
        params = {"timeout": POLL_TIMEOUT, "allowed_updates": ["message", "callback_query"]}
        if offset is not None:
            params["offset"] = offset
        return self._call("getUpdates", **params)

    def send(self, chat_id: int, text: str, reply_to: int | None = None,
             buttons: list[list[dict]] | None = None) -> None:
        params = {"chat_id": chat_id, "text": text[:TG_MAX_CHARS], "disable_web_page_preview": True}
        if reply_to:
            params["reply_to_message_id"] = reply_to
        if buttons:
            params["reply_markup"] = {"inline_keyboard": buttons}
        self._call("sendMessage", **params)

    def edit(self, chat_id: int, message_id: int, text: str) -> None:
        """Replace a message's text; leaving out reply_markup removes its buttons."""
        self._call("editMessageText", chat_id=chat_id, message_id=message_id, text=text[:TG_MAX_CHARS],
                   disable_web_page_preview=True)

    def answer(self, callback_id: str, text: str = "", alert: bool = False) -> None:
        self._call("answerCallbackQuery", callback_query_id=callback_id, text=text[:200], show_alert=alert)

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

    def _h(self, key: str) -> dict:
        return {"X-API-Key": key}

    def submit(self, data: bytes, filename: str, key: str) -> dict:
        r = self.client.post(f"{self.base}/submit", files={"file": (filename, data)}, headers=self._h(key),
                             timeout=120)
        r.raise_for_status()
        return r.json()

    def match_claim(self, text: str, key: str) -> dict:
        r = self.client.post(f"{self.base}/claims/match", json={"text": text}, headers=self._h(key), timeout=120)
        r.raise_for_status()
        return r.json()

    def report(self, rid: str, key: str) -> dict:
        r = self.client.get(f"{self.base}/reports/{rid}", headers=self._h(key), timeout=30)
        r.raise_for_status()
        return r.json()

    def decide(self, rid: str, body: dict, key: str) -> httpx.Response:
        """Returns the response as is: the caller turns 403/409/410 into a message for the reviewer."""
        return self.client.post(f"{self.base}/reports/{rid}/decision", json=body, headers=self._h(key), timeout=60)

    def language(self, key: str) -> str:
        try:
            r = self.client.get(f"{self.base}/me/settings", headers=self._h(key), timeout=10)
            r.raise_for_status()
            return r.json().get("language", "en")
        except Exception:
            return "en"      # a settings failure must not block a search

    def set_language(self, lang: str, key: str) -> None:
        r = self.client.put(f"{self.base}/me/settings", json={"language": lang}, headers=self._h(key), timeout=10)
        r.raise_for_status()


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
    if update.get("callback_query"):
        return handle_callback(update["callback_query"], cfg, tg, eri)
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
    key = cfg.keys[name]
    s = strings(eri.language(key))
    text = (msg.get("text") or "").strip()
    if text.startswith(("/start", "/help")):
        tg.send(chat_id, f"{s['help']}\n\n{NOTE}")
        return "help"
    if text.startswith("/language"):
        tg.send(chat_id, s["language_prompt"], buttons=language_buttons())
        return "language prompt"
    hint = plain_word(text) if text else None
    if hint == "decide":
        tg.send(chat_id, s["hint_decide"], reply_to=mid)
        return "hint: decide"
    if hint == "language":
        tg.send(chat_id, s["hint_language"], reply_to=mid, buttons=language_buttons())
        return "hint: language"
    media = _image_file(msg)
    if media is None:
        if msg.get("video") or msg.get("animation") or msg.get("video_note"):
            tg.send(chat_id, s["images_only"], reply_to=mid)
            return "refused: video"
        if not text or text.startswith("/"):
            tg.send(chat_id, f"{s['help']}\n\n{NOTE}")
            return "help"
        tg.send(chat_id, s["searching_claims"], reply_to=mid)
        try:
            claim = eri.match_claim(text, key)
        except Exception as e:
            log.warning("claim matching failed: %s", type(e).__name__)
            tg.send(chat_id, s["failed"], reply_to=mid)
            return "failed"
        tg.send(chat_id, format_claim_report(claim, s, public_url=cfg.public_url), reply_to=mid,
                buttons=decision_buttons(claim, s))
        return f"claim report {claim.get('label')}"
    caption = (msg.get("caption") or "").strip()
    tg.send(chat_id, s["searching_both"] if caption else s["searching_archive"], reply_to=mid)
    try:
        data = tg.download(media[0])
        report = eri.submit(data, media[1], key)
    except Exception as e:
        # Log the error type only: httpx messages include URLs, and Telegram URLs carry the token.
        log.warning("submission failed: %s", type(e).__name__)
        tg.send(chat_id, s["failed"], reply_to=mid)
        return "failed"
    image_text = format_report(report, s, public_url=cfg.public_url)
    if not caption:
        tg.send(chat_id, image_text, reply_to=mid, buttons=decision_buttons(report, s))
        return f"report {report.get('label')}"
    # A photo with a caption makes two reports; each gets its own message, note and buttons, because one
    # Telegram message can carry only one keyboard and each report is decided on its own.
    tg.send(chat_id, f"{s['section_image']}\n{image_text}", reply_to=mid, buttons=decision_buttons(report, s))
    try:
        claim = eri.match_claim(caption, key)
    except Exception as e:
        log.warning("caption matching failed: %s", type(e).__name__)
        tg.send(chat_id, f"{s['section_caption']}\n{s['caption_failed']}\n\n{NOTE}", reply_to=mid)
        return f"report {report.get('label')} + caption failed"
    tg.send(chat_id, f"{s['section_caption']}\n{format_claim_report(claim, s, public_url=cfg.public_url)}",
            reply_to=mid, buttons=decision_buttons(claim, s))
    return f"report {report.get('label')} + caption {claim.get('label')}"


def _decision_body(report: dict, action: str, n: int | None) -> dict | None:
    """What to send to POST /reports/{id}/decision for a tapped button, or None if it no longer fits."""
    cands = report.get("candidates") or []
    if action == "r":
        cand, decision, note = (cands[0] if cands else None), "reject", REJECT_NOTE
    else:
        cand = cands[n - 1] if n and 0 < n <= len(cands) else None
        if cand is not None and cand["label"] not in ("strong", "possible"):
            cand = None
        decision, note = "confirm", "confirmed from Telegram"
    if cand is None:
        return None
    ref = {"family_id": cand["family_id"]} if report.get("kind") == "claim" else {"item_id": cand["item_id"]}
    return {**ref, "decision": decision, "note": note}


def handle_callback(cq: dict, cfg: Config, tg: Telegram, eri: EriAPI) -> str:
    """A button tap. Decisions go to the API with the tapping reviewer's own key; the API refuses anyone
    but the submitter (403) and any second decision (409), and the bot shows that as an alert."""
    cid, data = cq.get("id"), str(cq.get("data") or "")
    msg = cq.get("message") or {}
    chat = msg.get("chat") or {}
    if chat.get("type") != "private":
        tg.answer(cid)
        return "ignored: not a private chat"
    name = cfg.users.get((cq.get("from") or {}).get("id"))
    if name is None or name not in cfg.keys:
        tg.answer(cid, EN["not_registered"].split(".")[0] + ".", alert=True)
        return "refused: not registered"
    key = cfg.keys[name]
    s = strings(eri.language(key))

    if data.startswith("lang:"):
        lang = data.split(":", 1)[1]
        if lang not in LANGUAGES:
            tg.answer(cid)
            return "ignored: unknown language"
        try:
            eri.set_language(lang, key)
        except Exception as e:
            log.warning("language change failed: %s", type(e).__name__)
            tg.answer(cid, s["alert_failed"], alert=True)
            return "failed: language"
        new = strings(lang)
        tg.answer(cid, new["language_set"])
        tg.edit(chat["id"], msg["message_id"], new["language_set"])
        return f"language {lang}"

    parts = data.split(":")
    if len(parts) not in (3, 4) or parts[0] != "d" or parts[2] not in ("c", "r"):
        tg.answer(cid)
        return "ignored: unknown button"
    rid, action = parts[1], parts[2]
    n = int(parts[3]) if action == "c" and len(parts) == 4 and parts[3].isdigit() else None
    try:
        report = eri.report(rid, key)
    except Exception as e:
        log.warning("report lookup failed: %s", type(e).__name__)
        tg.answer(cid, s["alert_failed"], alert=True)
        return "failed: report lookup"
    body = _decision_body(report, action, n)
    if body is None:
        tg.answer(cid)
        return "ignored: stale button"
    try:
        r = eri.decide(rid, body, key)
    except Exception as e:
        log.warning("decision failed: %s", type(e).__name__)
        tg.answer(cid, s["alert_failed"], alert=True)
        return "failed: decision"
    if r.status_code == 403:
        tg.answer(cid, s["alert_not_yours"], alert=True)
        return "refused: not the submitter"
    if r.status_code == 409:
        tg.answer(cid, s["alert_already"], alert=True)
        return "refused: already decided"
    if r.status_code == 410:
        tg.answer(cid, s["alert_upload_gone"], alert=True)
        return "refused: upload deleted"
    if r.is_error:
        tg.answer(cid, s["alert_failed"], alert=True)
        return f"failed: decision HTTP {r.status_code}"
    line = (s["decided_confirm"].format(reviewer=name, n=n) if action == "c"
            else s["decided_reject"].format(reviewer=name))
    original = msg.get("text") or ""
    tg.edit(chat["id"], msg["message_id"], f"{original[:TG_MAX_CHARS - len(line) - 2]}\n\n{line}")
    tg.answer(cid, s["alert_recorded"])
    return f"decision {body['decision']}"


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
