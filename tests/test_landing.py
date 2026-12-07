"""The public landing page (/): security policy, wording rules, and no claims beyond the build."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from eri.web import views
from eri.web.landing import CASES, PHOTOS
from eri.wording import has_verdict_word
from tests.test_web import _client, web  # noqa: F401  (web is a fixture)

STATIC = Path(__file__).resolve().parents[1] / "eri" / "web" / "static"
NOT_FOUND_RIDER = "This does not mean the item is new or authentic."     # the required wording (rule 2)


RIDER_PCM = "This one no mean say the item new or say e real."


@pytest.fixture
def page(web):  # noqa: F811
    mod, _ = web
    r = _client(mod).get("/")
    assert r.status_code == 200
    return r


@pytest.fixture
def pidgin(web):  # noqa: F811
    mod, _ = web
    return _client(mod).post("/language", data={"language": "pcm", "next": "/"})


def _text(page) -> str:
    return re.sub(r"\s+", " ", BeautifulSoup(page.text, "html.parser").get_text(" "))


def _demo(page) -> dict:
    return json.loads(BeautifulSoup(page.text, "html.parser").body["data-strings"])


def _landing(lang: str) -> dict:
    return json.loads((STATIC.parent / "i18n" / "landing" / f"{lang}.json").read_text(encoding="utf-8"))


def test_open_to_all_with_the_same_security_headers(page):
    assert "script-src 'self'" in page.headers["content-security-policy"]
    assert "unsafe" not in page.headers["content-security-policy"]
    assert page.headers["x-frame-options"] == "DENY"
    assert 'href="/app"' in page.text


def test_no_inline_code_and_no_outside_assets(page):
    soup = BeautifulSoup(page.text, "html.parser")
    assert not soup.find_all("style") and not soup.find_all(style=True)
    assert all(s.get("src", "").startswith("/app/static/") for s in soup.find_all("script"))
    assert all(s["href"].startswith("/app/static/") for s in soup.find_all("link"))
    forms = soup.find_all("form")                                       # the language menu only: takes no uploads
    assert [f["action"] for f in forms] == ["/language"]
    js = (STATIC / "landing.js").read_text(encoding="utf-8")
    assert " style=" not in js                                          # blocked by the policy in innerHTML too
    assert not re.search(r"https?://|fetch\(|XMLHttpRequest|sendBeacon", js)
    assert not re.search(r"https?://|@import", (STATIC / "landing.css").read_text(encoding="utf-8"))


def test_no_verdict_words(page):
    text = _text(page)
    assert NOT_FOUND_RIDER in text
    assert not has_verdict_word(text.replace(NOT_FOUND_RIDER, "")), text
    js = (STATIC / "landing.js").read_text(encoding="utf-8")
    demo = _demo(page)
    assert demo["not_found"] == "Not found in archive of {n} items." and demo["not_found_rider"] == NOT_FOUND_RIDER
    assert not re.search(r"\b(?:fake|genuine|authentic|fraud|falsely|misleading)", js, re.I)


def test_carries_the_note_and_the_prototype_notice(page):
    text = _text(page)
    assert views.NOTE in text
    assert "not approved for operational electoral deployment" in text


def test_claims_only_what_is_built(page):
    text = _text(page)
    assert "Video is not built yet." in text
    assert not re.search(r"EC8A|result sheet|IReV|DINO|CLIP|FAISS|keyframe", text)


def test_cases_come_from_the_problem_statement():
    doc = (STATIC.parents[2] / "docs" / "PROBLEM_STATEMENT.md").read_text(encoding="utf-8")
    assert all(c["url"] in doc and c["election"] in doc for c in CASES)


def test_both_languages_have_the_same_texts_and_placeholders():
    en, pcm = _landing("en"), _landing("pcm")
    assert en.keys() == pcm.keys()
    for k in en:
        assert sorted(re.findall(r"\{\w+\}", en[k])) == sorted(re.findall(r"\{\w+\}", pcm[k])), k


def test_every_text_is_used(page):
    html = (STATIC.parent / "templates" / "landing.html").read_text(encoding="utf-8")
    js = (STATIC / "landing.js").read_text(encoding="utf-8")
    for k in _landing("en"):
        if not k.startswith(("_", "case")) or k.startswith("cases"):
            assert k == "_review" or f"t('{k}'" in html or f'tr("{k.removeprefix("js_")}"' in js, k
    assert not re.search(r">\w+_\w+<", page.text)                       # no raw keys on the page


@pytest.mark.parametrize("lang", ["en", "pcm"])
def test_no_verdict_words_in_either_language(lang):
    for k, v in _landing(lang).items():
        assert not has_verdict_word(v.replace(NOT_FOUND_RIDER, "")), (k, v)


def test_pidgin_page_keeps_labels_note_and_not_found_wording(pidgin):
    assert '<html lang="pcm">' in pidgin.text and "Every picture wey dey trend get history." in pidgin.text
    assert views.NOTE in _text(pidgin) and "Video never ready." in _text(pidgin)
    demo = _demo(pidgin)
    assert [demo[f"label_{x}"] for x in views.LABELS] == ["Strong match", "Possible match", "Not found"]
    assert demo["not_found"] == "I no see am for archive of {n} items." and demo["not_found_rider"] == RIDER_PCM


def test_altered_pictures_are_stamped():
    js = (STATIC / "landing.js").read_text(encoding="utf-8")
    assert js.count("stampTest(") >= 4 and '"TEST SAMPLE"' in js


def test_fonts_ship_with_their_licence():
    names = {p.name for p in (STATIC / "fonts").iterdir()}
    used = set(re.findall(r"fonts/([\w-]+\.woff2)", (STATIC / "fonts.css").read_text(encoding="utf-8")))
    assert used <= names and "OFL.txt" in names


def test_photos_are_small_openly_licensed_and_credited(page):
    links = {a["href"] for a in BeautifulSoup(page.text, "html.parser").select(".credits a")}
    for slot, p in PHOTOS.items():
        data = (STATIC / "img" / p["src"]).read_bytes()
        assert len(data) < 200_000 and b"Exif" not in data[:4096], slot
        assert p["credit"], slot
        assert p["licence"].startswith("CC BY") and {p["source"], p["licence_url"]} <= links, slot
    sent = json.loads(BeautifulSoup(page.text, "html.parser").body["data-photos"])
    assert sent.keys() == PHOTOS.keys() and all(p["src"].startswith("/app/static/img/") for p in sent.values())


def test_page_says_the_photo_stories_are_made_up(page):
    assert "made-up samples, not the photos' real history" in _text(page)
    assert "drawn by code" not in _text(page)
    assert not BeautifulSoup(page.text, "html.parser").footer.find_all("a")          # credits are under Questions
    js = (STATIC / "landing.js").read_text(encoding="utf-8")
    assert "TEST SAMPLE · NOT REAL NEWS" in js and js.count("stampSample(") == 3      # defined; copies; story
