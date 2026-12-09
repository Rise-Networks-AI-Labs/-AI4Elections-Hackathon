from xml.etree import ElementTree as ET

import httpx
import pytest

from engine import speech
from engine.yarngpt import YarnGPTClient, YarnGPTError, yarngpt_stt
from tests.conftest import make_audio, needs_ffmpeg

BASE = "https://api.yarngpt.ai"


class FakeHttp:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, headers=None, **kwargs):
        self.calls.append({"method": method, "url": url, "headers": headers or {}, **kwargs})
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def resp(status=200, json=None, content=None):
    return httpx.Response(status, json=json, content=content, request=httpx.Request("GET", "https://x"))


def client(responses, **kw):
    sleeps = []
    http = FakeHttp(responses)
    c = YarnGPTClient("sk_test", BASE, http=http, sleep=sleeps.append, **kw)
    return c, http, sleeps


# -- client --------------------------------------------------------------------


def test_needs_a_key():
    with pytest.raises(YarnGPTError):
        YarnGPTClient("")


def test_transcribe_uploads_and_polls():
    c, http, sleeps = client([
        resp(202, json={"job_id": "j1", "status": "queued"}),
        resp(200, json={"status": "processing", "percentage": 0}),
        resp(200, json={"status": "completed", "percentage": 100, "transcript": "I fit vote if I no get PVC"}),
    ])
    assert c.transcribe(b"RIFFwav") == "I fit vote if I no get PVC"
    upload, poll1, poll2 = http.calls
    assert upload["method"] == "POST" and upload["url"] == f"{BASE}/api/v1/asr"
    assert upload["headers"]["Authorization"] == "Bearer sk_test"
    assert 1 <= len(upload["headers"]["Idempotency-Key"]) <= 64 and ":" not in upload["headers"]["Idempotency-Key"]
    assert upload["files"]["file"] == ("question.wav", b"RIFFwav", "audio/wav")
    assert "target_language" not in str(upload)
    assert poll1["url"] == f"{BASE}/api/v1/asr/j1"
    assert sleeps == [1.0]


def test_transcribe_failed_job():
    c, _, _ = client([
        resp(202, json={"job_id": "j1"}),
        resp(200, json={"status": "failed", "error_code": "PROVIDER_ERROR"}),
    ])
    with pytest.raises(YarnGPTError, match="PROVIDER_ERROR"):
        c.transcribe(b"x")


def test_transcribe_times_out():
    t = [0.0]

    def sleep(s):
        t[0] += s

    http = FakeHttp([resp(202, json={"job_id": "j1"})] + [resp(200, json={"status": "processing"})] * 50)
    c = YarnGPTClient("sk", BASE, http=http, sleep=sleep, clock=lambda: t[0], timeout=10)
    with pytest.raises(YarnGPTError, match="did not finish"):
        c.transcribe(b"x")


def test_transcribe_whole_job_within_stt_timeout():
    """Upload time counts too: a slow upload leaves less time for polling."""
    t = [0.0]

    def sleep(s):
        t[0] += s

    class SlowHttp(FakeHttp):
        def request(self, method, url, headers=None, **kwargs):
            t[0] += 8 if method == "POST" else 0.5  # the upload takes 8 s
            return super().request(method, url, headers=headers, **kwargs)

    http = SlowHttp([resp(202, json={"job_id": "j1"})] + [resp(200, json={"status": "processing"})] * 50)
    c = YarnGPTClient("sk", BASE, http=http, sleep=sleep, clock=lambda: t[0], timeout=20)
    with pytest.raises(YarnGPTError):
        c.transcribe(b"x")
    assert t[0] <= 20
    # Every HTTP call is given at most the time that is left.
    assert all(call["timeout"] <= 20 for call in http.calls)
    assert http.calls[-1]["timeout"] < 20


def test_no_retry_after_the_deadline():
    t = [0.0]

    class SlowFail(FakeHttp):
        def request(self, method, url, headers=None, **kwargs):
            t[0] += 19.5
            return super().request(method, url, headers=headers, **kwargs)

    http = SlowFail([resp(503), resp(202, json={"job_id": "j1"})])
    c = YarnGPTClient("sk", BASE, http=http, sleep=lambda s: None, clock=lambda: t[0], timeout=20)
    with pytest.raises(YarnGPTError, match="HTTP 503"):
        c.transcribe(b"x")
    assert len(http.calls) == 1


