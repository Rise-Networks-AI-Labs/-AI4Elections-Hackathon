import json

import pytest

from engine.cards import CardError, CardStore, load_cards, parse_cards


def card(cid, kind="answer", langs=None, source=None):
    return {
        "card_id": cid, "faq_id": None, "topic": None, "kind": kind,
        "source": source if source is not None else {"title": "T", "url": "", "section": "s"},
        "checked_on": None,
        "langs": langs if langs is not None else {"en": {"question": "Q", "paraphrases": [], "answer": "A", "status": "live"}},
    }


def base():
    return [card("C-000", "cant_confirm", source={}), card("C-001", "not_our_area", source={})]


def test_missing_system_cards():
    with pytest.raises(CardError, match="C-000"):
        parse_cards([card("C-001", "not_our_area")])
    with pytest.raises(CardError, match="C-001"):
        parse_cards([card("C-000", "cant_confirm")])


def test_repeated_and_bad_ids():
    with pytest.raises(CardError, match="more than once"):
        parse_cards(base() + [card("C-901"), card("C-901")])
    with pytest.raises(CardError, match="Bad card ID"):
        parse_cards(base() + [card("X-1")])


def test_unknown_kind_lang_status():
    with pytest.raises(CardError, match="kind"):
        parse_cards(base() + [card("C-901", kind="opinion")])
    with pytest.raises(CardError, match="language"):
        parse_cards(base() + [card("C-901", langs={"fr": {"answer": "A", "status": "live"}})])
    with pytest.raises(CardError, match="status"):
        parse_cards(base() + [card("C-901", langs={"en": {"answer": "A", "status": "ok"}})])


def test_answer_card_without_source():
    with pytest.raises(CardError, match="source"):
        parse_cards(base() + [card("C-901", source={"title": "T"})])


def test_drafts_hidden_unless_included():
    draft = {"en": {"question": "Q", "paraphrases": [], "answer": "A", "status": "draft"}}
    cards = parse_cards(base() + [card("C-901", langs=draft)])
    assert not CardStore(cards).usable("C-901", "en")
    assert CardStore(cards, include_drafts=True).usable("C-901", "en")


def test_empty_answer_never_usable():
    empty = {"en": {"question": "Q", "paraphrases": [], "answer": " ", "status": "live"}}
    cards = parse_cards(base() + [card("C-901", langs=empty)])
    assert not CardStore(cards, include_drafts=True).usable("C-901", "en")


def test_english_fallback(store):
    assert store.entry_for("C-901", "pcm")[0] == "pcm"
    assert store.entry_for("C-901", "yo")[0] == "en"
    assert store.entry_for("C-999", "en") is None


def test_languages_ignores_system_cards():
    only_system = parse_cards(base())
    assert CardStore(only_system).languages() == []
    cards = parse_cards(
        [card("C-000", "cant_confirm", langs={"en": {"answer": "x", "status": "live"}, "yo": {"answer": "x", "status": "live"}})]
        + [card("C-001", "not_our_area")]
        + [card("C-901")]
    )
    assert CardStore(cards).languages() == ["en"]


def test_dev_store(store):
    assert store.languages() == ["en", "pcm"]
    assert store.live_count() == 6
    assert [c.card_id for c, _ in store.usable_entries("pcm")] == ["C-000", "C-001", "C-901", "C-902", "C-903", "C-904"]
    store.check_ready()


def test_check_ready():
    draft_system = parse_cards(
        [card("C-000", "cant_confirm", langs={"en": {"answer": "x", "status": "draft"}}), card("C-001", "not_our_area")]
    )
    with pytest.raises(CardError, match="C-000"):
        CardStore(draft_system).check_ready()
    CardStore(draft_system, include_drafts=True).check_ready()


def test_missing_file(tmp_path):
    with pytest.raises(CardError, match="make export"):
        load_cards(tmp_path / "nope.json")


def test_invalid_json(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text("{", encoding="utf-8")
    with pytest.raises(CardError, match="JSON"):
        load_cards(p)
    p.write_text(json.dumps({"not": "a list"}), encoding="utf-8")
    with pytest.raises(CardError):
        load_cards(p)
