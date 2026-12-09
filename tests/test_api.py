import hashlib
import hmac
import json

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from engine.api import create_app  # noqa: E402
from tests.conftest import make_audio, needs_ffmpeg  # noqa: E402


@pytest.fixture
def client(settings, verity, graph):
    app = create_app(settings, verity=verity, graph=graph)
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


def test_health(client):
    r = client.get("/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["cards_live"] == 6 and body["languages"] == ["en", "pcm"]


def test_ask(client):
    r = client.post("/v1/ask", json={"text": "I fit vote if I no get PVC?"})
    assert r.status_code == 200
    body = r.json()
    assert (body["type"], body["card_id"], body["lang"]) == ("answer", "C-901", "pcm")
    assert body["text"].endswith("Source: TEST SOURCE (dev only).")
    assert "audio_path" not in body
    assert client.post("/v1/ask", json={"text": "Who should I vote for?"}).json()["card_id"] == "C-001"
    assert client.post("/v1/ask", json={"text": "What is the price of rice today?"}).json()["card_id"] == "C-000"
    r = client.post("/v1/ask", json={"text": "Can I vote without a PVC?", "forwarded": True})
    assert r.json()["text"].startswith("Here is what INEC's official guidance says:")


@pytest.mark.parametrize("payload", [
    {"text": ""}, {"text": "x" * 501}, {}, {"text": "hi", "lang": "fr"}, {"text": "hi", "channel": "sms"},
])
def test_invalid_input(client, payload):
    r = client.post("/v1/ask", json=payload)
    assert r.status_code == 400
    assert r.json() == {"error": {"code": "invalid_input", "message": "Please send a shorter question."}}


def test_whitespace_only_is_invalid(client):
    r = client.post("/v1/ask", json={"text": "   "})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_input"


@needs_ffmpeg
def test_ask_audio(client, fake_stt):
    audio, mime = make_audio(1.0)
    r = client.post("/v1/ask/audio", files={"file": ("q.ogg", audio, mime)}, data={"channel": "web"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["card_id"] == "C-901" and body["transcript"] == "Can I vote without a PVC?"


@needs_ffmpeg
def test_ask_audio_speech_failure(client, fake_stt):
    fake_stt.fail = True
    r = client.post("/v1/ask/audio", files={"file": ("q.ogg", make_audio(1.0)[0], "audio/ogg")})
    assert r.status_code == 502
    assert r.json()["error"] == {
        "code": "speech_failed",
        "message": "Sorry, I couldn't hear that. Please try again or type your question.",
    }


@needs_ffmpeg
def test_ask_audio_unsupported(client, fake_stt):
    r = client.post("/v1/ask/audio", files={"file": ("q.ogg", b"not audio" * 20, "audio/ogg")})
    assert r.status_code == 415 and r.json()["error"]["code"] == "unsupported_audio"


def test_ask_audio_too_big(client):
    r = client.post("/v1/ask/audio", files={"file": ("q.ogg", b"\0" * (5 * 1024 * 1024 + 1), "audio/ogg")})
    assert r.status_code == 413 and r.json()["error"]["code"] == "audio_too_long"


def test_reload(client, settings):
    assert client.post("/v1/reload").status_code == 401
    assert client.post("/v1/reload", headers={"X-Reload-Token": "wrong"}).status_code == 401
    r = client.post("/v1/reload", headers={"X-Reload-Token": "reload-me"})
    assert r.status_code == 200 and r.json() == {"cards_live": 6}


def test_reload_bad_cards(client, settings):
    from pathlib import Path

    Path(settings.cards_path).write_text("[]", encoding="utf-8")
    r = client.post("/v1/reload", headers={"X-Reload-Token": "reload-me"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_cards"
    assert client.post("/v1/ask", json={"text": "Can I vote without a PVC?"}).json()["card_id"] == "C-901"


def test_audio(client, audio_dir):
    r = client.get("/v1/audio/C-901/en")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    assert client.get("/v1/audio/..%2F..%2Fetc/en").status_code == 404
    (audio_dir / "C-901.en.ogg").write_bytes(b"OggS")
    r = client.get("/v1/audio/C-901/en")
    assert r.status_code == 200 and r.headers["content-type"] == "audio/ogg" and r.content == b"OggS"


def test_internal_error(client, verity, monkeypatch):
    monkeypatch.setattr(verity, "ask", lambda *a, **k: 1 / 0)
    r = client.post("/v1/ask", json={"text": "hello"})
    assert r.status_code == 500 and r.json()["error"]["code"] == "internal"


def test_webhook(client, graph):
    r = client.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "42"})
    assert r.status_code == 200 and r.text == "42"
    r = client.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "nope", "hub.challenge": "42"})
    assert r.status_code == 403

    payload = {"entry": [{"changes": [{"field": "messages", "value": {"messages": [
        {"from": "2348000000000", "id": "wamid.api1", "type": "text", "text": {"body": "Can I vote without a PVC?"}}
    ]}}]}]}
    body = json.dumps(payload).encode()
    assert client.post("/webhooks/whatsapp", content=body).status_code == 403
    sig = "sha256=" + hmac.new(b"test-secret", body, hashlib.sha256).hexdigest()
    r = client.post("/webhooks/whatsapp", content=body, headers={"X-Hub-Signature-256": sig})
    assert r.status_code == 200 and r.json() == {"status": "ok"}
    assert graph.texts and graph.texts[0][1].endswith("Source: TEST SOURCE (dev only).")

    bad = b"not json"
    sig = "sha256=" + hmac.new(b"test-secret", bad, hashlib.sha256).hexdigest()
    assert client.post("/webhooks/whatsapp", content=bad, headers={"X-Hub-Signature-256": sig}).status_code == 400


def test_no_whatsapp_router_without_config(settings, verity):
    app = create_app(settings.with_overrides(whatsapp_token=""), verity=verity)
    with TestClient(app) as c:
        assert c.get("/webhooks/whatsapp").status_code == 404


def test_web_dir_mounted(settings, verity, tmp_path):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<p>hi</p>", encoding="utf-8")
    app = create_app(settings.with_overrides(web_dir=str(web)), verity=verity)
    with TestClient(app) as c:
        assert c.get("/web/").text == "<p>hi</p>"
