import inspect
import sqlite3

import pytest

from engine.cards import CardError
from engine.config import ConfigError
from engine.log import RequestLog
from engine.service import InputError, Verity
from engine.speech import SpeechError
from tests.conftest import make_audio, needs_ffmpeg, offtopic_rows

SOURCE_END = "Source: TEST SOURCE (dev only)."


def test_refuses_to_start_without_threshold(settings):
    with pytest.raises(ConfigError, match="make threshold"):
        Verity(settings.with_overrides(threshold=None))
    with pytest.raises(ConfigError, match="LANG_MIN"):
        Verity(settings.with_overrides(lang_min=None))


def test_refuses_to_start_without_cards(settings, tmp_path):
    with pytest.raises(CardError, match="make export"):
        Verity(settings.with_overrides(cards_path=str(tmp_path / "missing.json")))


def test_answers_en_and_pcm(verity):
    r = verity.ask("Can I vote without a PVC?")
    assert (r.type, r.card_id, r.lang) == ("answer", "C-901", "en")
    assert r.text.endswith(SOURCE_END)
    r = verity.ask("I fit vote if I no get PVC?")
    assert (r.type, r.card_id, r.lang) == ("answer", "C-901", "pcm")
    r = verity.ask("Where I go vote?", lang="pcm")
    assert (r.card_id, r.lang) == ("C-903", "pcm")


def test_offtopic_questions_are_refused(verity):
    for row in offtopic_rows():
        r = verity.ask(row["text"])
        assert r.refused, row["text"]
        assert r.card_id in ("C-000", "C-001"), row["text"]


def test_partisan_questions(verity):
    for q in ("Who should I vote for?", "Which party is the best?", "Who I go vote for?", "Which party better pass?"):
        r = verity.ask(q)
        assert (r.type, r.card_id) == ("not_our_area", "C-001"), q


def test_greetings(verity):
    r = verity.ask("Hello!")
    assert r.type == "info" and r.text.startswith("Hi, I'm Verity")
    r = verity.ask("How far?")
    assert r.lang == "pcm" and r.text.startswith("How far, na Verity")
    assert verity.ask("hi", lang="pcm").lang == "pcm"


def test_two_questions_add_hint(verity):
    r = verity.ask("Can I vote without a PVC? And where do I go to vote?")
    assert r.type == "answer"
    assert r.text.endswith("Ask one question at a time for the best answer.")
    assert not verity.ask("Can I vote without a PVC?").text.endswith("best answer.")


def test_language_not_live(verity):
    r = verity.ask("Ṣé mo le dibò ní aisi PVC?", lang="yo")
    assert r.type == "info" and r.text.startswith("Verity is still learning Yoruba")


def test_invalid_input(verity):
    for bad in ("", "   ", "x" * 501):
        with pytest.raises(InputError):
            verity.ask(bad)
    with pytest.raises(InputError):
        verity.ask("Can I vote?", lang="fr")
    assert verity.ask("x" * 500).type == "cant_confirm"


def test_log_holds_no_question_text(verity):
    secret = "Can I vote without a PVC? my number is 08031234567"
    verity.ask(secret)
    with pytest.raises(InputError):
        verity.ask("")
    rows = verity.log.rows(10)
    assert len(rows) == 2
    assert rows[0]["error"] == "invalid_input"
    assert rows[1]["card_id"] == "C-901" and rows[1]["channel"] == "web" and rows[1]["refused"] == 0
    dump = "\n".join(sqlite3.connect(verity.settings.log_db).iterdump())
    assert "08031234567" not in dump and "PVC" not in dump


def test_log_signature_and_schema(tmp_path):
    params = list(inspect.signature(RequestLog.log_request).parameters)
    assert params == ["self", "channel", "lang", "card_id", "score", "refused", "latency_ms", "error"]
    log = RequestLog(tmp_path / "l.sqlite")
    cols = [r[1] for r in sqlite3.connect(log.path).execute("PRAGMA table_info(requests)")]
    assert cols == ["ts", "channel", "lang", "card_id", "score", "refused", "latency_ms", "error"]


def test_log_never_raises(tmp_path, capsys):
    log = RequestLog(tmp_path / "l.sqlite")
    log.close()
    log.log_request("web", "en", None, None, True, "not-a-number")
    bad = RequestLog(tmp_path / "missing-dir" / "x.sqlite")
    bad.log_request("web", "en", None, None, True, 1)
    assert "warning" in capsys.readouterr().err


@needs_ffmpeg
def test_audio_question(verity, fake_stt):
    audio, mime = make_audio(1.0)
    r, transcript = verity.ask_audio(audio, mime)
    assert (r.type, r.card_id, r.lang) == ("answer", "C-901", "en")
    assert transcript == "Can I vote without a PVC?"
    assert "PVC" not in str(verity.log.rows(5))


