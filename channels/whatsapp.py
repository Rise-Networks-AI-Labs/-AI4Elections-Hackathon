"""WhatsApp channel.

WhatsAppHandler is plain Python so it can be tested without a server.
Sender IDs live in memory only (for dedup, rate limits and the language
question) and are never written anywhere.
"""

import json
import sys
import threading
import time
from collections import deque

from channels.meta import GraphError, verify_signature
from engine.service import InputError
from engine.speech import SpeechError
from engine.system_lines import line

DEDUP_SECONDS = 3600
RATE_LIMIT = 10
RATE_WINDOW = 60
PENDING_SECONDS = 600
LANG_MEMORY_SECONDS = 1800
CHOICES = {"1": "en", "2": "pcm"}
UNSUPPORTED_MEDIA = {"image", "sticker", "video", "document", "location", "contacts"}


class WhatsAppHandler:
    def __init__(self, verity, graph, settings, clock=time.monotonic):
        self.verity = verity
        self.graph = graph
        self.settings = settings
        self.clock = clock
        self._lock = threading.Lock()
        self._seen: dict[str, float] = {}
        self._rate: dict[str, deque] = {}
        self._pending: dict[str, tuple[str, bool, float]] = {}
        self._lang: dict[str, tuple[str, float]] = {}
        self._media_ids: dict[str, str] = {}

    # -- webhook plumbing ------------------------------------------------------

    def verify_subscription(self, mode: str | None, token: str | None, challenge: str | None) -> str | None:
        expected = self.settings.webhook_verify_token
        if mode == "subscribe" and expected and token == expected and challenge is not None:
            return challenge
        return None

    def check_signature(self, body: bytes, header: str | None) -> bool:
        return verify_signature(self.settings.meta_app_secret, body, header)

    @staticmethod
    def extract_messages(payload: dict) -> list[dict]:
        messages: list[dict] = []
        if not isinstance(payload, dict):
            return messages
        for entry in payload.get("entry") or []:
            for change in entry.get("changes") or []:
                if change.get("field") != "messages":
                    continue
                messages.extend((change.get("value") or {}).get("messages") or [])
        return messages

    # -- memory ----------------------------------------------------------------

    def _purge(self, now: float) -> None:
        self._seen = {k: t for k, t in self._seen.items() if t > now}
        self._pending = {k: v for k, v in self._pending.items() if v[2] > now}
        self._lang = {k: v for k, v in self._lang.items() if v[1] > now}
        for sender in list(self._rate):
            q = self._rate[sender]
            while q and q[0] <= now - RATE_WINDOW:
                q.popleft()
            if not q:
                del self._rate[sender]

    def _admit(self, msg_id: str | None, sender: str) -> bool:
        """Dedup and rate limit. Returns False if the message should be dropped."""
        now = self.clock()
        with self._lock:
            self._purge(now)
            if msg_id:
                if msg_id in self._seen:
                    return False
                self._seen[msg_id] = now + DEDUP_SECONDS
            q = self._rate.setdefault(sender, deque())
            if len(q) >= RATE_LIMIT:
                return False
            q.append(now)
            return True

    def _remembered_lang(self, sender: str) -> str | None:
        with self._lock:
            item = self._lang.get(sender)
            return item[0] if item and item[1] > self.clock() else None

    # -- messages --------------------------------------------------------------

    def handle_message(self, msg: dict) -> None:
        """Handle one incoming message. Never raises."""
        try:
            self._handle(msg)
        except Exception as exc:  # noqa: BLE001
            print(f"whatsapp: error handling message: {type(exc).__name__}: {exc}", file=sys.stderr)

    def _handle(self, msg: dict) -> None:
        sender = msg.get("from")
        if not sender:
            return
        if not self._admit(msg.get("id"), sender):
            return
        context = msg.get("context") or {}
        forwarded = bool(context.get("forwarded") or context.get("frequently_forwarded"))
        mtype = msg.get("type")
        if mtype == "text":
            self._on_text(sender, ((msg.get("text") or {}).get("body") or ""), forwarded)
        elif mtype == "audio":
            self._on_audio(sender, msg.get("audio") or {}, forwarded)
        elif mtype in UNSUPPORTED_MEDIA:
            self._send_line(sender, "media_unsupported")

    def _on_text(self, sender: str, body: str, forwarded: bool) -> None:
        choice = CHOICES.get(body.strip())
        if choice:
            with self._lock:
                pending = self._pending.get(sender)
                if pending and pending[2] > self.clock():
                    del self._pending[sender]
                    self._lang[sender] = (choice, self.clock() + LANG_MEMORY_SECONDS)
                else:
                    pending = None
            if pending:
                transcript, was_forwarded, _ = pending
                try:
                    reply = self.verity.ask(transcript, lang=choice, channel="whatsapp", forwarded=was_forwarded)
                except InputError as exc:
                    self._send_line(sender, exc.code, choice)
                    return
                self._send(sender, reply, spoken=True)
                return
        try:
            # Typed text is never locked to a remembered language.
            reply = self.verity.ask(body, lang=None, channel="whatsapp", forwarded=forwarded)
        except InputError as exc:
            self._send_line(sender, exc.code)
            return
        self._send(sender, reply, spoken=False)

    def _on_audio(self, sender: str, audio: dict, forwarded: bool) -> None:
        lang = self._remembered_lang(sender)
        try:
            data, mime = self.graph.download_media(audio.get("id"))
        except Exception as exc:  # noqa: BLE001
            print(f"whatsapp: media download failed: {type(exc).__name__}", file=sys.stderr)
            self._send_line(sender, "speech_failed", lang)
            return
        try:
            reply, transcript = self.verity.ask_audio(
                data, mime or audio.get("mime_type"), "whatsapp", lang=lang, forwarded=forwarded
            )
        except SpeechError as exc:
            self._send_line(sender, exc.code, lang)
            return
        except InputError as exc:
            self._send_line(sender, exc.code, lang)
            return
        except Exception as exc:  # noqa: BLE001
            print(f"whatsapp: voice question failed: {type(exc).__name__}: {exc}", file=sys.stderr)
            self._send_line(sender, "internal", lang)
            return
        finally:
            data = None  # drop the audio straight away
        if reply.type == "language_check":
            with self._lock:
                self._pending[sender] = (transcript, forwarded, self.clock() + PENDING_SECONDS)
        self._send(sender, reply, spoken=True)

    # -- sending ---------------------------------------------------------------

    def _send_line(self, sender: str, key: str, lang: str | None = None) -> None:
        try:
            self.graph.send_text(sender, line(key, lang or "en"))
        except GraphError as exc:
            print(f"whatsapp: send failed: {exc}", file=sys.stderr)

    def _send(self, sender: str, reply, spoken: bool) -> None:
        try:
            self.graph.send_text(sender, reply.text)
        except GraphError as exc:
            print(f"whatsapp: send failed: {exc}", file=sys.stderr)
            return
        if not (spoken and reply.audio_path):
            return
        try:
            with self._lock:
                media_id = self._media_ids.get(reply.audio_path)
            if media_id is None:
                media_id = self.graph.upload_media(reply.audio_path, "audio/ogg")
                with self._lock:
                    self._media_ids[reply.audio_path] = media_id
            self.graph.send_audio(sender, media_id)
        except GraphError as exc:
            print(f"whatsapp: audio send failed: {exc}", file=sys.stderr)


def build_router(handler: WhatsAppHandler):
    from fastapi import APIRouter, BackgroundTasks, Request
    from fastapi.responses import JSONResponse, PlainTextResponse

    router = APIRouter()

    def _error(status: int, code: str, message: str) -> JSONResponse:
        return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})

    @router.get("/webhooks/whatsapp")
    def subscribe(request: Request):
        q = request.query_params
        challenge = handler.verify_subscription(q.get("hub.mode"), q.get("hub.verify_token"), q.get("hub.challenge"))
        if challenge is None:
            return _error(403, "forbidden", "Verification failed.")
        return PlainTextResponse(challenge)

    @router.post("/webhooks/whatsapp")
    async def receive(request: Request, background: BackgroundTasks):
        body = await request.body()
        if not handler.check_signature(body, request.headers.get("X-Hub-Signature-256")):
            return _error(403, "forbidden", "Bad signature.")
        try:
            payload = json.loads(body)
        except ValueError:
            return _error(400, "invalid_input", "Body is not JSON.")
        for msg in handler.extract_messages(payload):
            background.add_task(handler.handle_message, msg)
        return {"status": "ok"}

    return router
