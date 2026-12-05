"""Telegram bot: offline. Telegram is faked with httpx.MockTransport; the Ẹ̀rí API is the real app
through FastAPI's TestClient on a synthetic archive."""
from __future__ import annotations

import importlib
import json
import logging

import cv2
import httpx
import pytest
from fastapi.testclient import TestClient

from eri.bot.bot import (
    FAILED,
    IMAGES_ONLY,
    NOTE,
    Config,
    EriAPI,
    Telegram,
    format_report,
    handle,
    parse_keys,
    parse_users,
    strings,
)
from eri.wording import has_verdict_word
from tests.synthetic import make_dataset, scene

TOKEN = "123456:SECRET-test-token"
FIC, OTHER = 1111, 2222


def _jpg(img) -> bytes:
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


class FakeTelegram:
    """Records sendMessage calls and serves one file for getFile/download."""

    def __init__(self, file_bytes: bytes = b"", fail_download: bool = False):
        self.sent: list[dict] = []
        self.edits: list[dict] = []          # editMessageText
        self.answers: list[dict] = []        # answerCallbackQuery
        self.file_bytes, self.fail_download = file_bytes, fail_download

    def __call__(self, req: httpx.Request) -> httpx.Response:
        assert req.url.host == "api.telegram.org"
        path = req.url.path
        if path.startswith("/file/"):
            if self.fail_download:
                return httpx.Response(500)
            return httpx.Response(200, content=self.file_bytes)
        method = path.rsplit("/", 1)[-1]
        body = json.loads(req.content or b"{}")
        if method == "sendMessage":
            self.sent.append(body)
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 99}})
        if method == "editMessageText":
            self.edits.append(body)
            return httpx.Response(200, json={"ok": True, "result": True})
        if method == "answerCallbackQuery":
            self.answers.append(body)
            return httpx.Response(200, json={"ok": True, "result": True})
        if method == "getFile":
            return httpx.Response(200, json={"ok": True, "result": {"file_path": "photos/x.jpg",
                                                                   "file_size": len(self.file_bytes)}})
        return httpx.Response(200, json={"ok": True, "result": []})


@pytest.fixture
def api(tmp_path, monkeypatch):
    """The real API on a 3-item synthetic archive."""
    from eri.matcher.archive import Archive
    manifest, images, _ = make_dataset(tmp_path / "ds", n_archive=3, n_neg=0)
    Archive(tmp_path / "archive").build_from_manifest(manifest, images, verbose=False)
    monkeypatch.setenv("ERI_ARCHIVE", str(tmp_path / "archive"))
    monkeypatch.setenv("ERI_UPLOADS", str(tmp_path / "uploads"))
    monkeypatch.setenv("ERI_REVIEWER_KEYS", "mustapha:key-m")
    import eri.api.main as main
    main = importlib.reload(main)
    return main


def _setup(api, fake: FakeTelegram):
    cfg = Config(token=TOKEN, api_url="http://testserver", users={FIC: "mustapha"}, keys={"mustapha": "key-m"})
    tg = Telegram(httpx.Client(transport=httpx.MockTransport(fake)), TOKEN)
    return cfg, tg, EriAPI(TestClient(api.app), "http://testserver")


def _msg(uid=FIC, chat_type="private", **extra):
    return {"update_id": 1, "message": {"message_id": 7, "from": {"id": uid, "first_name": "Ada"},
                                        "chat": {"id": uid, "type": chat_type}, **extra}}


PHOTO = {"photo": [{"file_id": "small", "width": 90}, {"file_id": "big", "width": 800}]}


def test_photo_gets_a_report_attributed_to_the_reviewer(api):
    fake = FakeTelegram(_jpg(scene(1)))
    cfg, tg, eri = _setup(api, fake)
    assert handle(_msg(**PHOTO), cfg, tg, eri) == "report strong"
    reply = fake.sent[-1]["text"]
    assert reply.startswith("Seen before: Synthetic Outlet")
    assert "Archive searched: 3 items, last updated" in reply and reply.rstrip().endswith(NOTE)
    assert "matching points" in reply and "spread" in reply and "hash distance" in reply
    assert not has_verdict_word(reply)
    rows = api.db.execute("SELECT reviewer FROM reports").fetchall()
    assert [r[0] for r in rows] == ["mustapha"]
    assert not api.db.execute("SELECT * FROM audit_log").fetchall()    # the bot never decides


