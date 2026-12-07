"""What protects a site open to the public: limits, the queue, image sizes, the health check, render.yaml."""
from __future__ import annotations

import struct
import threading
import zlib
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from eri import limits
from eri.limits import Window
from eri.matcher import features
from eri.matcher.features import TooManyPixels, decode_bytes, image_header
from eri.web.i18n import strings
from tests.synthetic import scene
from tests.test_guests import _guest, app, sample_dir  # noqa: F401  (fixtures)
from tests.test_web import _client, _csrf, _png, _submit_photo, web  # noqa: F401


def _where(r) -> str:
    return r.headers["location"]


def _send(c: TestClient, raw: bytes):
    return c.post("/app/check/photo", files={"file": ("q", raw, "image/png")}, data={"csrf": _csrf(c)},
                  follow_redirects=False)


# ---------- counting ----------

def test_window_counts_per_key_and_forgets():
    w = Window(2, 60)
    assert w.add("a", 0) and w.add("a", 1) and not w.add("a", 2) and w.full("a", 2)
    assert w.add("b", 2) and not w.full("b", 2)
    assert w.add("a", 60.5) and not w.add("a", 60.6)        # the first one is over a minute old


def test_window_memory_is_bounded(monkeypatch):
    monkeypatch.setattr(limits, "MAX_KEYS", 3)
    w = Window(1, 60)
    assert all(w.add(k, 0) for k in "abc") and not w.add("d", 1)
    assert w.add("d", 61) and len(w._seen) == 1


# ---------- limits in the app ----------

def test_a_guest_is_slowed_down_and_others_are_not(app):  # noqa: F811
    app.GUEST_CHECKS.limit = 2
    ada, obi, amina = _guest(app), _guest(app), _client(app, "key-a")
    for _ in range(2):
        assert _where(_send(ada, _png(scene(1)))).startswith("/app/reports/")
    assert _where(_send(ada, _png(scene(1)))) == "/app/check?e=err_wait"
    r = ada.post("/app/check/text", data={"csrf": _csrf(ada), "text": "hello"}, follow_redirects=False)
    assert _where(r) == "/app/check?mode=text&e=err_wait"
    assert strings("en")["err_wait"].split(".")[0].replace("'", "&#39;") in ada.get("/app/check?e=err_wait").text
    assert _where(_send(obi, _png(scene(1)))).startswith("/app/reports/")
    for _ in range(3):
        _submit_photo(amina, scene(1))


def test_new_guests_per_address_are_limited(app):  # noqa: F811
    app.GUEST_STARTS.limit = 1
    _guest(app)
    c = TestClient(app.app)
    r = c.post("/app/guest", follow_redirects=False)
    assert r.status_code == 429 and 'role="alert"' in r.text and "eri_signin" not in r.cookies


def test_wrong_keys_are_limited_on_the_page_and_the_api(web):  # noqa: F811
    mod, _ = web
    c = TestClient(mod.app)
    for i in range(mod.WRONG_KEYS.limit):
        r = (c.post("/app/login", data={"key": "nope"}) if i % 2 else
             c.get("/me/settings", headers={"X-API-Key": "nope"}))
        assert r.status_code == 401
    r = c.post("/app/login", data={"key": "key-a"}, follow_redirects=False)
    assert r.status_code == 429 and "Too many wrong keys" in r.text
    assert c.get("/me/settings", headers={"X-API-Key": "key-a"}).status_code == 429


def test_a_full_queue_says_busy_and_recovers(app):  # noqa: F811
    c = _guest(app)
    taken = [app._LINE.acquire(blocking=False) for _ in range(app.MAX_IN_LINE)]
    assert all(taken)
    assert _where(_send(c, _png(scene(1)))) == "/app/check?e=err_busy"
    for _ in taken:
        app._LINE.release()
    assert _where(_send(c, b"not an image")) == "/app/check?e=err_not_image"      # a failure gives its place back
    for _ in range(2):
        assert _where(_send(c, _png(scene(1)))).startswith("/app/reports/")


