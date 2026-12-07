"""Web review screen routes (/app). Synthetic scenes and temp folders only."""
from __future__ import annotations

import asyncio
import html
import importlib
import json
import re
import sqlite3

import cv2
import numpy as np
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
    monkeypatch.setenv("ERI_GUESTS", "")            # whatever .env says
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
    c.post("/language", data={"csrf": _csrf(c), "language": "pcm", "next": "/app/check"})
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


# ---------- candidates, waiting list, caching ----------

def _two_candidates(mod, rid: str) -> list[int]:
    """Make the second candidate of a stored report a possible match, so there is a choice to make."""
    rep = json.loads(mod.db.execute("SELECT report FROM reports WHERE id=?", (rid,)).fetchone()[0])
    rep["candidates"][1]["label"] = "possible"
    mod.db.execute("UPDATE reports SET report=? WHERE id=?", (json.dumps(rep), rid))
    mod.db.commit()
    return [c["item_id"] for c in rep["candidates"]]


def test_any_close_candidate_can_be_opened_and_confirmed(web):
    mod, images = web
    c = _client(mod, "key-a")
    rid = _submit_photo(c, cv2.imread(str(images / "a001.png")))
    ids = _two_candidates(mod, rid)
    page = c.get(f"/app/reports/{rid}").text
    assert "Confirm candidate 1" in page and f"/app/reports/{rid}?c=2#ev-h" in page
    assert f"/app/reports/{rid}?c=3" not in page                       # not_found rows don't open
    page = c.get(f"/app/reports/{rid}?c=2").text
    assert "Confirm candidate 2" in page and f'name="item_id" value="{ids[1]}"' in page
    for bad in ("3", "99", "0", "x", "-1", "²"):
        assert "Confirm candidate 1" in c.get(f"/app/reports/{rid}", params={"c": bad}).text
    c.post(f"/app/reports/{rid}/decide", data={"csrf": _csrf(c), "decision": "confirm", "item_id": str(ids[1])})
    page = c.get(f"/app/reports/{rid}").text
    assert "Confirmed by amina: candidate 2." in page
    assert f"/app/media/thumb/{ids[1]}" in page                        # opens on the confirmed one


def test_not_found_report_does_not_wait_for_a_decision(web):
    mod, _ = web
    c = _client(mod, "key-a")
    rid = _submit_photo(c, np.full((300, 400, 3), 127, np.uint8))
    page = c.get(f"/app/reports/{rid}").text
    assert "Not found in archive of 6 items. This does not mean the item is new or authentic." in page
    assert "Confirm candidate" not in page
    assert f"/app/reports/{rid}" not in c.get("/app/reports?filter=open").text
    row = c.get("/app/reports").text
    assert f"/app/reports/{rid}" in row and "status-none" in row


def test_old_reports_stay_reachable(web):
    mod, _ = web
    rep = json.dumps({"label": "strong", "candidates": [{"meta": {}}], "status": "unconfirmed"})
    done = json.dumps({"label": "strong", "candidates": [{"meta": {}}], "status": "rejected", "decided_by": "amina"})
    mod.db.execute("INSERT INTO reports VALUES ('oldest', 'amina', '2026-01-01T00:00:00+00:00', ?)", (done,))
    mod.db.executemany("INSERT INTO reports VALUES (?, 'bayo', ?, ?)",
                       [(f"r{i}", f"2026-02-01T00:{i // 60:02}:{i % 60:02}+00:00", rep) for i in range(620)])
    mod.db.commit()
    c = _client(mod, "key-a")
    assert "/app/reports/oldest" in c.get("/app/reports?filter=rejected").text
    assert "/app/reports/oldest" in c.get("/app/check").text           # own recent checks
    page = c.get("/app/reports").text
    assert page.count('class="t-when"') == 20 and "page=2" in page


def test_images_may_be_cached_privately_but_pages_may_not(web):
    mod, _ = web
    c = _client(mod, "key-a")
    assert c.get("/app/media/thumb/1").headers["cache-control"] == "private, max-age=3600"
    assert c.get("/app/check").headers["cache-control"] == "no-store"
    assert _client(mod).get("/app/media/thumb/1").status_code == 401


def test_search_runs_outside_the_event_loop(web, monkeypatch):
    mod, images = web
    loops, real = [], mod.match

    def spy(*a, **kw):
        try:
            loops.append(asyncio.get_running_loop())
        except RuntimeError:
            loops.append(None)
        return real(*a, **kw)

    monkeypatch.setattr(mod, "match", spy)
    img = cv2.imread(str(images / "a001.png"))
    c = _client(mod, "key-a")
    _submit_photo(c, img)
    c.post("/submit", headers={"X-API-Key": "key-a"}, files={"file": ("q.png", _png(img), "image/png")})
    assert loops == [None, None]


# ---------- language menu and camera ----------

