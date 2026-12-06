"""Web review screen: sessions, strings and report views. No FastAPI needed; synthetic data only."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from jinja2 import Environment, FileSystemLoader, select_autoescape

from eri.web import views
from eri.web.i18n import LANGS, strings, translator
from eri.web.session import Signer, csrf_ok
from eri.wording import has_verdict_word

NOTE = "This tool reports evidence. A person decides."
WEB = Path(__file__).resolve().parents[1] / "eri" / "web"


# ---------- sessions ----------

def test_session_round_trip_and_tamper():
    s = Signer("secret")
    cookie, sess = s.issue("amina", now=1000)
    assert s.read(cookie, now=1001) == sess
    body, sig = cookie.split(".")
    assert s.read(body + "x." + sig, now=1001) is None            # changed body
    assert s.read(cookie[:-2] + "AA", now=1001) is None           # changed signature
    assert Signer("other").read(cookie, now=1001) is None         # other secret
    assert s.read(cookie, now=1000 + 13 * 3600) is None           # expired after 12 h


def test_cookie_never_holds_the_key():
    cookie, _ = Signer("secret").issue("amina")
    assert "key" not in cookie.lower()


def test_csrf():
    _, sess = Signer("secret").issue("amina")
    assert csrf_ok(sess, sess.csrf)
    assert not csrf_ok(sess, "nope")
    assert not csrf_ok(sess, "")
    assert not csrf_ok(None, sess.csrf)


# ---------- strings ----------

def test_both_languages_have_the_same_keys():
    en = json.loads((WEB / "i18n" / "en.json").read_text(encoding="utf-8"))
    pcm = json.loads((WEB / "i18n" / "pcm.json").read_text(encoding="utf-8"))
    assert en.keys() == pcm.keys()


@pytest.mark.parametrize("lang", LANGS)
def test_no_verdict_words_in_web_strings(lang):
    """The screen's own strings. Report sentences come from the bot's files and are tested there."""
    web = json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
    for key, text in web.items():
        assert not has_verdict_word(text), (lang, key, text)
    assert strings(lang)["summary_not_found_image"]            # bot sentences are merged in


@pytest.mark.parametrize("lang", LANGS)
def test_labels_are_the_same_words_in_both_languages(lang):
    t = translator(lang)
    assert [t("label_strong"), t("label_possible"), t("label_not_found")] == \
        ["Strong match", "Possible match", "Not found"]


# ---------- views ----------

def _image_report(label="strong", status="unconfirmed", **extra):
    cand = {"item_id": 7, "label": label, "inliers": 71, "spread": 0.26, "hash_distance": 24, "mirrored": False,
            "meta": {"outlet": "Sample Desk", "published": "2022-07-17", "title": "FALSE: Video of a rally",
                     "source_url": "https://example.org/fc/1"},
            "points": [[0.1 * i, 0.05 * i, 0.1 * i, 0.06 * i] for i in range(1, 10)]}
    other = {**cand, "item_id": 8, "label": "not_found", "inliers": 0, "spread": 0.0, "points": [],
             "meta": {**cand["meta"], "source_url": "javascript:alert(1)"}}
    rep = {"label": label, "archive_size": 736, "archive_updated_at": "2026-11-27T10:00:00+00:00",
           "candidates": [cand, other, other, other, other, other], "note": NOTE, "status": status}
    rep.update(extra)
    return rep


def test_image_view_has_every_required_part():
    v = views.report_view("r1", _image_report(), "amina", "amina", translator("en"))
    assert v["summary"] == "Seen before: Sample Desk, 17 Jul 2022."
    assert "736 items" in v["size_line"] and "27 Nov 2026" in v["size_line"]
    assert v["note"] == NOTE
    assert len(v["candidates"]) == 5                         # top 5 only
    assert v["best"]["title"] == "Video of a rally"          # outlet verdict stripped again
    assert v["candidates"][1]["source_url"] == ""            # javascript: links never reach a page
    assert v["is_owner"]


def test_not_found_wording_is_exact():
    v = views.report_view("r1", _image_report(label="not_found"), "amina", "amina", translator("en"))
    assert v["summary"].startswith("Not found in archive of 736 items.")
    assert v["best"] is None


def test_confirmed_report_names_the_candidate():
    rep = _image_report(status="confirmed", decided_by="amina", confirmed_item_id=7, added_item_id=99)
    v = views.report_view("r1", rep, "amina", "bayo", translator("en"))
    assert v["decision"]["text"] == "Confirmed by amina: candidate 1."
    assert v["decision"]["added_item_id"] == 99
    assert not v["is_owner"]


def test_claim_view_never_shows_organiser_labels():
    rep = {"kind": "claim", "label": "possible", "known_claims": 207, "known_claims_source": "Synthetic",
           "known_claims_updated_at": "2026-09-29", "method": "meaning and wording similarity", "note": NOTE,
           "candidates": [{"family_id": "F06", "label": "possible", "text": "Voting moved", "label_true": "false",
                           "meaning_similarity": 0.8, "wording_similarity": 0.5}]}
    v = views.report_view("r2", rep, "amina", "amina", translator("en"))
    assert v["summary"] == "Possibly resembles known claim F06."
    assert set(v["best"]) == {"n", "family_id", "label", "text", "meaning", "wording", "fact_check_url"}


def test_spread_points_are_few_numbered_and_in_range():
    pts = [[i / 100, i / 100, i / 100, (100 - i) / 100] for i in range(100)]
    out = views.spread_points(pts)
    assert len(out) == views.MAX_POINTS
    assert [p["n"] for p in out] == list(range(1, views.MAX_POINTS + 1))
    assert all(0 <= p[k] <= 100 for p in out for k in ("qx", "qy", "ax", "ay"))
    assert views.spread_points([]) == []
    assert views.spread_points([[2, -1, "x", 0]]) == []


def test_list_rows_and_filters():
    t = translator("en")
    row = views.list_row("r1", "amina", "2026-12-06T20:45:10+00:00", _image_report(), t)
    assert row["status"] == "unconfirmed" and row["when"] == "6 Dec 2026, 20:45"
    assert views.keep(row, "open") and not views.keep(row, "confirmed") and views.keep(row, "all")


# ---------- templates ----------

def _render(name, **ctx):
    env = Environment(loader=FileSystemLoader(WEB / "templates"), autoescape=select_autoescape(["html"]),
                      trim_blocks=True, lstrip_blocks=True)
    base = {"t": translator("en"), "lang": "en", "me": "amina", "csrf": "tok", "fonts": False, "path": "/app/x"}
    return env.get_template(name).render(**{**base, **ctx})


def test_report_page_renders_required_parts_without_inline_script_or_style():
    v = views.report_view("r1", _image_report(), "amina", "amina", translator("en"))
    html = _render("report.html", r=v, created="6 Dec 2026, 20:45", upload_ok=True, error="", message="")
    assert html.count(NOTE) == 2
    assert "Archive searched: 736 items" in html and "Confirm candidate 1" in html
    assert 'name="csrf" value="tok"' in html
    assert not re.search(r"<script(?![^>]*\bsrc=)", html)          # no inline scripts (CSP)
    assert " style=" not in html                                    # no inline styles (CSP)


def test_other_reviewer_sees_no_decision_buttons():
    v = views.report_view("r1", _image_report(), "amina", "bayo", translator("en"))
    html = _render("report.html", me="bayo", r=v, created="", upload_ok=False, error="", message="")
    assert "Confirm candidate" not in html
    assert "Only amina, who sent this item, can decide on it." in html
