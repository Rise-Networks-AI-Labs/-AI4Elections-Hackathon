"""Interface strings in English and Nigerian Pidgin.

Screen strings live in eri/web/i18n/<lang>.json. Report sentences (summaries, "Archive searched…", the decision
alerts) come from the bot's files, eri/bot/strings/<lang>.json, so Telegram and the web say the same thing.
In both languages the labels (strong, possible, not_found), the signal names and the note
"This tool reports evidence. A person decides." stay the same (AGENTS.md rules 1-3).
"""
from __future__ import annotations

import json
from functools import cache
from pathlib import Path

LANGS = ("en", "pcm")
WEB_DIR = Path(__file__).resolve().parent / "i18n"
BOT_DIR = Path(__file__).resolve().parents[1] / "bot" / "strings"


@cache
def strings(lang: str) -> dict[str, str]:
    lang = lang if lang in LANGS else "en"
    out: dict[str, str] = {}
    for d in (BOT_DIR, WEB_DIR):
        out.update({k: v for k, v in json.loads((d / f"{lang}.json").read_text(encoding="utf-8")).items()
                    if not k.startswith("_")})
    return out


def translator(lang: str):
    s, fallback = strings(lang), strings("en")

    def t(key: str, **kw) -> str:
        text = s.get(key) or fallback.get(key) or key
        return text.format(**kw) if kw else text

    return t
