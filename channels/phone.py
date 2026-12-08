"""Phone line over Twilio Voice.

Call flow (all TwiML, no state stored on our side):
  1. POST /webhooks/phone/voice   greet the caller and <Gather input="speech">.
  2. POST /webhooks/phone/answer  Twilio sends the transcript (SpeechResult). Verity
     picks a card; we <Play> its recorded clip, or <Say> the card text if there is
     no clip. Then we gather another question, up to MAX_QUESTIONS per call.
  3. GET  /webhooks/phone/audio/{card_id}/{lang}.mp3   the card clip as MP3,
     because Twilio <Play> can't play Ogg Opus.

Speech recognition is Twilio's own (no recording is made). With
VOICE_PROVIDER=yarngpt, every line Verity speaks (card text without a recorded
clip, and the prompts) is voiced by YarnGPT in real time, cached in memory and
played with <Play>; if YarnGPT fails, Twilio's own <Say> voice reads it instead. The caller's number
(From/Caller) is never read, logged or stored. English and Pidgin are told apart
by the matcher, the same way as for WhatsApp voice notes.

TwiML verbs and attributes follow Twilio's Voice docs
(https://www.twilio.com/docs/voice/twiml). Check them against Twilio's current
docs if a call misbehaves; in particular, check that TWILIO_SPEECH_LANGUAGE
(en-NG) and TWILIO_SAY_LANGUAGE are supported for your account.
"""

import base64
import hashlib
from collections import OrderedDict
import hmac
import shutil
import subprocess
import sys
import threading
from xml.sax.saxutils import escape, quoteattr

from engine.reply import render
from engine.service import InputError
from engine.system_lines import line

MAX_QUESTIONS = 5
GATHER_TIMEOUT = 6  # seconds of silence before Twilio gives up waiting
MAX_SPEECH_CHARS = 500
TTS_CACHE_SIZE = 500
TTS_TIMEOUT = 8.0  # Twilio waits 15 s for TwiML; leave room for the rest


def twilio_signature(auth_token: str, url: str, params) -> str:
    """Twilio's request signature: base64 HMAC-SHA1 of the URL plus every POST
    parameter (name then value) sorted by name."""
    data = url + "".join(f"{k}{v}" for k, v in sorted((str(k), str(v)) for k, v in params))
    digest = hmac.new(auth_token.encode(), data.encode("utf-8"), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def verify_twilio_signature(auth_token: str, url: str, params, header: str | None) -> bool:
    if not auth_token or not header:
        return False
    return hmac.compare_digest(twilio_signature(auth_token, url, params), header.strip())


class PhoneHandler:
    def __init__(self, verity, settings, tts=None):
        self.verity = verity
        self.settings = settings
        self._lock = threading.Lock()
        self._mp3_cache: dict[tuple[str, float], bytes] = {}
        self._tts_cache: OrderedDict[str, bytes] = OrderedDict()
        if tts is None and settings.voice_provider == "yarngpt" and settings.voice_api_key:
            from engine.yarngpt import YarnGPTClient

            tts = YarnGPTClient.for_voice(settings, http_timeout=TTS_TIMEOUT)
        self.tts = tts

    # -- TwiML helpers -----------------------------------------------------------

    def _say(self, text: str) -> str:
        return f"<Say language={quoteattr(self.settings.twilio_say_language)}>{escape(text)}</Say>"

    def _speak(self, text: str, lang: str, base_url: str) -> str:
        """YarnGPT voice via <Play> when configured, else Twilio's <Say>."""
        if self.tts is None:
            return self._say(text)
        voice = self.settings.voice_for(lang)
        key = hashlib.sha256(f"{voice or ''}|{text}".encode()).hexdigest()[:32]
        with self._lock:
            cached = key in self._tts_cache
            if cached:
                self._tts_cache.move_to_end(key)
        if not cached:
            try:
                audio = self.tts.speak(text, voice=voice, output_format="mp3")
            except Exception as exc:  # noqa: BLE001 - fall back to Twilio's voice
                print(f"phone: YarnGPT speech failed, using <Say>: {exc}", file=sys.stderr)
                return self._say(text)
            with self._lock:
                self._tts_cache[key] = audio
                while len(self._tts_cache) > TTS_CACHE_SIZE:
                    self._tts_cache.popitem(last=False)
        return f"<Play>{escape(base_url.rstrip('/'))}/webhooks/phone/tts/{key}.mp3</Play>"

    def tts_mp3(self, key: str) -> bytes | None:
        """Audio made by _speak. Only keys already in the cache exist."""
        with self._lock:
            return self._tts_cache.get(key)

    def _gather(self, prompt: str, n: int, base_url: str = "", lang: str = "en") -> str:
        attrs = {
            "input": "speech",
            "language": self.settings.twilio_speech_language,
            "speechTimeout": "auto",
            "timeout": str(GATHER_TIMEOUT),
            "action": f"/webhooks/phone/answer?n={n}",
            "method": "POST",
        }
        attr_text = " ".join(f"{k}={quoteattr(v)}" for k, v in attrs.items())
        return f"<Gather {attr_text}>{self._speak(prompt, lang, base_url)}</Gather>"

    @staticmethod
    def _response(*verbs: str) -> str:
        return '<?xml version="1.0" encoding="UTF-8"?><Response>' + "".join(verbs) + "</Response>"

    def _goodbye(self, lang: str = "en", base_url: str = "") -> list[str]:
        return [self._speak(line("phone_goodbye", lang), lang, base_url), "<Hangup/>"]

    # -- call steps --------------------------------------------------------------

    def voice(self, retry: bool = False, base_url: str = "") -> str:
        """Incoming call: greet and listen for a question."""
        if retry:
            return self._response(*self._goodbye(base_url=base_url))
        return self._response(
            self._gather(line("intro", "en"), 0, base_url),
            self._speak(line("phone_not_heard", "en"), "en", base_url),
            '<Redirect method="POST">/webhooks/phone/voice?retry=1</Redirect>',
        )

    def answer(self, speech: str | None, n: int, base_url: str) -> str:
        """Twilio sent what the caller said. Reply with a card, then listen again."""
        n = max(0, n)
        speech = (speech or "").strip()
        if not speech:
            self.verity.log.log_request("phone", None, None, None, True, 0, error="speech_failed")
            if n + 1 >= MAX_QUESTIONS:
                return self._response(*self._goodbye(base_url=base_url))
            return self._response(
                self._gather(line("phone_not_heard", "en"), n + 1, base_url),
                *self._goodbye(base_url=base_url),
            )
        lang = "en"
        try:
            reply = self.verity.ask(speech[:MAX_SPEECH_CHARS], lang=None, channel="phone")
            lang = reply.lang if reply.lang in ("en", "pcm") else "en"
            out = render(reply, "phone")
            if out["audio_path"] and reply.card_id:
                url = f"{base_url.rstrip('/')}/webhooks/phone/audio/{reply.card_id}/{reply.lang}.mp3"
                spoken = f"<Play>{escape(url)}</Play>"
            else:
                spoken = self._speak(out["fallback_text"], lang, base_url)
        except InputError as exc:
            spoken = self._speak(line(exc.code, "en"), "en", base_url)
        except Exception as exc:  # noqa: BLE001 - Twilio must always get TwiML back
            print(f"phone: error answering: {type(exc).__name__}: {exc}", file=sys.stderr)
            return self._response(self._say(line("internal", "en")), "<Hangup/>")
        if n + 1 >= MAX_QUESTIONS:
            return self._response(spoken, *self._goodbye(lang, base_url))
        return self._response(
            spoken,
            self._gather(line("phone_ask_again", lang), n + 1, base_url, lang),
            *self._goodbye(lang, base_url),
        )

    # -- audio -------------------------------------------------------------------

    def audio_mp3(self, card_id: str, lang: str) -> bytes | None:
        """The card's clip converted to MP3 for Twilio <Play>, cached in memory."""
        path = self.verity.audio_file(card_id, lang)
        if path is None:
            return None
        key = (str(path), path.stat().st_mtime)
        with self._lock:
            cached = self._mp3_cache.get(key)
        if cached is not None:
            return cached
        if shutil.which("ffmpeg") is None:
            print("phone: ffmpeg is not installed; cannot convert card audio", file=sys.stderr)
            return None
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path),
               "-ac", "1", "-ar", "22050", "-b:a", "48k", "-f", "mp3", "pipe:1"]
        proc = subprocess.run(cmd, capture_output=True, timeout=30, check=False)
        if proc.returncode != 0 or not proc.stdout:
            print(f"phone: could not convert {path.name} to MP3", file=sys.stderr)
            return None
        with self._lock:
            self._mp3_cache[key] = proc.stdout
        return proc.stdout