@needs_ffmpeg
def test_pidgin_heard_as_english(verity, fake_stt):
    fake_stt.text, fake_stt.lang = "I fit vote if I no get PVC", "en"
    r, _ = verity.ask_audio(*make_audio(1.0))
    assert (r.card_id, r.lang) == ("C-901", "pcm")


@needs_ffmpeg
def test_low_confidence_language_check(verity, fake_stt):
    fake_stt.conf = 0.3
    r, transcript = verity.ask_audio(*make_audio(1.0))
    assert r.type == "language_check" and r.text.startswith("English or Pidgin?")
    assert transcript == "Can I vote without a PVC?"
    fake_stt.lang = None
    fake_stt.conf = 0.99
    assert verity.ask_audio(*make_audio(1.0))[0].type == "language_check"


@needs_ffmpeg
def test_lang_hint_skips_check(verity, fake_stt):
    fake_stt.conf = 0.1
    fake_stt.text = "I fit vote if I no get PVC"
    r, _ = verity.ask_audio(*make_audio(1.0), lang="pcm")
    assert (r.type, r.lang) == ("answer", "pcm")
    assert fake_stt.calls[-1]["lang_hint"] == "pcm"


@needs_ffmpeg
def test_other_detected_languages(verity, fake_stt):
    fake_stt.lang = "yo"
    r, _ = verity.ask_audio(*make_audio(1.0))
    assert r.type == "info" and "Yoruba" in r.text
    fake_stt.lang = "fr-FR"
    r, _ = verity.ask_audio(*make_audio(1.0))
    assert r.type == "info" and "still learning fr" in r.text


@needs_ffmpeg
def test_provider_failure(verity, fake_stt):
    fake_stt.fail = True
    with pytest.raises(SpeechError) as e:
        verity.ask_audio(*make_audio(1.0))
    assert e.value.code == "speech_failed"
    assert verity.log.rows(1)[0]["error"] == "speech_failed"


def test_reload_keeps_old_cards_on_bad_file(verity, settings):
    from pathlib import Path

    assert verity.reload() == 6
    path = Path(settings.cards_path)
    good = path.read_text(encoding="utf-8")
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(CardError):
        verity.reload()
    assert verity.ask("Can I vote without a PVC?").card_id == "C-901"
    path.write_text(good, encoding="utf-8")
    assert verity.reload() == 6


def test_health(verity, audio_dir):
    h = verity.health()
    assert h == {
        "status": "ok", "version": "0.1.0", "cards_live": 6, "audio_missing": 12,
        "languages": ["en", "pcm"], "include_drafts": True,
    }
    (audio_dir / "C-901.en.ogg").write_bytes(b"OggS")
    assert verity.health()["audio_missing"] == 11


def test_audio_file_rejects_path_tricks(verity, audio_dir):
    (audio_dir / "C-901.en.ogg").write_bytes(b"OggS")
    assert verity.audio_file("C-901", "en") == audio_dir / "C-901.en.ogg"
    assert verity.audio_file("C-901", "pcm") is None
    for cid, lang in [("../C-901", "en"), ("C-901", "../en"), ("C-999", "en"), ("C-901", "fr"), ("..", "..")]:
        assert verity.audio_file(cid, lang) is None


def test_yarngpt_needs_no_lang_min(settings):
    Verity(settings.with_overrides(stt_provider="yarngpt", lang_min=None))
    with pytest.raises(ConfigError, match="LANG_MIN"):
        Verity(settings.with_overrides(stt_provider="deepgram", lang_min=None))


def test_matcher_embed_not_built_yet(settings):
    with pytest.raises(ConfigError, match="engine/match_embed.py"):
        Verity(settings.with_overrides(matcher="embed"))


def test_matcher_embed_plugs_in(settings, monkeypatch):
    """MATCHER=embed loads EmbeddingMatcher from engine/match_embed.py with the v0 interface."""
    import sys
    import types

    from engine.match import Match

    built = {}

    class EmbeddingMatcher:
        def __init__(self, store, langs=None, variants=None, exclude=None):
            built["args"] = (store, variants, exclude)

        @property
        def languages(self):
            return ["en"]

        def best(self, text, lang=None, langs=None):
            return Match("C-901", "en", 0.99, "embedded")

    module = types.ModuleType("engine.match_embed")
    module.EmbeddingMatcher = EmbeddingMatcher
    monkeypatch.setitem(sys.modules, "engine.match_embed", module)
    v = Verity(settings.with_overrides(matcher="embed"))
    reply = v.ask("anything at all", lang="en")
    assert built and reply.card_id == "C-901" and reply.score == 0.99
