import struct

import pytest

from engine import speech
from engine.config import Settings
from tests.conftest import make_audio, needs_ffmpeg


def wav_header_bogus(data_len: int) -> bytes:
    fmt = struct.pack("<4sIHHIIHH", b"fmt ", 16, 1, 1, 16000, 32000, 2, 16)
    return b"RIFF" + b"\xff\xff\xff\xff" + b"WAVE" + fmt + b"data" + b"\xff\xff\xff\xff" + b"\0" * data_len


def test_wav_seconds_ignores_header_sizes():
    assert speech.wav_seconds(wav_header_bogus(32000)) == pytest.approx(1.0)
    with pytest.raises(speech.SpeechError):
        speech.wav_seconds(b"nonsense")


@needs_ffmpeg
@pytest.mark.parametrize("fmt", ["ogg", "webm", "m4a"])
def test_ffmpeg_converts(fmt):
    audio, mime = make_audio(2.0, fmt)
    wav = speech.to_wav_16k(audio, mime)
    assert wav[:4] == b"RIFF"
    assert abs(speech.wav_seconds(wav) - 2.0) < 0.2


@needs_ffmpeg
def test_garbage_is_unsupported():
    with pytest.raises(speech.SpeechError) as e:
        speech.to_wav_16k(b"this is not audio at all" * 10, "audio/ogg")
    assert e.value.code == "unsupported_audio"
    with pytest.raises(speech.SpeechError) as e:
        speech.to_wav_16k(b"", "audio/ogg")
    assert e.value.code == "unsupported_audio"


@needs_ffmpeg
def test_too_long(fake_stt):
    audio, mime = make_audio(61.0, "ogg")
    with pytest.raises(speech.SpeechError) as e:
        speech.transcribe(audio, mime, Settings(stt_provider="fake"))
    assert e.value.code == "audio_too_long"
    assert fake_stt.calls == []


def test_over_5mb_is_too_long(fake_stt):
    with pytest.raises(speech.SpeechError) as e:
        speech.transcribe(b"\0" * (speech.MAX_BYTES + 1), "audio/ogg", Settings(stt_provider="fake"))
    assert e.value.code == "audio_too_long"


@needs_ffmpeg
def test_too_short(fake_stt):
    audio, mime = make_audio(0.1, "ogg")
    with pytest.raises(speech.SpeechError) as e:
        speech.transcribe(audio, mime, Settings(stt_provider="fake"))
    assert e.value.code == "speech_failed"


def test_unregistered_provider():
    with pytest.raises(speech.SpeechError) as e:
        speech.transcribe(b"x", "audio/ogg", Settings(stt_provider="nope"))
    assert e.value.code == "speech_failed"


@needs_ffmpeg
def test_provider_failure_and_empty_transcript(fake_stt):
    audio, mime = make_audio(1.0)
    fake_stt.fail = True
    with pytest.raises(speech.SpeechError) as e:
        speech.transcribe(audio, mime, Settings(stt_provider="fake"))
    assert e.value.code == "speech_failed"
    fake_stt.fail = False
    fake_stt.text = "   "
    with pytest.raises(speech.SpeechError) as e:
        speech.transcribe(audio, mime, Settings(stt_provider="fake"))
    assert e.value.code == "speech_failed"


@needs_ffmpeg
def test_language_codes_normalised(fake_stt):
    audio, mime = make_audio(1.0)
    fake_stt.lang = "en-US"
    t = speech.transcribe(audio, mime, Settings(stt_provider="fake"), lang_hint="en")
    assert t.lang == "en" and t.text == "Can I vote without a PVC?"
    assert fake_stt.calls[-1]["lang_hint"] == "en"
    assert speech.normalize_lang("PCM") == "pcm"
    assert speech.normalize_lang("yo_NG") == "yo"
    assert speech.normalize_lang("") is None


def test_deepgram_is_registered():
    assert "deepgram" in speech.providers()


def test_deepgram_request_shape(monkeypatch):
    import httpx

    seen = {}

    def fake_post(url, params, headers, content, timeout):
        seen.update(url=url, params=params, headers=headers, timeout=timeout)
        body = {"results": {"channels": [{"alternatives": [{"transcript": "hello"}], "detected_language": "en", "language_confidence": 0.9}]}}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", fake_post)
    r = speech.deepgram(b"wav", Settings(stt_api_key="k"), None)
    assert r == speech.ProviderResult("hello", "en", 0.9)
    assert seen["params"]["detect_language"] == "true" and seen["params"]["model"] == "nova-3-general"
    assert seen["headers"]["Authorization"] == "Token k"
    speech.deepgram(b"wav", Settings(stt_api_key="k", stt_model="m"), "en")
    assert seen["params"]["language"] == "en" and seen["params"]["model"] == "m"
