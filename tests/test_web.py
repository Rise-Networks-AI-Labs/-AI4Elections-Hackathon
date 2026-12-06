"""Web review screen routes (/app). Synthetic scenes and temp folders only."""
from __future__ import annotations

import html
import importlib
import re
import sqlite3

import cv2
import pytest
from fastapi.testclient import TestClient

from eri.matcher.archive import Archive
from eval.degrade import degrade
from tests.synthetic import make_dataset

NOTE = "This tool reports evidence. A person decides."


@pytest.fixture
def web(tmp_path, monkeypatch):
    manifest, images, _ = make_dataset(tmp_path, n_archive=6, n_neg=0)
    Archive(tmp_path / "archive").build_from_manifest(manifest, images, verbose=False)
    monkeypatch.setenv("ERI_ARCHIVE", str(tmp_path / "archive"))
    monkeypatch.setenv("ERI_UPLOADS", str(tmp_path / "uploads"))
    monkeypatch.setenv("ERI_REVIEWER_KEYS", "amina:key-a,bayo:key-b")
    monkeypatch.setenv("ERI_SESSION_SECRET", "test-secret")
    import eri.api.main as mod
    mod = importlib.reload(mod)
    return mod, images


def _client(mod, key: str | None = None) -> TestClient:
    c = TestClient(mod.app)
    if key:
        r = c.post("/app/login", data={"key": key, "next": "/app/check"}, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/app/check"
    return c


def _csrf(c: TestClient, path: str = "/app/check") -> str:
    m = re.search(r'name="csrf" value="([^"]+)"', c.get(path).text)
    assert m
    return m.group(1)


def _png(img) -> bytes:
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def _submit_photo(c: TestClient, img) -> str:
    r = c.post("/app/check/photo", files={"file": ("q.png", _png(img), "image/png")},
               data={"csrf": _csrf(c)}, follow_redirects=False)
    assert r.status_code == 303
    loc = r.headers["location"]
    assert loc.startswith("/app/reports/")
    return loc.rsplit("/", 1)[1]


def _audit(mod) -> list[tuple]:
    db = sqlite3.connect(mod.archive.root / "archive.db")
    return db.execute("SELECT reviewer, item_id, decision FROM audit_log ORDER BY id").fetchall()


# ---------- sign in ----------

@pytest.mark.parametrize("path", ["/app/check", "/app/reports", "/app/account", "/app/reports/abc"])
def test_pages_need_sign_in(web, path):
    mod, _ = web
    r = _client(mod).get(path, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/app/login?next=")


def test_wrong_key_is_refused(web):
    mod, _ = web
    r = _client(mod).post("/app/login", data={"key": "nope"})
    assert r.status_code == 401
    assert "That key isn't recognised" in html.unescape(r.text)


def test_key_never_reaches_a_page_or_cookie(web):
    mod, _ = web
    c = _client(mod, "key-a")
    assert "key-a" not in c.get("/app/check").text
    assert all("key-a" not in v for v in c.cookies.values())


def test_next_must_stay_inside_the_app(web):
    mod, _ = web
    r = _client(mod).post("/app/login", data={"key": "key-a", "next": "https://evil.example"}, follow_redirects=False)
    assert r.headers["location"] == "/app/check"


def test_sign_out_ends_the_session(web):
    mod, _ = web
    c = _client(mod, "key-a")
    c.post("/app/logout", data={"csrf": _csrf(c)})
    assert c.get("/app/check", follow_redirects=False).status_code == 303


# ---------- photo flow ----------

def test_photo_check_report_and_confirm_adds_to_archive(web):
    mod, images = web
    c = _client(mod, "key-a")
    before = len(mod.archive)
    rid = _submit_photo(c, degrade(cv2.imread(str(images / "a002.png")), "jpeg35"))

    page = c.get(f"/app/reports/{rid}").text
    assert page.count(NOTE) == 2
    assert "Archive searched: 6 items" in page
    assert "Confirm candidate 1" in page
    assert f"/app/media/upload/{rid}" in page

    img = c.get(f"/app/media/upload/{rid}")
    assert img.status_code == 200 and img.headers["content-type"] == "image/png"

    r = c.post(f"/app/reports/{rid}/decide", data={"csrf": _csrf(c), "decision": "confirm", "item_id": "3"},
               follow_redirects=False)
    assert r.headers["location"].endswith("?m=msg_recorded")
    page = c.get(f"/app/reports/{rid}").text
    assert "Confirmed by amina: candidate 1." in page
    assert "added to the archive as item" in page
    assert len(mod.archive) == before + 1
    assert [a[2] for a in _audit(mod)] == ["confirm", "archive_add"]

    r = c.post(f"/app/reports/{rid}/decide", data={"csrf": _csrf(c), "decision": "reject", "item_id": "3"},
               follow_redirects=False)
    assert r.headers["location"].endswith("?e=alert_already")
    assert len(_audit(mod)) == 2


def test_reject_adds_nothing(web):
    mod, images = web
    c = _client(mod, "key-a")
    before = len(mod.archive)
    rid = _submit_photo(c, cv2.imread(str(images / "a001.png")))
    c.post(f"/app/reports/{rid}/decide", data={"csrf": _csrf(c), "decision": "reject", "item_id": "2"})
    assert len(mod.archive) == before
    assert "Rejected by amina" in c.get(f"/app/reports/{rid}").text


def test_another_reviewer_cannot_see_the_upload_or_decide(web):
    mod, images = web
    rid = _submit_photo(_client(mod, "key-a"), cv2.imread(str(images / "a001.png")))
    b = _client(mod, "key-b")
    page = b.get(f"/app/reports/{rid}").text
    assert "Only amina, who sent this item, can decide on it." in page
    assert "Confirm candidate" not in page
    assert b.get(f"/app/media/upload/{rid}").status_code == 403
    r = b.post(f"/app/reports/{rid}/decide", data={"csrf": _csrf(b), "decision": "confirm", "item_id": "2"},
               follow_redirects=False)
    assert r.headers["location"].endswith("?e=alert_not_yours")
    assert _audit(mod) == []


def test_deleted_upload_is_gone(web):
    mod, images = web
    c = _client(mod, "key-a")
    rid = _submit_photo(c, cv2.imread(str(images / "a001.png")))
    (mod.UPLOADS / f"{rid}.bin").unlink()
    assert c.get(f"/app/media/upload/{rid}").status_code == 410
    assert "Your copy was deleted after 24 hours." in c.get(f"/app/reports/{rid}").text


def test_csrf_is_required(web):
    mod, images = web
    c = _client(mod, "key-a")
    r = c.post("/app/check/photo", files={"file": ("q.png", _png(cv2.imread(str(images / "a001.png"))), "image/png")},
               data={"csrf": "wrong"}, follow_redirects=False)
    assert r.headers["location"].endswith("e=err_csrf")
    assert mod.db.execute("SELECT COUNT(*) FROM reports").fetchone()[0] == 0


def test_not_an_image(web):
    mod, _ = web
    c = _client(mod, "key-a")
    r = c.post("/app/check/photo", files={"file": ("x.png", b"not an image", "image/png")},
               data={"csrf": _csrf(c)}, follow_redirects=False)
    assert r.headers["location"].endswith("e=err_not_image")


def test_unknown_message_keys_are_not_shown(web):
    mod, _ = web
    c = _client(mod, "key-a")
    assert "<script>" not in c.get("/app/check?e=<script>x</script>").text


def test_missing_report(web):
    mod, _ = web
    r = _client(mod, "key-a").get("/app/reports/does-not-exist")
    assert r.status_code == 404 and "doesn't exist" in html.unescape(r.text)


# ---------- text, list, settings, headers ----------

def test_text_check(web):
    mod, _ = web
    c = _client(mod, "key-a")
    r = c.post("/app/check/text", data={"csrf": _csrf(c, "/app/check?mode=text"),
                                        "text": "Voting has been moved to next week in Kano LGA-2"},
               follow_redirects=False)
    page = c.get(r.headers["location"]).text
    assert "Text check" in page
    assert "Known claims searched: 207" in page
    assert page.count(NOTE) == 2


def test_reports_list_and_filters(web):
    mod, images = web
    c = _client(mod, "key-a")
    rid = _submit_photo(c, cv2.imread(str(images / "a001.png")))
    assert f"/app/reports/{rid}" in c.get("/app/reports").text
    assert f"/app/reports/{rid}" in c.get("/app/reports?filter=open").text
    assert f"/app/reports/{rid}" not in c.get("/app/reports?filter=confirmed").text


def test_language_switch(web):
    mod, _ = web
    c = _client(mod, "key-a")
    c.post("/app/account/language", data={"csrf": _csrf(c, "/app/account"), "language": "pcm"})
    assert "Wetin you wan check?" in c.get("/app/check").text
    assert mod._settings("amina")["language"] == "pcm"


def test_security_headers_and_static(web):
    mod, _ = web
    c = _client(mod)
    r = c.get("/app/login")
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert c.get("/app/static/app.css").status_code == 200
    assert c.get("/app/static/app.js").status_code == 200
