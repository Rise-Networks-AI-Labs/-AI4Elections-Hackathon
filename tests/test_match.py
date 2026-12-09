import pytest

from engine.match import Matcher
from engine.normalize import load_variants, normalize, strip_marks
from tests.conftest import VARIANTS_CSV


@pytest.fixture
def matcher(store):
    return Matcher(store, variants=load_variants(VARIANTS_CSV))


def test_every_dev_text_matches_its_own_card(store, matcher):
    for lang in ("en", "pcm"):
        for card, entry in store.usable_entries(lang):
            if card.kind == "cant_confirm":
                continue
            for text in entry.texts:
                m = matcher.best(text, lang=lang)
                assert m.card_id == card.card_id, text
                assert m.score > 0.99, text


def test_case_punctuation_spacing(matcher):
    a = matcher.best("Can I vote without a PVC?")
    b = matcher.best("  can i   VOTE without a pvc!!! ")
    assert a.card_id == b.card_id == "C-901"
    assert abs(a.score - b.score) < 1e-9


def test_normalize():
    assert normalize("Hello,   WORLD_now!") == "hello world now"
    assert strip_marks("Ṣé mo le dìbò") == "Se mo le dibo"
    assert normalize("Ṣé mo le DÌBÒ?") == "se mo le dibo"
    variants = load_variants(VARIANTS_CSV)
    assert normalize("Wettin dey happen", variants) == "wetin dey happen"
    assert normalize("wettinx", variants) == "wettinx"  # whole words only


def test_longer_variants_first():
    variants = {"how far": "hello", "how far now": "greeting"}
    assert normalize("How far now", variants) == "greeting"


def test_missing_variants_file(tmp_path):
    assert load_variants(tmp_path / "nope.csv") == {}


def test_variants_and_marks_reach_the_matcher(store):
    variants = {"vot": "vote"}
    m = Matcher(store, variants=variants)
    assert m.best("Can I vot without a PVC?", lang="en").score > 0.99
    assert m.best("Cán I vóte wíthout a PVC?", lang="en").score > 0.99


def test_auto_language_picks_pidgin(matcher):
    m = matcher.best("I fit vote if I no get PVC?")
    assert m.lang == "pcm" and m.card_id == "C-901"
    assert matcher.best("Can I vote without a PVC?").lang == "en"


def test_c000_never_matched(store, matcher):
    c000 = store.card("C-000").langs["en"].answer
    m = matcher.best(c000)
    assert m.card_id != "C-000"
    for lang in ("en", "pcm"):
        assert "C-000" not in matcher.indexes[lang].card_ids
        assert "C-001" in matcher.indexes[lang].card_ids


def test_empty_input(matcher):
    assert matcher.best("") is None
    assert matcher.best("  ?! ") is None


def test_weak_match_still_returned(matcher):
    m = matcher.best("What is the price of rice today?")
    assert m is not None and m.score < 0.36


def test_exclude(store):
    key = ("C-901", "en", normalize("Do I need a PVC to vote?"))
    m = Matcher(store, exclude={key})
    assert "do i need a pvc to vote" not in m.indexes["en"].texts


def test_all_stop_words_disables_word_view(store):
    from engine.cards import CardStore, parse_cards

    cards = [
        {"card_id": "C-000", "kind": "cant_confirm", "source": {}, "langs": {"en": {"answer": "x", "status": "live"}}},
        {"card_id": "C-001", "kind": "not_our_area", "source": {}, "langs": {"en": {"question": "who", "answer": "x", "status": "live"}}},
    ]
    m = Matcher(CardStore(parse_cards(cards)))
    assert m.indexes["en"].word is None
    assert m.best("who").score > 0.99
