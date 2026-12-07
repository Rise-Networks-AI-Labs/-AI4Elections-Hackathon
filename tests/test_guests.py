"""Guest access: sample archive only, own reports only, practice decisions, everything deleted."""
from __future__ import annotations

import importlib
import json
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from eri import guests, retention
from eri.demo import TRY, build
from eri.matcher.archive import Archive
from eri.wording import has_verdict_word
from tests.synthetic import scene
from tests.test_web import _audit, _client, _csrf, _submit_photo, web  # noqa: F401  (web is a fixture)


@pytest.fixture(scope="module")
def sample_dir(tmp_path_factory):
    out = tmp_path_factory.mktemp("guests") / "sample"
    build(out)
    return out


@pytest.fixture
def app(sample_dir, tmp_path, monkeypatch):
    import shutil
    root = tmp_path / "sample"
    shutil.copytree(sample_dir, root)
    monkeypatch.setenv("ERI_ARCHIVE", str(root / "archive"))
    monkeypatch.setenv("ERI_UPLOADS", str(root / "uploads"))
    monkeypatch.setenv("ERI_REVIEWER_KEYS", "amina:key-a,bayo:key-b,guest-x:key-x")
    monkeypatch.setenv("ERI_SESSION_SECRET", "test-secret")
    monkeypatch.setenv("ERI_GUESTS", "1")
    import eri.api.main as mod
    return importlib.reload(mod)