def test_one_photo_is_opened_at_a_time(app, monkeypatch):  # noqa: F811
    import io
    now, most, lock = 0, 0, threading.Lock()
    real = app.submit_image

    def slow(raw, who):
        nonlocal now, most
        with lock:
            now += 1
            most = max(most, now)
        try:
            return real(raw, who)
        finally:
            with lock:
                now -= 1
    monkeypatch.setattr(app, "submit_image", slow)
    ts = [threading.Thread(target=app.submit_file, args=(io.BytesIO(_png(scene(i))), "amina")) for i in range(5)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert most == 1


def test_huge_bodies_are_refused_unread(web):  # noqa: F811
    mod, _ = web
    c = TestClient(mod.app)
    big = {"Content-Length": str(41 * 1024 * 1024)}
    assert c.post("/submit", content=b"x", headers=big).status_code == 413
    assert _where(c.post("/app/check/photo", content=b"x", headers=big, follow_redirects=False)).endswith("err_too_big")
    assert c.post("/submit", content=iter([b"x"])).status_code == 411                # no length given


# ---------- opening images ----------

def _bomb(w: int, h: int) -> bytes:
    """A tiny PNG that says it is w x h."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\0" * 1000)) + chunk(b"IEND", b""))


@pytest.mark.parametrize("ext, args", [(".jpg", []), (".jpg", [cv2.IMWRITE_JPEG_PROGRESSIVE, 1]), (".png", []),
                                       (".webp", [cv2.IMWRITE_WEBP_QUALITY, 80]),
                                       (".webp", [cv2.IMWRITE_WEBP_QUALITY, 101])])
def test_header_gives_the_real_size(ext, args):
    raw = cv2.imencode(ext, scene(1)[:301, :417], args)[1].tobytes()
    assert image_header(raw)[1:] == (417, 301) and decode_bytes(raw).shape[:2] == (301, 417)


def test_small_file_with_a_huge_picture_is_refused(app, monkeypatch):  # noqa: F811
    raw = _bomb(30_000, 30_000)
    assert len(raw) < 2000
    monkeypatch.setattr(features.cv2, "imdecode", lambda *a: pytest.fail("opened it"))
    with pytest.raises(TooManyPixels):
        decode_bytes(raw)
    assert _where(_send(_guest(app), raw)) == "/app/check?e=err_pixels"


@pytest.mark.parametrize("raw", [b"", b"\xff\xd8", b"\xff\xd8\xff\xe0\x00\x00", b"\xff\xd8" + b"\xff" * 50,
                                 b"BM" + b"0" * 60, b"RIFF0000WEBPVP8X", b"\x89PNG\r\n\x1a\n", _bomb(100, 100)[:40]])
def test_broken_files_are_not_images(raw):
    with pytest.raises(ValueError):
        decode_bytes(raw)


def test_large_jpeg_is_opened_at_half_size():
    raw = cv2.imencode(".jpg", np.zeros((4200, 4200, 3), np.uint8))[1].tobytes()
    assert decode_bytes(raw).shape[:2] == (2100, 2100)


def test_a_guests_stored_copy_is_small_and_has_no_hidden_details(app):  # noqa: F811
    jpg = cv2.imencode(".jpg", cv2.resize(scene(1), (2400, 1600)))[1].tobytes()
    exif = b"Exif\0\0SECRET-PLACE"
    raw = jpg[:2] + b"\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif + jpg[2:]
    rid = _where(_send(_guest(app), raw)).rsplit("/", 1)[1]
    kept = (app.UPLOADS / f"{rid}.bin").read_bytes()
    assert b"SECRET-PLACE" not in kept and max(image_header(kept)[1:]) == 1000
    rid = app.submit_image(raw, "amina")["id"]
    assert (app.UPLOADS / f"{rid}.bin").read_bytes() == raw                           # the learn step needs it whole


# ---------- hosting ----------

def test_health_and_https(app):  # noqa: F811
    assert TestClient(app.app).get("/healthz").json() == {"ok": True}
    c = TestClient(app.app, base_url="https://testserver")
    r = c.post("/app/guest", follow_redirects=False)
    assert "secure" in r.headers["set-cookie"].lower() and "Strict-Transport-Security" in r.headers


def test_without_reviewers_there_is_only_the_guest_button(app, monkeypatch):  # noqa: F811
    monkeypatch.setattr(app, "_KEYS", {})
    page = TestClient(app.app).get("/app/login?tab=reviewer").text
    assert "/app/guest" in page and 'id="key"' not in page and 'class="modes"' not in page


def test_render_file_serves_only_the_sample_with_one_worker():
    text = (Path(__file__).parent.parent / "render.yaml").read_text()
    assert "value: data/demo/archive" in text and "value: data/demo/uploads" in text
    assert "--workers 1" in text and "--proxy-headers" in text and "checksPass" in text
    assert "key: ERI_REVIEWER_KEYS" not in text and "data/archive" not in text


def test_sample_photos_are_searched_once_and_own_photos_always(app, monkeypatch):  # noqa: F811
    calls, real = [], app.match
    monkeypatch.setattr(app, "match", lambda *a: calls.append(1) or real(*a))
    ada, obi = _guest(app), _guest(app)
    seen = []
    for c in (ada, obi):
        r = c.post("/app/check/sample", data={"csrf": _csrf(c), "sample": "flipped"}, follow_redirects=False)
        seen.append(app._report_row(_where(r).rsplit("/", 1)[1]))
    assert len(calls) == 1 and seen[0][0] != seen[1][0] and seen[0][2]["id"] != seen[1][2]["id"]
    assert {**seen[0][2], "id": 0} == {**seen[1][2], "id": 0}
    for c in (ada, obi):
        _send(c, _png(scene(1)))
    assert len(calls) == 3


def test_the_app_gets_ready_in_the_background(app):  # noqa: F811
    stop = threading.Event()
    app._get_ready(stop)
    assert len(app._SAMPLE_RESULTS) == 4 and app._claims is not None
