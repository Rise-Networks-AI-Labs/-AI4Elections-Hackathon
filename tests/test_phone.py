import base64
import hashlib
import hmac
import sqlite3
from xml.etree import ElementTree as ET

import pytest

from channels.phone import MAX_QUESTIONS, PhoneHandler, twilio_signature, verify_twilio_signature
from tests.conftest import make_audio, needs_ffmpeg

BASE = "https://verity.example"


@pytest.fixture
def phone(verity, settings):
    return PhoneHandler(verity, settings)


def parse(xml):
    root = ET.fromstring(xml)
    assert root.tag == "Response"
    return root


def verbs(xml):
    return [el.tag for el in parse(xml)]


# -- signatures ------------------------------------------------------------------


def test_signature_algorithm():
    url = "https://verity.example/webhooks/phone/answer?n=1"
    params = [("SpeechResult", "Can I vote?"), ("CallSid", "CA123"), ("AccountSid", "AC1")]
    data = url + "AccountSidAC1" + "CallSidCA123" + "SpeechResultCan I vote?"
    expected = base64.b64encode(hmac.new(b"tok", data.encode(), hashlib.sha1).digest()).decode()
    assert twilio_signature("tok", url, params) == expected
    assert verify_twilio_signature("tok", url, params, expected)
    assert not verify_twilio_signature("tok", url + "0", params, expected)
    assert not verify_twilio_signature("other", url, params, expected)
    assert not verify_twilio_signature("tok", url, params, None)
    assert not verify_twilio_signature("", url, params, expected)


# -- call flow -------------------------------------------------------------------


def test_greeting_gathers_speech(phone):
    root = parse(phone.voice())
    gather = root.find("Gather")
    assert gather.get("input") == "speech" and gather.get("language") == "en-NG"
    assert gather.get("action") == "/webhooks/phone/answer?n=0"
    assert gather.find("Say").text.startswith("Hi, I'm Verity")
    assert root.find("Redirect").text == "/webhooks/phone/voice?retry=1"
    assert verbs(phone.voice(retry=True)) == ["Say", "Hangup"]


def test_answer_says_card_text_without_clip(phone):
    root = parse(phone.answer("Can I vote without a PVC?", 0, BASE))
    first = root[0]
    assert first.tag == "Say"
    assert first.text.startswith("TEST ANSWER") and first.text.endswith("Source: TEST SOURCE (dev only).")
    gather = root.find("Gather")
    assert gather.get("action") == "/webhooks/phone/answer?n=1"
    assert gather.find("Say").text == "You can ask another question now, or hang up."


def test_pidgin_question_gets_pidgin_card(phone):
    root = parse(phone.answer("I fit vote if I no get PVC", 0, BASE))
    assert root.find("Gather").find("Say").text.startswith("You fit ask another question")


def test_answer_plays_clip_when_it_exists(phone, audio_dir):
    (audio_dir / "C-901.en.ogg").write_bytes(b"OggS")
    root = parse(phone.answer("Can I vote without a PVC?", 0, BASE))
    assert root[0].tag == "Play"
    assert root[0].text == f"{BASE}/webhooks/phone/audio/C-901/en.mp3"


def test_refusals(phone):
    assert parse(phone.answer("Who should I vote for?", 0, BASE))[0].text.startswith("Verity only explains")
    assert parse(phone.answer("What is the price of rice today?", 0, BASE))[0].text.startswith("We can't confirm")


def test_nothing_heard(phone, verity):
    root = parse(phone.answer("", 0, BASE))
    assert root.find("Gather").find("Say").text.startswith("Sorry, I couldn't hear that")
    assert verity.log.rows(1)[0]["error"] == "speech_failed"


def test_question_limit_ends_call(phone):
    assert verbs(phone.answer("Can I vote without a PVC?", MAX_QUESTIONS - 1, BASE)) == ["Say", "Say", "Hangup"]
    assert verbs(phone.answer("", MAX_QUESTIONS - 1, BASE)) == ["Say", "Hangup"]