def test_unseen_image_says_not_found_in_archive_of_n(api):
    fake = FakeTelegram(_jpg(scene(4321)))
    cfg, tg, eri = _setup(api, fake)
    handle(_msg(document={"file_id": "d", "mime_type": "image/jpeg", "file_name": "x.jpg"}), cfg, tg, eri)
    reply = fake.sent[-1]["text"]
    assert reply.startswith("Not found in archive of 3 items. This does not mean the item is new or authentic.")
    assert "Top 3 candidates" in reply and reply.count("not_found:") == 3


def test_unregistered_user_is_refused_and_nothing_is_submitted(api):
    fake = FakeTelegram(_jpg(scene(1)))
    cfg, tg, eri = _setup(api, fake)
    assert handle(_msg(uid=OTHER, **PHOTO), cfg, tg, eri) == "refused: not registered"
    assert str(OTHER) in fake.sent[-1]["text"]
    assert not api.db.execute("SELECT * FROM reports").fetchall()


@pytest.mark.parametrize("chat_type", ["group", "supergroup", "channel"])
def test_group_messages_are_ignored(api, chat_type):
    fake = FakeTelegram(_jpg(scene(1)))
    cfg, tg, eri = _setup(api, fake)
    assert handle(_msg(chat_type=chat_type, **PHOTO), cfg, tg, eri) == "ignored: not a private chat"
    assert fake.sent == []


def test_video_and_text(api):
    fake = FakeTelegram()
    cfg, tg, eri = _setup(api, fake)
    handle(_msg(video={"file_id": "v"}), cfg, tg, eri)
    assert fake.sent[-1]["text"] == IMAGES_ONLY
    handle(_msg(text="/start"), cfg, tg, eri)
    assert NOTE in fake.sent[-1]["text"]


def test_failure_reply_and_log_never_contain_the_token(api, caplog):
    fake = FakeTelegram(fail_download=True)
    cfg, tg, eri = _setup(api, fake)
    with caplog.at_level(logging.DEBUG):
        assert handle(_msg(**PHOTO), cfg, tg, eri) == "failed"
    assert fake.sent[-1]["text"] == FAILED
    assert "SECRET" not in caplog.text


def test_format_report_always_lists_the_top_five():
    cand = {"label": "possible", "inliers": 14, "spread": 0.12, "hash_distance": 20, "mirrored": True,
            "meta": {"outlet": "O", "published": "2024-01-02", "title": "T", "source_url": "https://x"}}
    miss = {**cand, "label": "not_found", "inliers": 3, "spread": 0.0, "mirrored": False}
    rep = {"summary": "Possibly seen before: O, 2024-01-02.", "archive_size": 9,
           "archive_updated_at": "2026-11-27T10:00:00+00:00", "note": NOTE,
           "candidates": [cand, cand] + [miss] * 4}
    text = format_report(rep)
    assert "Top 5 candidates" in text and text.count("possible: O") == 2
    assert text.count("not_found: O, 2024-01-02 (matching points 3, spread 0%") == 3
    assert "matching points 14, spread 12%, hash distance 20, mirrored" in text
    assert "last updated 2026-11-27." in text


def test_parse_config():
    assert parse_users("111:mustapha, 222:hammed,bad,:x") == {111: "mustapha", 222: "hammed"}
    assert parse_keys("mustapha:k1,hammed:k:2") == {"mustapha": "k1", "hammed": "k:2"}


