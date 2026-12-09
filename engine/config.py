"""Settings read from .env and the environment (no pydantic-settings)."""

from __future__ import annotations

import os
from dataclasses import dataclass, fields, replace
from pathlib import Path

from dotenv import dotenv_values


class ConfigError(Exception):
    """The configuration is missing something the engine needs."""


MATCHERS = ("tfidf", "embed")


@dataclass(frozen=True)
class Settings:
    meta_app_secret: str = ""
    graph_api_version: str = "v23.0"
    webhook_verify_token: str = ""
    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    ig_user_id: str = ""
    ig_token: str = ""
    stt_provider: str = ""
    stt_api_key: str = ""
    stt_model: str = ""
    stt_timeout: float = 20.0
    twilio_auth_token: str = ""
    twilio_speech_language: str = "en-NG"
    twilio_say_language: str = "en-GB"
    voice_provider: str = ""
    voice_api_key: str = ""
    voice_names: str = ""
    yarngpt_base_url: str = "https://api.yarngpt.ai"
    cards_path: str = "data/cards/cards.json"
    audio_dir: str = "audio"
    spelling_variants_path: str = "data/spelling_variants.csv"
    matcher: str = "tfidf"
    threshold: float | None = None
    lang_min: float | None = None
    include_drafts: bool = False
    log_db: str = "verity_log.sqlite"
    public_base_url: str = ""
    reload_token: str = ""
    web_dir: str = "channels/web"

    @classmethod
    def from_env(cls, env_file: str | os.PathLike | None = ".env", **overrides) -> "Settings":
        """Defaults, then .env, then real environment variables, then overrides."""
        names = {f.name for f in fields(cls)}
        raw: dict[str, str] = {}
        if env_file and Path(env_file).is_file():
            for key, value in dotenv_values(env_file).items():
                if key.lower() in names and value is not None:
                    raw[key.lower()] = value
        for f in fields(cls):
            value = os.environ.get(f.name.upper())
            if value is not None:
                raw[f.name] = value
        values = {}
        for name, value in raw.items():
            value = _strip_comment(value)
            if value == "":
                continue  # an empty value keeps the default
            values[name] = _coerce(name, value)
        for name, value in overrides.items():
            if name not in names:
                raise TypeError(f"Unknown setting: {name}")
            values[name] = _coerce(name, value) if isinstance(value, str) else value
        return cls(**values)

    def with_overrides(self, **overrides) -> "Settings":
        return replace(self, **overrides)

    def require_engine(self) -> None:
        """Raise ConfigError unless the matcher can run."""
        problems = []
        if self.matcher not in MATCHERS:
            problems.append(f"MATCHER must be one of {', '.join(MATCHERS)} (got {self.matcher!r}).")
        if self.threshold is None or not 0 <= self.threshold <= 1:
            problems.append(
                "THRESHOLD must be set to a number between 0 and 1. "
                "Run `make threshold` and copy the suggested value into .env."
            )
        if self.lang_min is not None and not 0 <= self.lang_min <= 1:
            problems.append("LANG_MIN must be a number between 0 and 1.")
        elif self.lang_min is None and self.needs_lang_min:
            problems.append(
                f"LANG_MIN must be set: STT_PROVIDER={self.stt_provider} reports a language confidence. "
                "It comes from Muiz's speech-to-text bake-off (eval/README.md)."
            )
        if not self.stt_timeout > 0:
            problems.append("STT_TIMEOUT must be a number of seconds above 0.")
        if problems:
            raise ConfigError(" ".join(problems))

    @property
    def needs_lang_min(self) -> bool:
        """LANG_MIN only matters when something reports a language confidence.

        YarnGPT reports none, so it needs no LANG_MIN. Deepgram does. The trained
        language detector (engine/langid.py), once added, will need it too.
        """
        if not self.stt_provider:
            return False
        from engine import speech  # imported here: speech imports nothing from config

        return self.stt_provider in speech.providers() and speech.detects_language(self.stt_provider)

    def voice_for(self, lang: str) -> str | None:
        """VOICE_NAMES is a comma list like `en=umar,pcm=idera`; None means the provider's default."""
        for item in self.voice_names.split(","):
            key, _, value = item.partition("=")
            if key.strip() == lang and value.strip():
                return value.strip()
        return None

    @property
    def phone_enabled(self) -> bool:
        return bool(self.twilio_auth_token)

    @property
    def whatsapp_enabled(self) -> bool:
        return all(
            (
                self.meta_app_secret,
                self.webhook_verify_token,
                self.whatsapp_token,
                self.whatsapp_phone_number_id,
            )
        )


def _strip_comment(value: str) -> str:
    value = value.strip()
    if value[:1] in ("'", '"'):
        return value  # python-dotenv already handled quoted values
    idx = value.find(" #")
    if idx != -1:
        value = value[:idx]
    return value.strip()


def _coerce(name: str, value: str):
    if name in ("threshold", "lang_min", "stt_timeout"):
        try:
            return float(value)
        except ValueError as exc:
            raise ConfigError(f"{name.upper()} must be a number, got {value!r}") from exc
    if name == "include_drafts":
        return value.strip().lower() in ("1", "true", "yes", "on")
    return value
