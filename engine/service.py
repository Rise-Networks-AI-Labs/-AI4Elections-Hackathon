"""The Verity pipeline. Every channel (web, WhatsApp, phone, Instagram) calls this."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from pathlib import Path

from engine import LANGS, __version__
from engine.cards import CardStore
from engine.config import Settings
from engine.log import RequestLog
from engine.match import Matcher, build_matcher
from engine.normalize import load_variants, normalize
from engine.reply import Reply, audio_path_for, decide, system_reply
from engine.system_lines import GREETINGS, PIDGIN_GREETINGS, line
from engine import speech

MAX_CHARS = 500
EN_OR_PCM = ("en", "pcm")


class InputError(Exception):
    def __init__(self, code: str = "invalid_input", message: str = ""):
        super().__init__(message or code)
        self.code = code
        self.message = message or code


@dataclass(frozen=True)
class _Engine:
    store: CardStore
    variants: dict
    matcher: Matcher


class Verity:
    def __init__(self, settings: Settings, log: RequestLog | None = None):
        settings.require_engine()
        self.settings = settings
        self.log = log if log is not None else RequestLog(settings.log_db)
        self._lock = threading.Lock()
        self._engine = self._build()

    # -- loading -------------------------------------------------------------

    def _build(self) -> _Engine:
        store = CardStore.from_file(self.settings.cards_path, include_drafts=self.settings.include_drafts)
        store.check_ready()
        variants = load_variants(self.settings.spelling_variants_path)
        matcher = build_matcher(self.settings.matcher, store, variants=variants)
        return _Engine(store=store, variants=variants, matcher=matcher)

    def reload(self) -> int:
        """Rebuild from disk. On error the old engine stays live and the error is raised."""
        with self._lock:
            engine = self._build()
            self._engine = engine
        return engine.store.live_count()

    @property
    def store(self) -> CardStore:
        return self._engine.store

    # -- text ------------------------------------------------------------------

    def ask(self, text: str, lang: str | None = None, channel: str = "web", forwarded: bool = False) -> Reply:
        t0 = time.monotonic()
        try:
            text = (text or "").strip()
            if not text or len(text) > MAX_CHARS:
                raise InputError("invalid_input")
            if lang is not None and lang not in LANGS:
                raise InputError("invalid_input", f"unknown language {lang!r}")
        except InputError as exc:
            self._log(channel, lang, None, t0, error=exc.code)
            raise
        reply = self._answer(text, lang, None, channel, forwarded)
        self._log(channel, reply.lang, reply, t0)
        return reply

    def _answer(self, text: str, lang: str | None, langs, channel: str, forwarded: bool) -> Reply:
        engine = self._engine
        if lang is not None and lang not in engine.store.languages():
            return system_reply("language_not_live", "en", language=lang)
        norm = normalize(text, engine.variants)
        if norm in GREETINGS:
            greet_lang = "pcm" if (lang == "pcm" or (lang is None and norm in PIDGIN_GREETINGS)) else "en"
            return system_reply("intro", greet_lang, refused=False)
        match = engine.matcher.best(text, lang=lang, langs=langs)
        reply = decide(match, engine.store, lang, forwarded, self.settings.threshold, self.settings.audio_dir)
        if reply.type in ("answer", "rumour") and text.count("?") >= 2:
            reply.text = f"{reply.text} {line('one_question', reply.lang)}"
        return reply

    # -- audio -----------------------------------------------------------------

    def ask_audio(
        self,
        audio: bytes,
        mime_type: str | None,
        channel: str = "web",
        lang: str | None = None,
        forwarded: bool = False,
    ) -> tuple[Reply, str]:
        """Answer a spoken question. Returns (reply, transcript); the transcript is never logged."""
        t0 = time.monotonic()
        if lang is not None and lang not in LANGS:
            self._log(channel, lang, None, t0, error="invalid_input")
            raise InputError("invalid_input", f"unknown language {lang!r}")
        try:
            result = speech.transcribe(audio, mime_type, self.settings, lang_hint=lang)
        except speech.SpeechError as exc:
            self._log(channel, lang, None, t0, error=exc.code)
            raise
        text = result.text[:MAX_CHARS]

        if lang is not None:
            reply = self._answer(text, lang, None, channel, forwarded)
        elif result.lang is None and not speech.detects_language(self.settings.stt_provider):
            # This provider never reports the language: let the matcher choose
            # among every live language rather than asking on every voice note.
            reply = self._answer(text, None, None, channel, forwarded)
        elif (
            result.lang is None
            or result.lang_confidence is None
            or result.lang_confidence < self.settings.lang_min
        ):
            reply = system_reply("language_check", "en", rtype="language_check")
        elif result.lang in EN_OR_PCM:
            # Providers usually hear Pidgin as English, so let the matcher choose.
            reply = self._answer(text, None, EN_OR_PCM, channel, forwarded)
        elif result.lang in LANGS:
            reply = self._answer(text, result.lang, None, channel, forwarded)
        else:
            reply = system_reply("language_not_live", "en", language=result.lang)
        self._log(channel, reply.lang, reply, t0)
        return reply, text

    # -- helpers ---------------------------------------------------------------

    def audio_file(self, card_id: str, lang: str) -> Path | None:
        """The clip for a known card and language only, so clients can't forge paths."""
        store = self._engine.store
        if lang not in LANGS:
            return None
        card = store.card(card_id)
        if card is None or lang not in card.langs:
            return None
        return audio_path_for(card.card_id, lang, card.langs[lang], self.settings.audio_dir)

    def health(self) -> dict:
        store = self._engine.store
        missing = 0
        for lang in LANGS:
            for card, entry in store.usable_entries(lang):
                if audio_path_for(card.card_id, lang, entry, self.settings.audio_dir) is None:
                    missing += 1
        return {
            "status": "ok",
            "version": __version__,
            "cards_live": store.live_count(),
            "audio_missing": missing,
            "languages": store.languages(),
            "include_drafts": store.include_drafts,
        }

    def _log(self, channel: str, lang: str | None, reply: Reply | None, t0: float, error: str | None = None) -> None:
        self.log.log_request(
            channel=channel,
            lang=lang,
            card_id=reply.card_id if reply else None,
            score=reply.score if reply else None,
            refused=reply.refused if reply else True,
            latency_ms=int((time.monotonic() - t0) * 1000),
            error=error,
        )
