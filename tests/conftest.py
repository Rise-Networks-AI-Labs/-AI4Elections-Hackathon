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
        twilio_auth_token="twilio-token",
        web_dir=str(tmp_path / "no-web-dir"),
    )


# -- speech fakes ------------------------------------------------------------

import shutil  # noqa: E402
import subprocess  # noqa: E402

from engine import speech  # noqa: E402

HAS_FFMPEG = shutil.which("ffmpeg") is not None
needs_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg is not installed")


class FakeSTT:
    """A speech provider that returns whatever the test sets. Registered as `fake`."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.text = "Can I vote without a PVC?"
        self.lang = "en"
        self.conf = 0.95
        self.fail = False
        self.calls = []

    def __call__(self, wav, settings, lang_hint):
        self.calls.append({"bytes": len(wav), "lang_hint": lang_hint})
        if self.fail:
            raise RuntimeError("provider down")
        return speech.ProviderResult(self.text, self.lang, self.conf)


FAKE_STT = FakeSTT()
speech.register_provider("fake", FAKE_STT)


@pytest.fixture
def fake_stt():
    FAKE_STT.reset()
    yield FAKE_STT
    FAKE_STT.reset()


FORMATS = {
    "ogg": (["-c:a", "libopus", "-f", "ogg"], "audio/ogg"),
    "webm": (["-c:a", "libopus", "-f", "webm"], "audio/webm"),
    "m4a": (["-c:a", "aac", "-f", "ipod"], "audio/mp4"),
}


def make_audio(seconds: float = 1.0, fmt: str = "ogg") -> tuple[bytes, str]:
    """A sine tone made by ffmpeg's lavfi source, as (bytes, mime type)."""
    args, mime = FORMATS[fmt]
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
        "-i", f"sine=frequency=440:duration={seconds}:sample_rate=48000", *args, "pipe:1",
    ]
    if fmt == "m4a":
        # the mp4 muxer needs a seekable output
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "a.m4a"
            subprocess.run(cmd[:-1] + [str(out)], check=True, capture_output=True)
            return out.read_bytes(), mime
    return subprocess.run(cmd, check=True, capture_output=True).stdout, mime


@pytest.fixture
def verity(settings):
    from engine.service import Verity

    v = Verity(settings)
    yield v
    v.log.close()


# -- Meta fake ---------------------------------------------------------------


class FakeGraph:
    """Records what WhatsApp would have sent. No network."""

    def __init__(self):
        self.texts: list[tuple[str, str]] = []
        self.audios: list[tuple[str, str]] = []
        self.uploads: list[str] = []
        self.media: dict[str, tuple[bytes, str]] = {}
        self.fail_download = False
        self.fail_send = False

    def send_text(self, to, body):
        from channels.meta import GraphError

        if self.fail_send:
            raise GraphError("send failed")
        self.texts.append((to, body))
        return {"messages": [{"id": "wamid.out"}]}

    def upload_media(self, path, mime="audio/ogg"):
        self.uploads.append(str(path))
        return f"media-{len(self.uploads)}"

    def send_audio(self, to, media_id):
        self.audios.append((to, media_id))
        return {"messages": [{"id": "wamid.out"}]}

    def download_media(self, media_id):
        from channels.meta import GraphError

        if self.fail_download or media_id not in self.media:
            raise GraphError("download failed")
        return self.media[media_id]


@pytest.fixture
def graph():
    return FakeGraph()
