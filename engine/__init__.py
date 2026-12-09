"""Verity engine: picks a human-checked answer card for a voter's question.

There is no language model anywhere in this package. Every reply is either a
stored card's text or a fixed system line (engine.system_lines).
"""

__version__ = "0.1.0"

LANGS = ("en", "pcm", "yo", "ha", "ig")

LANG_NAMES = {
    "en": "English",
    "pcm": "Pidgin",
    "yo": "Yoruba",
    "ha": "Hausa",
    "ig": "Igbo",
}
