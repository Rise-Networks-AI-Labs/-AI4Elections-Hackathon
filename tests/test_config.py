import pytest

from engine.config import ConfigError, Settings


def test_env_file_precedence(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("THRESHOLD=0.4 # suggested by make threshold\nLANG_MIN=\nMATCHER=tfidf\nINCLUDE_DRAFTS=true\n")
    monkeypatch.delenv("THRESHOLD", raising=False)
    monkeypatch.setenv("LANG_MIN", "0.7")
    s = Settings.from_env(env, reload_token="x")
    assert s.threshold == 0.4
    assert s.lang_min == 0.7
    assert s.include_drafts is True
    assert s.reload_token == "x"
    assert s.cards_path == "data/cards/cards.json"


def test_real_env_beats_file_and_overrides_win(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("THRESHOLD=0.4\n")
    monkeypatch.setenv("THRESHOLD", "0.5")
    assert Settings.from_env(env).threshold == 0.5
    assert Settings.from_env(env, threshold=0.2).threshold == 0.2


def test_require_engine(tmp_path):
    with pytest.raises(ConfigError, match="make threshold"):
        Settings(lang_min=0.6).require_engine()
    with pytest.raises(ConfigError):
        Settings(threshold=1.5, lang_min=0.5).require_engine()
    with pytest.raises(ConfigError, match="LANG_MIN"):
        Settings(threshold=0.3, lang_min=1.5).require_engine()
    with pytest.raises(ConfigError, match="MATCHER"):
        Settings(threshold=0.3, lang_min=0.5, matcher="bm25").require_engine()
    with pytest.raises(ConfigError, match="STT_TIMEOUT"):
        Settings(threshold=0.3, stt_timeout=0).require_engine()
    Settings(threshold=0.3, lang_min=0.5).require_engine()
    Settings(threshold=0.3, matcher="embed").require_engine()


def test_lang_min_only_needed_when_a_provider_reports_confidence():
    # No speech provider, or YarnGPT (no language detection): LANG_MIN may stay unset.
    Settings(threshold=0.3).require_engine()
    Settings(threshold=0.3, stt_provider="yarngpt").require_engine()
    # Deepgram reports a language confidence, so it needs LANG_MIN.
    with pytest.raises(ConfigError, match="LANG_MIN must be set: STT_PROVIDER=deepgram"):
        Settings(threshold=0.3, stt_provider="deepgram").require_engine()
    Settings(threshold=0.3, stt_provider="deepgram", lang_min=0.6).require_engine()


def test_stt_timeout_setting(tmp_path, monkeypatch):
    monkeypatch.delenv("STT_TIMEOUT", raising=False)
    assert Settings().stt_timeout == 20.0
    env = tmp_path / ".env"
    env.write_text("STT_TIMEOUT=12 # seconds\n")
    assert Settings.from_env(env).stt_timeout == 12.0
    env.write_text("STT_TIMEOUT=soon\n")
    with pytest.raises(ConfigError, match="STT_TIMEOUT"):
        Settings.from_env(env)


def test_whatsapp_enabled():
    assert not Settings().whatsapp_enabled
    full = dict(meta_app_secret="s", webhook_verify_token="v", whatsapp_token="t", whatsapp_phone_number_id="1")
    assert Settings(**full).whatsapp_enabled
    full["whatsapp_token"] = ""
    assert not Settings(**full).whatsapp_enabled