def build_router(handler: PhoneHandler):
    from fastapi import APIRouter, Request
    from fastapi.concurrency import run_in_threadpool
    from fastapi.responses import JSONResponse, Response

    router = APIRouter()
    settings = handler.settings

    def _public_url(request: Request) -> str:
        """The URL Twilio called. Behind a tunnel or proxy, request.url can say http
        where Twilio used https, so PUBLIC_BASE_URL wins when it is set."""
        if settings.public_base_url:
            url = settings.public_base_url.rstrip("/") + request.url.path
            return url + (f"?{request.url.query}" if request.url.query else "")
        return str(request.url)

    def _base_url(request: Request) -> str:
        return settings.public_base_url.rstrip("/") if settings.public_base_url else str(request.base_url).rstrip("/")

    async def _checked_form(request: Request):
        form = await request.form()
        params = list(form.multi_items())
        ok = verify_twilio_signature(
            settings.twilio_auth_token, _public_url(request), params, request.headers.get("X-Twilio-Signature")
        )
        return ok, dict(params)

    def _forbidden():
        return JSONResponse(status_code=403, content={"error": {"code": "forbidden", "message": "Bad signature."}})

    def _twiml(xml: str):
        return Response(content=xml, media_type="application/xml")

    def _int(value, default=0) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    @router.post("/webhooks/phone/voice")
    async def voice(request: Request):
        ok, _ = await _checked_form(request)
        if not ok:
            return _forbidden()
        xml = await run_in_threadpool(
            handler.voice, request.query_params.get("retry") == "1", _base_url(request)
        )
        return _twiml(xml)

    @router.post("/webhooks/phone/answer")
    async def answer(request: Request):
        ok, form = await _checked_form(request)
        if not ok:
            return _forbidden()
        xml = await run_in_threadpool(
            handler.answer, form.get("SpeechResult"), _int(request.query_params.get("n")), _base_url(request)
        )
        return _twiml(xml)

    @router.get("/webhooks/phone/tts/{key}.mp3")
    def tts(key: str):
        data = handler.tts_mp3(key)
        if data is None:
            return JSONResponse(status_code=404, content={"error": {"code": "not_found", "message": "No such audio."}})
        return Response(content=data, media_type="audio/mpeg")

    @router.get("/webhooks/phone/audio/{card_id}/{lang}.mp3")
    def audio(card_id: str, lang: str):
        data = handler.audio_mp3(card_id, lang)
        if data is None:
            return JSONResponse(status_code=404, content={"error": {"code": "not_found", "message": "No audio for that card and language."}})
        return Response(content=data, media_type="audio/mpeg")

    return router
