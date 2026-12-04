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


def test_photo_with_caption_runs_both_searches(api):
    fake = FakeTelegram(_jpg(scene(1)))
    cfg, tg, eri = _setup(api, fake)
    caption = "Anyone who posts a photo of their ballot gets a cash reward."
    assert handle(_msg(caption=caption, **PHOTO), cfg, tg, eri) == "report strong + caption"
    reply = fake.sent[-1]["text"]
    assert reply.startswith("IMAGE\nSeen before: Synthetic Outlet")
    assert "\n\nCAPTION\nClosely resembles a known claim (F01)" in reply
    assert reply.count(NOTE) == 1 and reply.rstrip().endswith(NOTE)
    assert not has_verdict_word(reply)
    assert len(api.db.execute("SELECT * FROM reports").fetchall()) == 2


def test_caption_failure_still_sends_the_image_report(api, monkeypatch):
    fake = FakeTelegram(_jpg(scene(1)))
    cfg, tg, eri = _setup(api, fake)

    def boom(*a, **k):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(eri, "match_claim", boom)
    handle(_msg(caption="some caption", **PHOTO), cfg, tg, eri)
    reply = fake.sent[-1]["text"]
    assert reply.startswith("IMAGE\nSeen before") and "caption search failed" in reply
    assert reply.rstrip().endswith(NOTE)


def test_long_combined_reply_is_split_and_keeps_the_note(api, monkeypatch):
    import eri.bot.bot as b
    fake = FakeTelegram(_jpg(scene(1)))
    cfg, tg, eri = _setup(api, fake)
    msg = _msg(caption="Anyone who posts a photo of their ballot gets a cash reward.", **PHOTO)
    handle(msg, cfg, tg, eri)
    combined = fake.sent[-1]["text"]
    monkeypatch.setattr(b, "TG_MAX_CHARS", len(combined) - 1)      # one character too long for one message
    handle(msg, cfg, tg, eri)
    image, caption = fake.sent[-2]["text"], fake.sent[-1]["text"]
    assert image.startswith("IMAGE") and caption.startswith("CAPTION")
    assert image.rstrip().endswith(NOTE) and caption.rstrip().endswith(NOTE)
