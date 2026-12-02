import csv
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.cards import CardStore  # noqa: E402
from engine.config import Settings  # noqa: E402
from scripts.export_cards import build_cards  # noqa: E402

DEV_CSV = ROOT / "data" / "cards" / "dev_cards.csv"
OFFTOPIC_CSV = ROOT / "tests" / "dev_offtopic.csv"
VARIANTS_CSV = ROOT / "data" / "spelling_variants.csv"


def dev_rows():
    with open(DEV_CSV, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def offtopic_rows():
    with open(OFFTOPIC_CSV, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


@pytest.fixture
def cards_path(tmp_path):
    cards, report = build_cards(dev_rows(), include_drafts=True)
    assert not report["errors"]
    path = tmp_path / "cards.json"
    path.write_text(json.dumps(cards, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


@pytest.fixture
def store(cards_path):
    return CardStore.from_file(cards_path, include_drafts=True)


@pytest.fixture
def audio_dir(tmp_path):
    d = tmp_path / "audio"
    d.mkdir()
    return d


@pytest.fixture
def settings(tmp_path, cards_path, audio_dir):
    return Settings(
        cards_path=str(cards_path),
        audio_dir=str(audio_dir),
        spelling_variants_path=str(VARIANTS_CSV),
        threshold=0.36,
        lang_min=0.6,
        include_drafts=True,
        log_db=str(tmp_path / "log.sqlite"),
        stt_provider="fake",
        meta_app_secret="test-secret",
        webhook_verify_token="verify-me",
        whatsapp_token="fake-token",
        whatsapp_phone_number_id="123456",
        reload_token="reload-me",
        web_dir=str(tmp_path / "no-web-dir"),
    )
