"""The public landing page (/): security policy, wording rules, and no claims beyond the build."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from eri.web import views
from eri.web.landing import CASES
from eri.wording import has_verdict_word
from tests.test_web import _client, web  # noqa: F401  (web is a fixture)

STATIC = Path(__file__).resolve().parents[1] / "eri" / "web" / "static"
NOT_FOUND_RIDER = "This does not mean the item is new or authentic."     # the required wording (rule 2)


@pytest.fixture
def page(web):  # noqa: F811
    mod, _ = web
    r = _client(mod).get("/")
    assert r.status_code == 200
    return r


def _text(page) -> str:
    return re.sub(r"\s+", " ", BeautifulSoup(page.text, "html.parser").get_text(" "))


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
    assert not soup.find_all("form")                                    # takes no uploads
    js = (STATIC / "landing.js").read_text(encoding="utf-8")
    assert " style=" not in js                                          # blocked by the policy in innerHTML too
    assert not re.search(r"https?://|fetch\(|XMLHttpRequest|sendBeacon", js)
    assert not re.search(r"https?://|@import", (STATIC / "landing.css").read_text(encoding="utf-8"))


def test_no_verdict_words(page):
    text = _text(page)
    assert NOT_FOUND_RIDER in text
    assert not has_verdict_word(text.replace(NOT_FOUND_RIDER, "")), text
    js = (STATIC / "landing.js").read_text(encoding="utf-8")
    assert "Not found in archive of ${ARCH.length} items." in js and NOT_FOUND_RIDER in js
    js = js.replace(NOT_FOUND_RIDER, "")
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
    assert not any(has_verdict_word(c["shared"] + " " + c["reported"]) for c in CASES)


def test_altered_pictures_are_stamped():
    js = (STATIC / "landing.js").read_text(encoding="utf-8")
    assert js.count("stampTest(") >= 4 and '"TEST SAMPLE"' in js


def test_fonts_ship_with_their_licence():
    names = {p.name for p in (STATIC / "fonts").iterdir()}
    used = set(re.findall(r"fonts/([\w-]+\.woff2)", (STATIC / "fonts.css").read_text(encoding="utf-8")))
    assert used <= names and "OFL.txt" in names
