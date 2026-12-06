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
def strings(lang: str, landing: bool = False) -> dict[str, str]:
    """Texts for one language; with `landing`, the landing page's own (i18n/landing) on top."""
    lang = lang if lang in LANGS else "en"
    out: dict[str, str] = {}
    for d in (BOT_DIR, WEB_DIR, *([WEB_DIR / "landing"] if landing else [])):
        out.update({k: v for k, v in json.loads((d / f"{lang}.json").read_text(encoding="utf-8")).items()
                    if not k.startswith("_")})
    return out


def translator(lang: str, landing: bool = False):
    s, fallback = strings(lang, landing), strings("en", landing)

    def t(key: str, **kw) -> str:
        text = s.get(key) or fallback.get(key) or key
        return text.format(**kw) if kw else text

    return t


def demo_strings(lang: str) -> dict[str, str]:
    """What landing.js shows. Labels and the not-found sentence are the review tool's own (rules 1 and 2)."""
    s = strings(lang, landing=True)
    title, rider = s["summary_not_found_image"].split(". ", 1)
    return {**{k.removeprefix("js_"): v for k, v in s.items() if k.startswith("js_")},
            **{k: s[k] for k in ("label_strong", "label_possible", "label_not_found")},
            "not_found": title + ".", "not_found_rider": rider}