def test_language_menu_is_on_every_page_and_returns_to_it(web):
    mod, _ = web
    visitor = _client(mod)
    for path in ("/", "/app/login"):
        assert "data-lang-menu" in visitor.get(path).text
    c = _client(mod, "key-a")
    for path in ("/app/check", "/app/reports", "/app/account"):
        assert "data-lang-menu" in c.get(path).text
    page = c.get("/app/check?mode=text&e=err_no_text").text
    assert 'name="next" value="/app/check?mode=text"' in page            # keeps the tab, drops the old message
    r = c.post("/language", data={"csrf": _csrf(c), "language": "pcm", "next": "/app/check?mode=text"},
               follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/app/check?mode=text"
    assert mod.saved_language("amina") == "pcm"
    assert "Wetin you wan check?" in c.get("/app/check").text
    assert '<html lang="pcm">' in c.get("/").text                         # the landing page follows


def test_visitor_language_is_a_cookie_with_the_language_only(web):
    mod, _ = web
    c = _client(mod)
    r = c.post("/language", data={"language": "pcm", "next": "/app/login"}, follow_redirects=False)
    assert r.headers["location"] == "/app/login"
    assert dict(c.cookies) == {"eri_lang": "pcm"}
    assert '<html lang="pcm">' in c.get("/app/login").text


def test_language_menu_refuses_bad_input(web):
    mod, _ = web
    c = _client(mod)
    for nxt in ("https://evil.example", "//evil.example", "/\\evil.example", ""):
        r = c.post("/language", data={"language": "en", "next": nxt}, follow_redirects=False)
        assert r.headers["location"] == "/app/check"
    c = _client(mod)
    c.post("/language", data={"language": "<script>", "next": "/"})
    assert "eri_lang" not in c.cookies
    c = _client(mod, "key-a")
    c.post("/language", data={"csrf": "wrong", "language": "pcm", "next": "/"})
    assert mod.saved_language("amina") is None and "eri_lang" not in c.cookies


def test_signing_in_keeps_the_saved_language_or_adopts_the_visitor_choice(web):
    mod, _ = web
    mod.set_language("bayo", "en")
    for key, who, want in (("key-a", "amina", "pcm"), ("key-b", "bayo", "en")):
        c = _client(mod)
        c.post("/language", data={"language": "pcm", "next": "/"})
        c.post("/app/login", data={"key": key})
        assert mod.saved_language(who) == want and c.cookies["eri_lang"] == want


def test_take_photo_button_and_camera_policy(web):
    mod, _ = web
    r = _client(mod, "key-a").get("/app/check")
    assert "data-take-photo" in r.text and "data-cam-shoot" in r.text
    assert " style=" not in r.text and not re.search(r"<script(?![^>]*\bsrc=)", r.text)
    assert r.headers["permissions-policy"] == "camera=(self), microphone=(), geolocation=()"


def test_account_has_no_language_form(web):
    mod, _ = web
    c = _client(mod, "key-a")
    page = c.get("/app/account").text
    assert 'type="radio"' not in page and "Sign out" in page
    assert c.post("/app/account/language", data={"language": "pcm"}).status_code == 404


def test_theme_button_is_on_check_only_and_applies_everywhere(web):
    mod, images = web
    c = _client(mod, "key-a")
    rid = _submit_photo(c, cv2.imread(str(images / "a001.png")))
    pages = ("/app/check", "/app/check?mode=text", "/app/reports", f"/app/reports/{rid}", "/app/account")
    for path in pages:
        page = c.get(path).text
        assert ("data-theme-form" in page) == path.startswith("/app/check")
        assert " data-theme=" not in page                                 # follows the device until chosen
    for theme in ("dark", "light"):
        r = c.post("/app/theme", data={"csrf": _csrf(c), "theme": theme, "next": "/app/check?mode=text"},
                   follow_redirects=False)
        assert r.headers["location"] == "/app/check?mode=text"
        assert all(f'<html lang="en" data-theme="{theme}">' in c.get(p).text for p in pages)
    c.post("/app/theme", data={"csrf": _csrf(c), "theme": "x\"><script>", "next": "/app/check"})
    c.post("/app/theme", data={"csrf": "wrong", "theme": "dark", "next": "/app/check"})
    assert c.cookies["eri_theme"] == "light"


def test_both_dark_colour_lists_are_the_same(web):
    mod, _ = web
    css = _client(mod).get("/app/static/app.css").text
    device = re.search(r':root:not\(\[data-theme="light"\]\) \{(.*?)\}', css, re.S).group(1).split()
    chosen = re.search(r':root\[data-theme="dark"\] \{(.*?)\}', css, re.S).group(1).split()
    assert device == chosen and "--paper:" in device


def test_sign_in_from_before_the_cookie_covered_the_whole_site(web):
    """That cookie was limited to /app, so /language never saw it: the menu did nothing and sign-out didn't work."""
    mod, _ = web
    c = _client(mod)
    c.cookies.set("eri_session", mod.app.state.web_signer.issue("amina")[0], domain="testserver.local", path="/app")
    if c.get("/app/check", follow_redirects=False).status_code == 303:      # asked to sign in again, once
        c.post("/app/login", data={"key": "key-a"})
    c.post("/language", data={"csrf": _csrf(c), "language": "pcm", "next": "/app/check"})
    assert "Wetin you wan check?" in c.get("/app/check").text
    c.post("/app/logout", data={"csrf": _csrf(c)})
    assert c.get("/app/check", follow_redirects=False).status_code == 303