def test_stt_client_uses_stt_timeout(settings):
    s = settings.with_overrides(stt_api_key="sk", stt_timeout=7.0)
    assert YarnGPTClient.for_stt(s).timeout == 7.0
    assert YarnGPTClient.for_stt(settings.with_overrides(stt_api_key="sk")).timeout == 20.0


def test_retries_5xx_once_with_same_key():
    c, http, _ = client([resp(503), resp(202, json={"job_id": "j1"}), resp(200, json={"status": "completed", "transcript": ""})])
    assert c.transcribe(b"x") == ""
    assert http.calls[0]["headers"]["Idempotency-Key"] == http.calls[1]["headers"]["Idempotency-Key"]


def test_4xx_is_not_retried():
    c, http, _ = client([resp(402, json={"error": {"code": "QUOTA_EXCEEDED"}})])
    with pytest.raises(YarnGPTError, match="QUOTA_EXCEEDED"):
        c.transcribe(b"x")
    assert len(http.calls) == 1


def test_synthesize_job_downloads_without_api_key():
    c, http, _ = client([
        resp(202, json={"job_id": "t1", "status": "queued"}),
        resp(200, json={"status": "completed", "audio_url": "https://storage.example/t1.mp3?sig=abc"}),
        resp(200, content=b"ID3mp3"),
    ])
    assert c.synthesize("Hello.", voice="umar") == b"ID3mp3"
    post, poll, download = http.calls
    assert post["url"] == f"{BASE}/api/v1/tts"
    assert post["json"] == {"text": "Hello.", "output_format": "mp3", "voice": "umar"}
    assert "Idempotency-Key" in post["headers"]
    assert poll["url"] == f"{BASE}/api/v1/status/t1"
    assert download["url"].startswith("https://storage.example/")
    assert "Authorization" not in download["headers"]


def test_synthesize_failed():
    c, _, _ = client([resp(202, json={"job_id": "t1"}), resp(200, json={"status": "failed", "user_message": "Out of credits"})])
    with pytest.raises(YarnGPTError, match="Out of credits"):
        c.synthesize("Hello.")


def test_speak_real_time():
    c, http, _ = client([resp(200, content=b"ID3live")])
    assert c.speak("Hello.", output_format="mp3") == b"ID3live"
    call = http.calls[0]
    assert call["url"] == f"{BASE}/api/v1/streaming/conversation"
    assert call["json"] == {"text": "Hello.", "output_format": "mp3"}
    assert "Idempotency-Key" in call["headers"]


# -- as the speech-to-text provider ----------------------------------------------------


def test_registered_without_language_detection():
    assert "yarngpt" in speech.providers()
    assert not speech.detects_language("yarngpt")
    assert speech.detects_language("deepgram")


def test_provider_result(monkeypatch, settings):
    monkeypatch.setattr(YarnGPTClient, "transcribe", lambda self, wav: "Can I vote without a PVC?")
    r = yarngpt_stt(b"wav", settings.with_overrides(stt_api_key="sk"), None)
    assert r == speech.ProviderResult("Can I vote without a PVC?", None, None)


@needs_ffmpeg
def test_service_lets_matcher_pick_language(settings, fake_stt):
    from engine.service import Verity

    speech.register_provider("fake-nolang", fake_stt, detects_language=False)
    v = Verity(settings.with_overrides(stt_provider="fake-nolang"))
    fake_stt.text, fake_stt.lang, fake_stt.conf = "I fit vote if I no get PVC", None, None
    reply, _ = v.ask_audio(*make_audio(1.0))
    assert (reply.type, reply.card_id, reply.lang) == ("answer", "C-901", "pcm")  # no language check
    # a provider that detects language still asks when it can't tell
    reply, _ = Verity(settings).ask_audio(*make_audio(1.0))
    assert reply.type == "language_check"


# -- real-time voice on the phone line ----------------------------------------------------


class FakeTTS:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []

    def speak(self, text, voice=None, output_format="mp3"):
        self.calls.append((text, voice))
        if self.fail:
            raise YarnGPTError("down")
        return b"ID3" + text.encode()


@pytest.fixture
def tts_phone(verity, settings):
    from channels.phone import PhoneHandler

    tts = FakeTTS()
    return PhoneHandler(verity, settings.with_overrides(voice_names="en=umar,pcm=idera"), tts=tts), tts


