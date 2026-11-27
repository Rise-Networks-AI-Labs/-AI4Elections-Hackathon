"""API auth and .env loading. Synthetic images and temp folders only."""
from __future__ import annotations

import importlib
import os

import cv2
import pytest
from fastapi.testclient import TestClient

from eri.config import load_env
from tests.synthetic import scene


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ERI_ARCHIVE", str(tmp_path / "archive"))
    monkeypatch.setenv("ERI_UPLOADS", str(tmp_path / "uploads"))
    monkeypatch.setenv("ERI_REVIEWER_KEYS", "tester:test-key")
    import eri.api.main as api
    api = importlib.reload(api)         # module reads env at import time
    return TestClient(api.app)


def _png() -> bytes:
    ok, buf = cv2.imencode(".png", scene(1))
    assert ok
    return buf.tobytes()


def test_missing_key_is_401(client):
    r = client.post("/submit", files={"file": ("x.png", _png(), "image/png")})
    assert r.status_code == 401


def test_wrong_key_is_401(client):
    r = client.post("/submit", files={"file": ("x.png", _png(), "image/png")},
                    headers={"X-API-Key": "nope"})
    assert r.status_code == 401


def test_valid_key_gets_report_with_required_fields(client):
    r = client.post("/submit", files={"file": ("x.png", _png(), "image/png")},
                    headers={"X-API-Key": "test-key"})
    assert r.status_code == 200
    rep = r.json()
    assert rep["note"] == "This tool reports evidence. A person decides."
    assert {"archive_size", "archive_updated_at", "candidates", "label"} <= rep.keys()


def test_load_env_reads_file_without_overriding(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("ERI_TEST_FROM_FILE=file\nERI_TEST_ALREADY_SET=file\n")
    monkeypatch.delenv("ERI_TEST_FROM_FILE", raising=False)
    monkeypatch.setenv("ERI_TEST_ALREADY_SET", "env")
    assert load_env(env)
    assert os.environ["ERI_TEST_FROM_FILE"] == "file"
    assert os.environ["ERI_TEST_ALREADY_SET"] == "env"
    monkeypatch.delenv("ERI_TEST_FROM_FILE")


def test_report_id_with_stray_spaces_still_works(client):
    key = {"X-API-Key": "test-key"}
    rep = client.post("/submit", files={"file": ("x.png", _png(), "image/png")}, headers=key).json()
    padded = f"%20{rep['id']}%20"            # what a pasted " id " becomes in the URL
    assert client.get(f"/reports/{padded}", headers=key).status_code == 200
    # Empty test archive, so no candidate to confirm: 400 "not a candidate" (not 404) proves the
    # padded id was found.
    r = client.post(f"/reports/{padded}/decision", headers=key,
                    json={"item_id": 999, "decision": "confirm", "note": "test"})
    assert r.status_code == 400
