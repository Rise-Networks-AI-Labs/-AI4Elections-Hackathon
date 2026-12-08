"""Make card clips with YarnGPT text-to-speech, for a person to listen to and approve.

Usage:
    python scripts/make_card_audio.py --cards data/cards/cards.json --out audio \
        [--voice en=<voice> --voice pcm=<voice>] [--include-drafts] [--force] [--only C-105]
    python scripts/make_card_audio.py --list-voices

Needs VOICE_PROVIDER=yarngpt and VOICE_API_KEY in .env. Every call spends
YarnGPT credits, so existing clips are skipped unless --force is given.

Each clip reads exactly the text a voter would get: the card's answer, plus
"Source: ..." for answer cards. Nothing is translated or reworded. Writes
audio/<card_id>.<lang>.ogg (Ogg Opus, mono), the format WhatsApp plays as a
voice note. A generated clip is NOT approved until someone who speaks the
language has listened to it: check pronunciation, especially in Pidgin.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine import LANGS  # noqa: E402
from engine.cards import CardStore  # noqa: E402
from engine.config import Settings  # noqa: E402
from engine.reply import source_line  # noqa: E402
from engine.yarngpt import YarnGPTClient, YarnGPTError  # noqa: E402


def clip_text(card, lang: str, entry) -> str:
    text = entry.answer.strip()
    if card.kind == "answer":
        text = f"{text} {source_line(card.source, lang)}"
    return text


def to_ogg_opus(audio: bytes) -> bytes:
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
           "-ac", "1", "-ar", "48000", "-c:a", "libopus", "-b:a", "32k", "-f", "ogg", "pipe:1"]
    proc = subprocess.run(cmd, input=audio, capture_output=True, timeout=60, check=False)
    if proc.returncode != 0 or not proc.stdout:
        raise RuntimeError("ffmpeg could not convert the clip to Ogg Opus")
    return proc.stdout


def parse_voices(items: list[str]) -> dict[str, str]:
    voices = {}
    for item in items:
        lang, sep, voice = item.partition("=")
        if not sep or lang not in LANGS or not voice:
            raise SystemExit(f"--voice must look like en=<voice id>, got {item!r}")
        voices[lang] = voice
    return voices


def make_clips(store, client, out_dir: Path, voices: dict, force=False, only=None, convert=to_ogg_opus):
    made, skipped, failed = [], [], []
    for lang in LANGS:
        for card, entry in store.usable_entries(lang):
            if only and card.card_id not in only:
                continue
            path = out_dir / f"{card.card_id}.{lang}.ogg"
            if path.exists() and not force:
                skipped.append(path)
                continue
            try:
                mp3 = client.synthesize(clip_text(card, lang, entry), voice=voices.get(lang), output_format="mp3")
                path.write_bytes(convert(mp3))
                made.append(path)
            except (YarnGPTError, RuntimeError) as exc:
                failed.append((path, str(exc)))
    return made, skipped, failed


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Make card clips with YarnGPT text-to-speech.")
    parser.add_argument("--cards", default="data/cards/cards.json")
    parser.add_argument("--out", default="audio")
    parser.add_argument("--voice", action="append", default=[], help="lang=voice id, e.g. en=umar (repeatable)")
    parser.add_argument("--include-drafts", action="store_true")
    parser.add_argument("--force", action="store_true", help="remake clips that already exist")
    parser.add_argument("--only", action="append", help="only this card ID (repeatable)")
    parser.add_argument("--list-voices", action="store_true")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    if settings.voice_provider != "yarngpt" or not settings.voice_api_key:
        print("Set VOICE_PROVIDER=yarngpt and VOICE_API_KEY in .env first.")
        return 1
    client = YarnGPTClient.for_voice(settings, timeout=180)
    if args.list_voices:
        for voice in client.voices():
            print(voice)
        return 0
    if shutil.which("ffmpeg") is None:
        print("ffmpeg is needed to convert clips to Ogg Opus.")
        return 1

    voices = {lang: v for lang in LANGS if (v := settings.voice_for(lang))}
    voices.update(parse_voices(args.voice))
    store = CardStore.from_file(args.cards, include_drafts=args.include_drafts)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    made, skipped, failed = make_clips(store, client, out_dir, voices, args.force, set(args.only or ()))
    print(f"Made {len(made)} clips, skipped {len(skipped)} that already exist, {len(failed)} failed.")
    for path, err in failed:
        print(f"  FAILED {path.name}: {err}")
    if made:
        print("\nListen to each new clip before it goes live (pronunciation, especially Pidgin):")
        for path in made:
            print(f"  {path}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