def test_phone_lines_voiced_by_yarngpt(tts_phone):
    phone, tts = tts_phone
    root = ET.fromstring(phone.answer("I fit vote if I no get PVC", 0, "https://v.example"))
    play = root[0]
    assert play.tag == "Play" and play.text.startswith("https://v.example/webhooks/phone/tts/")
    key = play.text.rsplit("/", 1)[1].removesuffix(".mp3")
    assert phone.tts_mp3(key).startswith(b"ID3TEST ANSWER")
    assert tts.calls[0][1] == "idera"  # Pidgin answer uses the Pidgin voice
    assert root.find("Gather").find("Play") is not None
    n = len(tts.calls)
    phone.answer("I fit vote if I no get PVC", 0, "https://v.example")
    assert len(tts.calls) == n  # cached, not synthesised again


def test_phone_falls_back_to_say(verity, settings, capsys):
    from channels.phone import PhoneHandler

    phone = PhoneHandler(verity, settings, tts=FakeTTS(fail=True))
    root = ET.fromstring(phone.answer("Can I vote without a PVC?", 0, "https://v.example"))
    assert root[0].tag == "Say" and root[0].text.startswith("TEST ANSWER")
    assert "using <Say>" in capsys.readouterr().err


def test_phone_tts_route(settings, verity):
    from fastapi.testclient import TestClient

    from channels.phone import twilio_signature
    from engine.api import create_app

    app = create_app(settings, verity=verity)
    app.state.phone.tts = FakeTTS()
    with TestClient(app) as c:
        data = {"CallSid": "CA1"}
        sig = twilio_signature("twilio-token", "http://testserver/webhooks/phone/voice", data.items())
        xml = c.post("/webhooks/phone/voice", data=data, headers={"X-Twilio-Signature": sig}).text
        url = ET.fromstring(xml).find("Gather").find("Play").text
        r = c.get(url.replace("http://testserver", ""))
        assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg"
        assert r.content.startswith(b"ID3Hi, I'm Verity")
        assert c.get("/webhooks/phone/tts/" + "0" * 32 + ".mp3").status_code == 404


def test_phone_builds_yarngpt_client_from_settings(verity, settings):
    from channels.phone import PhoneHandler

    assert PhoneHandler(verity, settings).tts is None
    phone = PhoneHandler(verity, settings.with_overrides(voice_provider="yarngpt", voice_api_key="sk"))
    assert isinstance(phone.tts, YarnGPTClient)


# -- card clip script ------------------------------------------------------------------------


class FakeSynth:
    def __init__(self, fail_on=None):
        self.texts = []
        self.fail_on = fail_on

    def synthesize(self, text, voice=None, output_format="mp3"):
        self.texts.append((text, voice))
        if self.fail_on and self.fail_on in text:
            raise YarnGPTError("no credits")
        return b"mp3"


def test_make_clips(store, tmp_path):
    from scripts.make_card_audio import make_clips

    synth = FakeSynth()
    made, skipped, failed = make_clips(store, synth, tmp_path, {"pcm": "idera"}, convert=lambda b: b"ogg")
    assert len(made) == 12 and not skipped and not failed
    assert (tmp_path / "C-901.pcm.ogg").read_bytes() == b"ogg"
    texts = dict(((t, v) for t, v in synth.texts))
    assert any(t.endswith("Source: TEST SOURCE (dev only).") for t in texts)
    assert ("Verity only explains how voting works. It doesn't give views on candidates or parties.", None) in synth.texts
    assert any(v == "idera" for _, v in synth.texts)

    made, skipped, failed = make_clips(store, FakeSynth(), tmp_path, {}, convert=lambda b: b"ogg")
    assert not made and len(skipped) == 12
    made, skipped, failed = make_clips(store, FakeSynth("confirm"), tmp_path, {}, force=True, only={"C-000"}, convert=lambda b: b"ogg")
    assert len(failed) == 2 and not made


def test_make_card_audio_needs_config(monkeypatch, capsys):
    from scripts.make_card_audio import main

    monkeypatch.setenv("VOICE_PROVIDER", "")
    assert main(["--list-voices"]) == 1
    assert "VOICE_PROVIDER=yarngpt" in capsys.readouterr().out


@needs_ffmpeg
def test_ogg_conversion():
    from scripts.make_card_audio import to_ogg_opus

    wav, _ = make_audio(1.0, "ogg")
    assert to_ogg_opus(wav)[:4] == b"OggS"
