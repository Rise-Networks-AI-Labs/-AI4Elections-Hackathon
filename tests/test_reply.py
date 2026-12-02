import pytest

from engine.match import Match, Matcher
from engine.reply import Reply, decide, render, system_reply

T = 0.36


@pytest.fixture
def matcher(store):
    return Matcher(store)


def test_below_threshold_is_c000(store, audio_dir):
    r = decide(Match("C-901", "en", 0.2, "x"), store, None, False, T, audio_dir)
    assert (r.type, r.card_id, r.refused) == ("cant_confirm", "C-000", True)
    assert r.source is None


def test_no_match_uses_request_language(store, audio_dir):
    r = decide(None, store, "pcm", False, T, audio_dir)
    assert r.card_id == "C-000" and r.lang == "pcm"
    assert r.text.startswith("We no fit confirm")
    assert decide(None, store, None, False, T, audio_dir).lang == "en"


def test_partisan_is_c001(store, matcher, audio_dir):
    r = decide(matcher.best("Who should I vote for?"), store, None, False, T, audio_dir)
    assert (r.type, r.card_id, r.refused, r.source) == ("not_our_area", "C-001", True, None)
    assert "Source:" not in r.text


def test_answer_ends_with_source(store, matcher, audio_dir):
    r = decide(matcher.best("Can I vote without a PVC?"), store, None, False, T, audio_dir)
    assert r.type == "answer" and not r.refused and r.card_id == "C-901"
    assert r.text.endswith("Source: TEST SOURCE (dev only).")
    assert r.source["title"] == "TEST SOURCE (dev only)"


def test_source_with_section(store, audio_dir):
    from dataclasses import replace

    card = store.card("C-901")
    store.cards["C-901"] = replace(card, source={"title": "Electoral Act 2026", "url": "", "section": "s. 47"})
    r = decide(Match("C-901", "en", 0.9, "x"), store, None, False, T, audio_dir)
    assert r.text.endswith("Source: Electoral Act 2026, s. 47.")


@pytest.mark.parametrize("lang,question,prefix", [
    ("en", "Can I vote without a PVC?", "Here is what INEC's official guidance says:"),
    ("pcm", "I fit vote if I no get PVC?", "See wetin INEC official guide talk:"),
])
def test_rumour_prefix(store, matcher, audio_dir, lang, question, prefix):
    r = decide(matcher.best(question), store, None, True, T, audio_dir)
    assert r.type == "rumour" and r.lang == lang
    assert r.text.startswith(prefix)
    for word in ("false", "fake", "lie"):
        assert word not in r.text.lower().split()
        assert word not in prefix.lower()


def test_english_fallback(store, audio_dir):
    r = decide(Match("C-901", "en", 0.9, "x"), store, "yo", False, T, audio_dir)
    assert r.lang == "en" and r.card_id == "C-901"


def test_audio_only_when_clip_exists(store, audio_dir):
    r = decide(Match("C-902", "en", 0.9, "x"), store, None, False, T, audio_dir)
    assert r.audio_url is None and r.audio_path is None
    clip = audio_dir / "C-902.en.ogg"
    clip.write_bytes(b"OggS")
    r = decide(Match("C-902", "en", 0.9, "x"), store, None, False, T, audio_dir)
    assert r.audio_url == "/v1/audio/C-902/en"
    assert r.audio_path == str(clip)
    assert "audio_path" not in r.public()


def test_render_per_channel():
    r = Reply("answer", "C-901", "en", "Text.", audio_url="/v1/audio/C-901/en", audio_path="/x.ogg")
    assert render(r, "whatsapp") == {"text": "Text.", "audio_path": "/x.ogg"}
    assert render(r, "instagram") == {"text": "Text."}
    assert render(r, "phone") == {"audio_path": "/x.ogg", "fallback_text": "Text."}
    web = render(r, "web")
    assert web["text"] == "Text." and "audio_path" not in web


def test_system_reply():
    r = system_reply("language_not_live", "en", language="yo")
    assert r.text == "Verity is still learning Yoruba. For now, please ask in English or Pidgin."
    assert r.type == "info" and r.refused
