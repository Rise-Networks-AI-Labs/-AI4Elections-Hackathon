"""Text normalisation shared by card texts and user questions.

The same normalize() must run on both sides, or the matcher compares
differently-shaped strings.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from pathlib import Path

_NON_WORD = re.compile(r"[\W_]+", re.UNICODE)
_SPACES = re.compile(r"\s+")


def strip_marks(text: str) -> str:
    """Drop combining marks (tone marks, dots below), since Yoruba is often typed without them."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def load_variants(path: str | Path | None) -> dict[str, str]:
    """Read a `variant,standard` CSV. A missing file gives {}."""
    if not path:
        return {}
    p = Path(path)
    if not p.is_file():
        return {}
    variants: dict[str, str] = {}
    with open(p, newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            variant = _basic(row.get("variant") or "")
            standard = _basic(row.get("standard") or "")
            if variant and standard:
                variants[variant] = standard
    return variants


def _basic(text: str) -> str:
    text = strip_marks(text.lower())
    text = _NON_WORD.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


_pattern_cache: dict[int, tuple[dict, re.Pattern | None]] = {}


def _variant_pattern(variants: dict[str, str]) -> re.Pattern | None:
    key = id(variants)
    cached = _pattern_cache.get(key)
    if cached and cached[0] is variants:
        return cached[1]
    if not variants:
        pattern = None
    else:
        ordered = sorted(variants, key=len, reverse=True)  # longer variants first
        pattern = re.compile(r"(?<!\w)(" + "|".join(re.escape(v) for v in ordered) + r")(?!\w)")
    _pattern_cache[key] = (variants, pattern)
    return pattern


def normalize(text: str, variants: dict[str, str] | None = None) -> str:
    """Lowercase, strip marks, turn punctuation and `_` into spaces, squash spaces, apply variants."""
    text = _basic(text or "")
    if variants:
        pattern = _variant_pattern(variants)
        if pattern is not None:
            text = pattern.sub(lambda m: variants[m.group(1)], text)
            text = _SPACES.sub(" ", text).strip()
    return text