def test_errors_still_return_twiml(phone, verity, monkeypatch, capsys):
    monkeypatch.setattr(verity, "ask", lambda *a, **k: 1 / 0)
    assert verbs(phone.answer("hello", 0, BASE)) == ["Say", "Hangup"]
    assert "ZeroDivisionError" in capsys.readouterr().err


def test_xml_is_escaped(phone, verity, monkeypatch):
    from engine.reply import Reply

    monkeypatch.setattr(verity, "ask", lambda *a, **k: Reply("answer", "C-901", "en", "A < B & C"))
    root = parse(phone.answer("x", 0, BASE))
    assert root[0].text == "A < B & C"


def test_caller_number_never_logged(phone, verity, settings):
    phone.answer("Can I vote without a PVC? I am +2348031234567", 0, BASE)
    dump = "\n".join(sqlite3.connect(settings.log_db).iterdump())
    assert "2348031234567" not in dump and "PVC" not in dump


@needs_ffmpeg
def test_audio_mp3(phone, audio_dir):
    assert phone.audio_mp3("C-901", "en") is None
    ogg, _ = make_audio(1.0, "ogg")
    (audio_dir / "C-901.en.ogg").write_bytes(ogg)
    mp3 = phone.audio_mp3("C-901", "en")
    assert mp3 and (mp3[:3] == b"ID3" or mp3[0] == 0xFF)
    assert phone.audio_mp3("C-901", "en") is mp3  # cached
    assert phone.audio_mp3("../C-901", "en") is None


# -- HTTP routes -------------------------------------------------------------------

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from engine.api import create_app  # noqa: E402


@pytest.fixture
def client(settings, verity, graph):
    with TestClient(create_app(settings, verity=verity, graph=graph), raise_server_exceptions=False) as c:
        yield c


def post_signed(client, path, data, token="twilio-token"):
    url = "http://testserver" + path
    sig = twilio_signature(token, url, data.items())
    return client.post(path, data=data, headers={"X-Twilio-Signature": sig})


def test_routes_check_signature(client):
    data = {"CallSid": "CA1", "From": "+2348000000000"}
    assert client.post("/webhooks/phone/voice", data=data).status_code == 403
    assert post_signed(client, "/webhooks/phone/voice", data, token="wrong").status_code == 403
    r = post_signed(client, "/webhooks/phone/voice", data)
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/xml")
    assert parse(r.text).find("Gather") is not None


def test_answer_route(client):
    r = post_signed(client, "/webhooks/phone/answer?n=0", {"CallSid": "CA1", "SpeechResult": "Can I vote without a PVC?", "Confidence": "0.9"})
    assert r.status_code == 200
    assert "Source: TEST SOURCE (dev only)." in parse(r.text)[0].text


def test_public_base_url_used_for_signature(settings, verity):
    s = settings.with_overrides(public_base_url="https://abc.trycloudflare.com")
    with TestClient(create_app(s, verity=verity)) as c:
        data = {"CallSid": "CA1"}
        sig = twilio_signature("twilio-token", "https://abc.trycloudflare.com/webhooks/phone/voice", data.items())
        assert c.post("/webhooks/phone/voice", data=data, headers={"X-Twilio-Signature": sig}).status_code == 200


@needs_ffmpeg
def test_audio_route(client, audio_dir):
    assert client.get("/webhooks/phone/audio/C-901/en.mp3").status_code == 404
    (audio_dir / "C-901.en.ogg").write_bytes(make_audio(1.0, "ogg")[0])
    r = client.get("/webhooks/phone/audio/C-901/en.mp3")
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg"


def test_no_phone_routes_without_token(settings, verity):
    with TestClient(create_app(settings.with_overrides(twilio_auth_token=""), verity=verity)) as c:
        assert c.post("/webhooks/phone/voice").status_code == 404
