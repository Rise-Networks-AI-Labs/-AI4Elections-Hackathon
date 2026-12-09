"""Speech-to-text interface.

Muiz owns the provider choice (the bake-off). This module gives every channel
one way in: transcribe(), which converts any audio to 16 kHz mono WAV with
ffmpeg, enforces the length limits and calls the provider named in
STT_PROVIDER. Audio and transcripts are never written to disk here.
"""

from __future__ import annotations

import shutil
import struct
import subprocess
from dataclasses import dataclass
from typing import Callable

MAX_BYTES = 5 * 1024 * 1024
MAX_SECONDS = 60.0
MIN_SECONDS = 0.3
FFMPEG_TIMEOUT = 30


class SpeechError(Exception):
    CODES = ("speech_failed", "unsupported_audio", "audio_too_long")

    def __init__(self, code: str, message: str = ""):
        if code not in self.CODES:
            raise ValueError(f"unknown speech error code {code!r}")
        super().__init__(message or code)
        self.code = code
        self.message = message or code


@dataclass(frozen=True)
class ProviderResult:
    text: str
    lang: str | None
    lang_confidence: float | None


@dataclass(frozen=True)
class Transcript:
    text: str
    lang: str | None
    lang_confidence: float | None
    seconds: float


ProviderFn = Callable[[bytes, object, "str | None"], ProviderResult]
_PROVIDERS: dict[str, ProviderFn] = {}
_NO_LANGUAGE_DETECTION: set[str] = set()


def register_provider(name: str, fn: ProviderFn, detects_language: bool = True) -> None:
    """fn(wav_16k_mono_bytes, settings, lang_hint) -> ProviderResult

    detects_language=False marks a provider that never reports the spoken
    language; Verity then lets the matcher choose instead of asking the caller.
    """
    _PROVIDERS[name] = fn
    if detects_language:
        _NO_LANGUAGE_DETECTION.discard(name)
    else:
        _NO_LANGUAGE_DETECTION.add(name)


def detects_language(name: str) -> bool:
    return name not in _NO_LANGUAGE_DETECTION


def providers() -> list[str]:
    return sorted(_PROVIDERS)


def to_wav_16k(audio: bytes, mime_type: str | None = None) -> bytes:
    """Convert any audio ffmpeg understands to 16 kHz mono 16-bit WAV."""
    if not audio:
        raise SpeechError("unsupported_audio", "empty audio")
    if shutil.which("ffmpeg") is None:
        raise SpeechError("speech_failed", "ffmpeg is not installed")
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-ac", "1", "-ar", "16000", "-f", "wav", "pipe:1"]
    try:
        proc = subprocess.run(cmd, input=audio, capture_output=True, timeout=FFMPEG_TIMEOUT, check=False)
    except FileNotFoundError as exc:
        raise SpeechError("speech_failed", "ffmpeg is not installed") from exc
    except subprocess.TimeoutExpired as exc:
        raise SpeechError("unsupported_audio", "ffmpeg timed out") from exc
    if proc.returncode != 0 or len(proc.stdout) <= 44:
        raise SpeechError("unsupported_audio", f"could not decode {mime_type or 'audio'}")
    return proc.stdout


def wav_seconds(wav: bytes) -> float:
    """Length of a WAV from the bytes after its `data` chunk header.

    ffmpeg writes placeholder sizes in the header when it outputs to a pipe, so
    the declared sizes can't be trusted.
    """
    if len(wav) < 12 or wav[:4] != b"RIFF" or wav[8:12] != b"WAVE":
        raise SpeechError("unsupported_audio", "not a WAV file")
    pos = 12
    byte_rate = None
    while pos + 8 <= len(wav):
        chunk_id = wav[pos:pos + 4]
        size = struct.unpack("<I", wav[pos + 4:pos + 8])[0]
        if chunk_id == b"fmt ":
            channels, rate = struct.unpack("<HI", wav[pos + 10:pos + 16])
            bits = struct.unpack("<H", wav[pos + 22:pos + 24])[0]
            byte_rate = rate * channels * bits // 8
        elif chunk_id == b"data":
            if not byte_rate:
                raise SpeechError("unsupported_audio", "WAV without a fmt chunk")
            return (len(wav) - (pos + 8)) / byte_rate
        pos += 8 + size + (size & 1)
    raise SpeechError("unsupported_audio", "WAV without a data chunk")


def normalize_lang(code: str | None) -> str | None:
    if not code:
        return None
    return code.strip().lower().replace("_", "-").split("-")[0] or None


def transcribe(audio: bytes, mime_type: str | None, settings, lang_hint: str | None = None) -> Transcript:
    if len(audio) > MAX_BYTES:
        raise SpeechError("audio_too_long", "audio over 5 MB")
    name = getattr(settings, "stt_provider", "") or ""
    provider = _PROVIDERS.get(name)
    if provider is None:
        raise SpeechError("speech_failed", f"speech provider {name!r} is not registered")
    wav = to_wav_16k(audio, mime_type)
    seconds = wav_seconds(wav)
    if seconds > MAX_SECONDS:
        raise SpeechError("audio_too_long", f"audio is {seconds:.1f} s")
    if seconds < MIN_SECONDS:
        raise SpeechError("speech_failed", "audio too short")
    try:
        result = provider(wav, settings, lang_hint)
    except SpeechError:
        raise
    except Exception as exc:  # noqa: BLE001 - any provider failure is a speech failure
        raise SpeechError("speech_failed", f"provider error: {type(exc).__name__}") from exc
    text = (result.text or "").strip() if result else ""
    if not text:
        raise SpeechError("speech_failed", "empty transcript")
    conf = result.lang_confidence
    return Transcript(
        text=text,
        lang=normalize_lang(result.lang),
        lang_confidence=None if conf is None else float(conf),
        seconds=seconds,
    )


def deepgram(wav: bytes, settings, lang_hint: str | None) -> ProviderResult:
    """Deepgram pre-recorded transcription.

    BAKE-OFF CANDIDATE ONLY: verify the parameters and response fields against
    Deepgram's current docs (https://developers.deepgram.com) before relying on it.
    """
    import httpx

    params = {"model": getattr(settings, "stt_model", "") or "nova-3-general", "smart_format": "true"}
    if lang_hint == "en":
        params["language"] = "en"
    else:
        params["detect_language"] = "true"
    resp = httpx.post(
        "https://api.deepgram.com/v1/listen",
        params=params,
        headers={"Authorization": f"Token {settings.stt_api_key}", "Content-Type": "audio/wav"},
        content=wav,
        timeout=float(getattr(settings, "stt_timeout", 20.0) or 20.0),
    )
    resp.raise_for_status()
    channel = resp.json()["results"]["channels"][0]
    alt = channel["alternatives"][0]
    return ProviderResult(
        text=alt.get("transcript", ""),
        lang=channel.get("detected_language"),
        lang_confidence=channel.get("language_confidence"),
    )


register_provider("deepgram", deepgram)


def _register_yarngpt() -> None:
    from engine.yarngpt import yarngpt_stt

    register_provider("yarngpt", yarngpt_stt, detects_language=False)


_register_yarngpt()