def test_main_refuses_to_start_without_config(monkeypatch, capsys):
    from eri.bot import __main__ as m
    monkeypatch.setattr(m, "load_env", lambda: False)
    for var in ("TELEGRAM_BOT_TOKEN", "ERI_BOT_USERS"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("ERI_REVIEWER_KEYS", "")
    assert m.main() == 2
    err = capsys.readouterr().err
    assert "TELEGRAM_BOT_TOKEN" in err and "ERI_BOT_USERS" in err


@pytest.mark.parametrize("status, hint", [(401, "token is wrong"), (409, "another copy")])
def test_refused_polling_is_explained_without_the_token(status, hint, caplog):
    from eri.bot.bot import run

    def refuse(req):
        return httpx.Response(status, json={"ok": False, "description": "Unauthorized" if status == 401
                                            else "Conflict: terminated by other getUpdates request"})
    cfg = Config(token=TOKEN, api_url="http://testserver", users={FIC: "mustapha"}, keys={"mustapha": "k"})
    import eri.bot.bot as b
    sleep, b.time.sleep = b.time.sleep, lambda s: None
    try:
        with caplog.at_level(logging.INFO):
            run(cfg, httpx.Client(transport=httpx.MockTransport(refuse)), max_loops=1)
    finally:
        b.time.sleep = sleep
    assert f"HTTP {status}" in caplog.text and hint in caplog.text and "SECRET" not in caplog.text


# ---------- text and captions: claim matching (build plan B1) ----------
def test_text_message_runs_claim_matching(api):
    fake = FakeTelegram()
    cfg, tg, eri = _setup(api, fake)
    text = "Voting has been moved to next week in Kano LGA-3, share to warn others."
    assert handle(_msg(text=text), cfg, tg, eri) == "claim report strong"
    reply = fake.sent[-1]["text"]
    assert reply.startswith("Closely resembles a known claim (F06)")
    assert "Top 5 known claims (best first):" in reply and "wording similarity" in reply
    assert "Known claims searched: 207" in reply and reply.rstrip().endswith(NOTE)
    assert not has_verdict_word(reply)
    rows = api.db.execute("SELECT reviewer, report FROM reports").fetchall()
    assert [r[0] for r in rows] == ["mustapha"] and json.loads(rows[0][1])["kind"] == "claim"
    assert not api.db.execute("SELECT * FROM audit_log").fetchall()       # the bot never decides


def test_unrelated_text_says_no_close_match(api):
    fake = FakeTelegram()
    cfg, tg, eri = _setup(api, fake)
    assert handle(_msg(text="The weather in Ibadan is sunny today."), cfg, tg, eri) == "claim report not_found"
    assert fake.sent[-1]["text"].startswith("No close match among 207 known claims.")


def test_unknown_command_gets_help_not_a_search(api):
    fake = FakeTelegram()
    cfg, tg, eri = _setup(api, fake)
    assert handle(_msg(text="/whatever"), cfg, tg, eri) == "help"
    assert not api.db.execute("SELECT * FROM reports").fetchall()


def test_unregistered_user_text_is_not_searched(api):
    fake = FakeTelegram()
    cfg, tg, eri = _setup(api, fake)
    assert handle(_msg(uid=OTHER, text="Voting has been moved"), cfg, tg, eri) == "refused: not registered"
    assert not api.db.execute("SELECT * FROM reports").fetchall()
def test_photo_with_caption_gets_two_replies_each_with_note_and_buttons(api):
    fake = FakeTelegram(_jpg(scene(1)))
    cfg, tg, eri = _setup(api, fake)
    caption = "Anyone who posts a photo of their ballot gets a cash reward."
    assert handle(_msg(caption=caption, **PHOTO), cfg, tg, eri) == "report strong + caption strong"
    image, claim = fake.sent[-2], fake.sent[-1]
    assert image["text"].startswith("IMAGE\nSeen before: Synthetic Outlet")
    assert claim["text"].startswith("CAPTION\nClosely resembles a known claim (F01)")
    for m in (image, claim):
        assert m["text"].rstrip().endswith(NOTE) and m["text"].count(NOTE) == 1
        assert not has_verdict_word(m["text"])
        assert m["reply_markup"]["inline_keyboard"]
    assert len(api.db.execute("SELECT * FROM reports").fetchall()) == 2


def test_caption_failure_still_sends_the_image_report(api, monkeypatch):
    fake = FakeTelegram(_jpg(scene(1)))
    cfg, tg, eri = _setup(api, fake)

    def boom(*a, **k):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(eri, "match_claim", boom)
    handle(_msg(caption="some caption", **PHOTO), cfg, tg, eri)
    image, failed = fake.sent[-2]["text"], fake.sent[-1]["text"]
    assert image.startswith("IMAGE\nSeen before") and image.rstrip().endswith(NOTE)
    assert "caption search failed" in failed and failed.rstrip().endswith(NOTE)


# ---------- B2: decision buttons ----------
BOB = 3333


def _two_reviewers(api, fake: FakeTelegram):
    """mustapha (FIC) and bob (BOB), each with their own key, against the same API."""
    api._KEYS["key-b"] = "bob"
    cfg = Config(token=TOKEN, api_url="http://testserver", users={FIC: "mustapha", BOB: "bob"},
                 keys={"mustapha": "key-m", "bob": "key-b"})
    tg = Telegram(httpx.Client(transport=httpx.MockTransport(fake)), TOKEN)
    return cfg, tg, EriAPI(TestClient(api.app), "http://testserver")


def _tap(data: str, uid: int = FIC, text: str = "the report text", cid: str = "cb1") -> dict:
    return {"update_id": 2, "callback_query": {
        "id": cid, "from": {"id": uid}, "data": data,
        "message": {"message_id": 99, "chat": {"id": uid, "type": "private"}, "text": text}}}


def _buttons(msg: dict) -> list[dict]:
    return [b for row in msg["reply_markup"]["inline_keyboard"] for b in row]


def _audit(api) -> list[tuple]:
    return api.db.execute("SELECT reviewer, item_id, family_id, decision, note FROM audit_log ORDER BY id").fetchall()


def test_image_report_has_confirm_buttons_and_one_reject(api):
    fake = FakeTelegram(_jpg(scene(1)))
    cfg, tg, eri = _setup(api, fake)
    handle(_msg(**PHOTO), cfg, tg, eri)
    rep = api.db.execute("SELECT id FROM reports").fetchone()[0]
    buttons = _buttons(fake.sent[-1])
    assert [b["text"] for b in buttons] == ["Confirm 1", "Reject: none match"]   # only candidate 1 is strong
    assert [b["callback_data"] for b in buttons] == [f"d:{rep}:c:1", f"d:{rep}:r"]
    assert all(len(b["callback_data"].encode()) <= 64 for b in buttons)


def test_not_found_reports_get_no_buttons(api):
    fake = FakeTelegram(_jpg(scene(4321)))
    cfg, tg, eri = _setup(api, fake)
    handle(_msg(**PHOTO), cfg, tg, eri)
    assert "reply_markup" not in fake.sent[-1]
    handle(_msg(text="The weather in Ibadan is sunny today."), cfg, tg, eri)
    assert "reply_markup" not in fake.sent[-1]


def test_confirm_by_the_submitter_records_learns_and_edits_the_message(api):
    fake = FakeTelegram(_jpg(scene(1)))
    cfg, tg, eri = _setup(api, fake)
    handle(_msg(**PHOTO), cfg, tg, eri)
    rid = api.db.execute("SELECT id FROM reports").fetchone()[0]
    size = len(api.archive)
    assert handle(_tap(f"d:{rid}:c:1"), cfg, tg, eri) == "decision confirm"
    assert len(api.archive) == size + 1                           # the learn step ran, under the reviewer
    assert [r[0] for r in _audit(api)] == ["mustapha", "mustapha"]
    assert [r[3] for r in _audit(api)] == ["confirm", "archive_add"]
    edit = fake.edits[-1]
    assert edit["text"].endswith("Confirmed by mustapha (candidate 1).") and "reply_markup" not in edit
    assert fake.answers[-1]["show_alert"] is False


def test_reject_none_match_records_against_the_top_candidate_and_adds_nothing(api):
    fake = FakeTelegram(_jpg(scene(1)))
    cfg, tg, eri = _setup(api, fake)
    handle(_msg(**PHOTO), cfg, tg, eri)
    rid = api.db.execute("SELECT id FROM reports").fetchone()[0]
    size = len(api.archive)
    assert handle(_tap(f"d:{rid}:r"), cfg, tg, eri) == "decision reject"
    assert len(api.archive) == size
    (who, _item, fam, decision, note), = _audit(api)
    assert (who, decision, fam) == ("mustapha", "reject", None) and "none of the candidates match" in note
    assert fake.edits[-1]["text"].endswith("Rejected by mustapha: none of the candidates match.")


def test_another_reviewer_is_refused_and_nothing_is_recorded(api):
    fake = FakeTelegram(_jpg(scene(1)))
    cfg, tg, eri = _two_reviewers(api, fake)
    handle(_msg(**PHOTO), cfg, tg, eri)
    rid = api.db.execute("SELECT id FROM reports").fetchone()[0]
    assert handle(_tap(f"d:{rid}:c:1", uid=BOB), cfg, tg, eri) == "refused: not the submitter"
    assert fake.answers[-1]["show_alert"] is True and "Only the reviewer who sent" in fake.answers[-1]["text"]
    assert not _audit(api) and not fake.edits


def test_double_tap_records_one_decision(api):
    fake = FakeTelegram(_jpg(scene(1)))
    cfg, tg, eri = _setup(api, fake)
    handle(_msg(**PHOTO), cfg, tg, eri)
    rid = api.db.execute("SELECT id FROM reports").fetchone()[0]
    assert handle(_tap(f"d:{rid}:r"), cfg, tg, eri) == "decision reject"
    assert handle(_tap(f"d:{rid}:r", cid="cb2"), cfg, tg, eri) == "refused: already decided"
    assert handle(_tap(f"d:{rid}:c:1", cid="cb3"), cfg, tg, eri) == "refused: already decided"
    assert len(_audit(api)) == 1 and len(fake.edits) == 1


def test_claim_report_confirm_is_logged_and_known_claims_are_untouched(api):
    from eri.claims.known import KNOWN_CSV
    before = KNOWN_CSV.read_bytes()
    fake = FakeTelegram()
    cfg, tg, eri = _setup(api, fake)
    handle(_msg(text="Voting has been moved to next week in Kano LGA-3, share to warn others."), cfg, tg, eri)
    rid = api.db.execute("SELECT id FROM reports").fetchone()[0]
    assert next(b["text"] for b in _buttons(fake.sent[-1])) == "Confirm 1"
    assert handle(_tap(f"d:{rid}:c:1"), cfg, tg, eri) == "decision confirm"
    assert _audit(api) == [("mustapha", None, "F06", "confirm", "confirmed from Telegram")]
    stored = json.loads(api.db.execute("SELECT report FROM reports").fetchone()[0])
    assert stored["status"] == "confirmed" and stored["decided_family_id"] == "F06"
    assert KNOWN_CSV.read_bytes() == before


def test_unregistered_tap_and_group_tap_are_refused(api):
    fake = FakeTelegram(_jpg(scene(1)))
    cfg, tg, eri = _setup(api, fake)
    handle(_msg(**PHOTO), cfg, tg, eri)
    rid = api.db.execute("SELECT id FROM reports").fetchone()[0]
    assert handle(_tap(f"d:{rid}:c:1", uid=OTHER), cfg, tg, eri) == "refused: not registered"
    group = _tap(f"d:{rid}:c:1")
    group["callback_query"]["message"]["chat"]["type"] = "group"
    assert handle(group, cfg, tg, eri) == "ignored: not a private chat"
    assert not _audit(api)


@pytest.mark.parametrize("data", ["junk", "d:x", "d:nope:c:1", "d:{rid}:c:9", "d:{rid}:c:2", "lang:fr"])
def test_bad_or_stale_buttons_record_nothing(api, data):
    fake = FakeTelegram(_jpg(scene(1)))
    cfg, tg, eri = _setup(api, fake)
    handle(_msg(**PHOTO), cfg, tg, eri)
    rid = api.db.execute("SELECT id FROM reports").fetchone()[0]
    out = handle(_tap(data.format(rid=rid)), cfg, tg, eri)
    assert out.startswith(("ignored", "failed")) and not _audit(api)
    assert fake.answers           # every tap is acknowledged, so Telegram stops its spinner


def test_updates_ask_telegram_for_button_taps():
    seen = {}

    def tg_api(req):
        seen.update(json.loads(req.content))
        return httpx.Response(200, json={"ok": True, "result": []})
    Telegram(httpx.Client(transport=httpx.MockTransport(tg_api)), TOKEN).updates(None)
    assert seen["allowed_updates"] == ["message", "callback_query"]


# ---------- B2: API rules behind the buttons ----------
def test_api_refuses_a_decision_from_another_reviewer(api):
    api._KEYS["key-b"] = "bob"
    c = TestClient(api.app)
    rep = c.post("/submit", files={"file": ("x.jpg", _jpg(scene(1)))}, headers={"X-API-Key": "key-m"}).json()
    body = {"item_id": rep["candidates"][0]["item_id"], "decision": "confirm"}
    r = c.post(f"/reports/{rep['id']}/decision", json=body, headers={"X-API-Key": "key-b"})
    assert r.status_code == 403 and not _audit(api)


def test_api_claim_decision_needs_a_candidate_family(api):
    c = TestClient(api.app)
    key = {"X-API-Key": "key-m"}
    rid = c.post("/claims/match", json={"text": "Voting has been moved to next week."}, headers=key).json()["id"]
    assert c.post(f"/reports/{rid}/decision", json={"decision": "confirm"}, headers=key).status_code == 400
    assert c.post(f"/reports/{rid}/decision", json={"family_id": "F99", "decision": "confirm"},
                  headers=key).status_code == 400
    assert not _audit(api)


def test_old_audit_log_gets_the_family_column(tmp_path, monkeypatch):
    import sqlite3
    arch = tmp_path / "archive"
    arch.mkdir()
    old = sqlite3.connect(arch / "archive.db")
    old.execute("CREATE TABLE audit_log (id INTEGER PRIMARY KEY, at TEXT, reviewer TEXT, report_id TEXT, "
                "item_id INTEGER, decision TEXT, note TEXT)")
    old.execute("INSERT INTO audit_log (at, reviewer, report_id, item_id, decision, note) "
                "VALUES ('t', 'amina', 'r1', 3, 'confirm', '')")
    old.commit()
    old.close()
    monkeypatch.setenv("ERI_ARCHIVE", str(arch))
    monkeypatch.setenv("ERI_UPLOADS", str(tmp_path / "uploads"))
    import eri.api.main as main
    main = importlib.reload(main)
    cols = {r[1] for r in main.db.execute("PRAGMA table_info(audit_log)")}
    assert "family_id" in cols
    assert main.db.execute("SELECT reviewer, item_id, family_id FROM audit_log").fetchall() == [("amina", 3, None)]


# ---------- B2: language ----------
def test_language_setting_round_trip_changes_replies(api):
    fake = FakeTelegram()
    cfg, tg, eri = _setup(api, fake)
    assert handle(_msg(text="/language"), cfg, tg, eri) == "language prompt"
    assert [b["callback_data"] for b in _buttons(fake.sent[-1])] == ["lang:en", "lang:pcm"]
    assert handle(_tap("lang:pcm"), cfg, tg, eri) == "language pcm"
    assert fake.edits[-1]["text"] == strings("pcm")["language_set"]
    # stored against the reviewer name in the API database, nothing about the Telegram user
    assert api.db.execute("SELECT reviewer, language FROM reviewer_settings").fetchall() == [("mustapha", "pcm")]
    handle(_msg(text="The weather in Ibadan is sunny today."), cfg, tg, eri)
    reply = fake.sent[-1]["text"]
    assert reply.startswith(strings("pcm")["summary_not_found_claim"].format(n=207))
    assert reply.rstrip().endswith(NOTE)
    assert handle(_tap("lang:en", cid="cb2"), cfg, tg, eri) == "language en"
    handle(_msg(text="The weather in Ibadan is sunny today."), cfg, tg, eri)
    assert fake.sent[-1]["text"].startswith("No close match among 207 known claims.")


def test_settings_api_needs_a_key_and_a_known_language(api):
    c = TestClient(api.app)
    assert c.get("/me/settings").status_code == 401
    key = {"X-API-Key": "key-m"}
    assert c.get("/me/settings", headers=key).json() == {"reviewer": "mustapha", "language": "en"}
    assert c.put("/me/settings", json={"language": "fr"}, headers=key).status_code == 422
    assert c.put("/me/settings", json={"language": "pcm"}, headers=key).json()["language"] == "pcm"


def test_pidgin_report_keeps_labels_signals_and_note(api):
    fake = FakeTelegram(_jpg(scene(1)))
    cfg, tg, eri = _setup(api, fake)
    TestClient(api.app).put("/me/settings", json={"language": "pcm"}, headers={"X-API-Key": "key-m"})
    handle(_msg(caption="Anyone who posts a photo of their ballot gets a cash reward.", **PHOTO), cfg, tg, eri)
    image, claim = fake.sent[-2]["text"], fake.sent[-1]["text"]
    assert image.startswith("IMAGE\n" + strings("pcm")["summary_strong_image"].split("{")[0])
    assert "1. strong:" in image and "matching points" in image and "hash distance" in image
    assert "1. strong: F01" in claim and "meaning similarity" in claim and "wording similarity" in claim
    assert image.rstrip().endswith(NOTE) and claim.rstrip().endswith(NOTE)
    assert [b["text"] for b in _buttons(fake.sent[-1])][-1] == strings("pcm")["btn_reject"]


def test_view_in_browser_link_only_when_public_url_is_set(api):
    fake = FakeTelegram()
    cfg, tg, eri = _setup(api, fake)
    handle(_msg(text="Voting has been moved to next week in Kano LGA-3."), cfg, tg, eri)
    assert "View in browser" not in fake.sent[-1]["text"]
    cfg = Config(**{**cfg.__dict__, "public_url": "https://eri.example.org/"})
    handle(_msg(text="Voting has been moved to next week in Kano LGA-3."), cfg, tg, eri)
    rid = api.db.execute("SELECT id FROM reports ORDER BY created_at DESC, rowid DESC").fetchone()[0]
    assert f"View in browser: https://eri.example.org/app/reports/{rid}" in fake.sent[-1]["text"]


# ---------- B2: the two language files ----------
def _string_files() -> dict[str, dict]:
    return {lang: strings(lang) for lang in ("en", "pcm")}


def test_language_files_have_the_same_keys_and_placeholders():
    import string
    en, pcm = _string_files().values()
    assert en.keys() == pcm.keys()

    def fields(t):
        return sorted(f for _, f, _, _ in string.Formatter().parse(t) if f)
    for k in en:
        assert fields(en[k]) == fields(pcm[k]), k


def test_pidgin_strings_are_marked_for_review():
    assert strings("pcm")["_review"] in {"draft, needs native-speaker review", "reviewed"}


# The only strings allowed to name a verdict word are the ones that say the tool never gives one.
NEGATED = {"help", "summary_not_found_image"}


@pytest.mark.parametrize("lang", ["en", "pcm"])
def test_no_verdict_words_and_no_labels_or_note_translated(lang):
    s = strings(lang)
    for k, v in s.items():
        if k not in NEGATED:
            assert not has_verdict_word(v), (lang, k, v)
        assert NOTE not in v, (lang, k)            # the note is added by code, identical everywhere
        for label in ("strong", "possible", "not_found"):
            assert label not in v, (lang, k)       # labels come from the report, never translated
    assert "true or false" in s["help"]           # "I never say whether an item is true or false"


def test_signal_names_are_identical_in_both_languages():
    rep = {"id": "r1", "label": "possible", "archive_size": 3, "archive_updated_at": "2026-12-01",
           "candidates": [{"label": "possible", "inliers": 14, "spread": 0.12, "hash_distance": 9,
                           "meta": {"outlet": "O", "published": "2026-01-01"}}]}
    en, pcm = (format_report(rep, strings(lang)) for lang in ("en", "pcm"))
    sig = "matching points 14, spread 12%, hash distance 9"
    assert sig in en and sig in pcm
    assert en.rstrip().endswith(NOTE) and pcm.rstrip().endswith(NOTE)


# ---------- plain control words get a hint, not a claim search ----------
@pytest.mark.parametrize("word", ["Confirm", "reject", "CONFIRM!", " accept. ", "confam"])
def test_decision_words_get_a_hint_and_no_search(api, word):
    fake = FakeTelegram()
    cfg, tg, eri = _setup(api, fake)
    assert handle(_msg(text=word), cfg, tg, eri) == "hint: decide"
    assert fake.sent[-1]["text"] == strings("en")["hint_decide"]
    assert "reply_markup" not in fake.sent[-1]
    assert api.db.execute("SELECT COUNT(*) FROM reports").fetchone()[0] == 0


@pytest.mark.parametrize("word", ["Pidgin", "english", "Language?", "pcm"])
def test_language_words_show_the_language_buttons(api, word):
    fake = FakeTelegram()
    cfg, tg, eri = _setup(api, fake)
    assert handle(_msg(text=word), cfg, tg, eri) == "hint: language"
    assert fake.sent[-1]["text"] == strings("en")["hint_language"]
    assert [b["callback_data"] for b in _buttons(fake.sent[-1])] == ["lang:en", "lang:pcm"]
    assert api.db.execute("SELECT COUNT(*) FROM reports").fetchone()[0] == 0


def test_a_sentence_with_a_control_word_is_still_searched(api):
    fake = FakeTelegram()
    cfg, tg, eri = _setup(api, fake)
    out = handle(_msg(text="Confirm that voting in Kano LGA-3 moved to next week"), cfg, tg, eri)
    assert out.startswith("claim report")
    assert api.db.execute("SELECT COUNT(*) FROM reports").fetchone()[0] == 1


def test_hints_follow_the_reviewer_language(api):
    fake = FakeTelegram()
    cfg, tg, eri = _setup(api, fake)
    handle(_tap("lang:pcm"), cfg, tg, eri)
    handle(_msg(text="confirm"), cfg, tg, eri)
    assert fake.sent[-1]["text"] == strings("pcm")["hint_decide"]