def _guest(mod) -> TestClient:
    c = TestClient(mod.app)
    r = c.post("/app/guest", data={"next": "/app/check"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/app/check"
    return c


def _try(c: TestClient, name: str = "cropped") -> str:
    r = c.post("/app/check/sample", data={"csrf": _csrf(c), "sample": name}, follow_redirects=False)
    assert r.headers["location"].startswith("/app/reports/"), r.headers["location"]
    return r.headers["location"].rsplit("/", 1)[1]


def _rows(mod, table: str) -> int:
    return sqlite3.connect(mod.archive.root / "archive.db").execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


# ---------- the two locks ----------

def test_guests_are_off_by_default(app, monkeypatch):
    c = _guest(app)
    monkeypatch.delenv("ERI_GUESTS")
    assert c.get("/app/check", follow_redirects=False).status_code == 303           # an open guest session ends too
    page = TestClient(app.app).get("/app/login").text
    assert "/app/guest" not in page and 'id="key"' in page


def test_guests_never_reach_an_archive_that_is_not_the_sample(web, monkeypatch):  # noqa: F811
    mod, _ = web
    monkeypatch.setenv("ERI_GUESTS", "1")
    c = TestClient(mod.app)
    assert c.post("/app/guest", follow_redirects=False).headers["location"] == "/app/login"
    c.cookies.set("eri_signin", mod.app.state.web_signer.issue("guest-00000000")[0])     # even with a valid cookie
    for path in ("/app/check", "/app/reports"):
        assert c.get(path, follow_redirects=False).headers["location"].startswith("/app/login")
    assert c.get("/app/media/thumb/1").status_code == 401 and c.get("/app/media/try/cropped").status_code == 404
    assert "guest" not in c.get("/").text.lower()


def test_adding_anything_to_the_sample_turns_guests_off(app):
    assert app.guests_on()
    Archive(app.archive.root).add_item(scene(1), {"outlet": "x"}, reviewer="amina")
    assert not app.guests_on()


def test_a_reviewer_key_cannot_use_a_guest_name(app):
    assert set(app._KEYS.values()) == {"amina", "bayo"}


# ---------- using it ----------

@pytest.mark.parametrize("lang", ["en", "pcm"])
def test_guest_can_check_every_sample_photo(app, lang):
    c = _guest(app)
    c.post("/language", data={"csrf": _csrf(c), "language": lang, "next": "/app/check"})
    for name in TRY:
        assert c.get(f"/app/media/try/{name}").headers["content-type"] == "image/jpeg"
        page = c.get(f"/app/reports/{_try(c, name)}").text
        assert f'<html lang="{lang}"' in page and "This tool reports evidence. A person decides." in page
        assert ("b-not_found" if name == "not-in-archive" else "b-strong") in page
    assert _rows(app, "reviewer_settings") == 0                                      # the language is only a cookie
    strings = importlib.import_module("eri.web.i18n").strings(lang)
    assert not [k for k, v in strings.items() if k.startswith(("guest", "sample", "practice")) and has_verdict_word(v)]


def test_sample_photo_names_are_fixed(app):
    c = _guest(app)
    for name in ("../archive/archive", "nope", ""):
        r = c.post("/app/check/sample", data={"csrf": _csrf(c), "sample": name}, follow_redirects=False)
        assert r.headers["location"] == "/app/check?e=err_no_file"
    r = c.post("/app/check/sample", data={"csrf": "wrong", "sample": "cropped"}, follow_redirects=False)
    assert r.headers["location"] == "/app/check?e=err_csrf"
    assert TestClient(app.app).get("/app/media/try/cropped").status_code == 404


def test_nobody_else_sees_a_guests_report_and_guests_see_no_one_elses(app):
    ada, obi, amina = _guest(app), _guest(app), _client(app, "key-a")
    hers, reviewers = _try(ada), _submit_photo(amina, scene(3))
    assert hers in ada.get("/app/reports").text and reviewers not in ada.get("/app/reports").text
    for c, rid in ((obi, hers), (amina, hers), (ada, reviewers)):
        assert rid not in c.get("/app/reports").text
        assert c.get(f"/app/reports/{rid}").status_code == 404
        assert c.get(f"/app/media/upload/{rid}").status_code == 403
    assert amina.get(f"/reports/{hers}", headers={"X-API-Key": "key-a"}).status_code == 404
    assert reviewers in _client(app, "key-b").get("/app/reports").text               # reviewers still share


@pytest.mark.parametrize("who", ["guest", "reviewer"])
def test_confirm_is_practice_on_the_sample_archive(app, who):
    c = _guest(app) if who == "guest" else _client(app, "key-a")
    rid, before = _try(c), len(app.archive)
    item = app._report_row(rid)[2]["candidates"][0]["item_id"]
    assert "practice on the sample archive" in c.get(f"/app/reports/{rid}").text
    page = c.post(f"/app/reports/{rid}/decide", data={"csrf": _csrf(c), "decision": "confirm", "item_id": item}).text
    assert "decided-confirmed" in page and "practice on the sample archive" in page
    assert len(Archive(app.archive.root)) == before and app.guests_on()
    assert [a[2] for a in _audit(app)] == ["confirm"]                                # no archive_add


# ---------- deletion ----------

def test_guest_data_is_deleted_after_24_hours_and_reviewers_is_kept(app):
    ada, amina = _guest(app), _client(app, "key-a")
    hers, kept = _try(ada), _submit_photo(amina, scene(3))
    ada.post("/app/check/text", data={"csrf": _csrf(ada), "text": "Voting moved to next week"})
    item = app._report_row(hers)[2]["candidates"][0]["item_id"]
    ada.post(f"/app/reports/{hers}/decide", data={"csrf": _csrf(ada), "decision": "confirm", "item_id": item})
    db = app.archive.root / "archive.db"
    assert retention.purge_guests(db, app.UPLOADS, 24, now=time.time() + 23 * 3600) == 0
    assert retention.purge_guests(db, app.UPLOADS, 24, now=time.time() + 25 * 3600) == 2
    assert _rows(app, "reports") == 1 and app._report_row(kept) and _rows(app, "audit_log") == 0
    assert [p.stem for p in app.UPLOADS.iterdir() if p.is_file()] == [kept]


def test_signing_out_deletes_a_guests_checks_at_once(app):
    ada, obi = _guest(app), _guest(app)
    _try(ada)
    other = _try(obi)
    ada.post("/app/logout", data={"csrf": _csrf(ada)})
    assert _rows(app, "reports") == 1 and [p.stem for p in app.UPLOADS.iterdir()] == [other]
    with pytest.raises(ValueError):
        retention.forget_guest("amina", app.archive.root / "archive.db", app.UPLOADS)


def test_the_app_cleans_up_by_itself(app, monkeypatch):
    started = threading.Event()
    monkeypatch.setattr(app.retention, "keep_clean", lambda *a: started.set())
    with TestClient(app.app):
        assert started.wait(5)
    ran, stop = [], threading.Event()
    stop.set()
    monkeypatch.undo()
    monkeypatch.setattr(retention, "purge", lambda *a: ran.append("uploads"))
    monkeypatch.setattr(retention, "purge_guests", lambda *a: ran.append("guests"))
    retention.keep_clean(app.archive.root / "archive.db", app.UPLOADS, stop)
    assert ran == ["uploads", "guests"]


def test_names():
    a, b = guests.new_name(), guests.new_name()
    assert a != b and guests.is_guest(a) and not guests.is_guest("amina") and not guests.is_guest(None)
    assert guests.can_see("amina", "bayo") and guests.can_see(a, a)
    assert not guests.can_see(a, b) and not guests.can_see("amina", a) and not guests.can_see(a, "amina")


def test_landing_page_offers_guest_access_only_when_it_is_on(app, monkeypatch):
    assert "Try it as a guest" in TestClient(app.app).get("/").text
    monkeypatch.delenv("ERI_GUESTS")
    page = TestClient(app.app).get("/").text
    assert "Try it as a guest" not in page and "Not direct users." in page


# ---------- many people at once ----------

def test_the_sample_lock_gives_the_same_answer_in_every_thread(app):
    with ThreadPoolExecutor(16) as pool:
        assert all(pool.map(lambda _: app.archive.is_sample, range(5000)))


def test_simultaneous_queries_never_mix_up_guests(app):
    names = [guests.new_name() for _ in range(16)]
    for n in names:
        app.db.execute("INSERT INTO reports VALUES (?,?,?,?)", (f"r-{n}", n, app._now(), json.dumps({"of": n})))
    app.db.commit()

    def own(i: int) -> bool:
        n = names[i % len(names)]
        return [(r[0], r[1], r[3]) for r in app._reports_for_web(n)] == [(f"r-{n}", n, {"of": n})]

    with ThreadPoolExecutor(16) as pool:
        assert all(pool.map(own, range(5000)))
