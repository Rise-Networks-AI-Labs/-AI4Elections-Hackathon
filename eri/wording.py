"""Wording guard for text that reaches a report (AGENTS.md rule 1: no verdicts in tool output).

Outlet headlines often carry the outlet's own verdict: "False! ...", "FACT-CHECK: ...",
"..., misleading", "... No, claim is false". `strip_verdict` removes those leading and trailing labels
so titles and descriptions describe the claim, not a judgement. In the middle of a sentence it only
makes rewrites that keep the meaning of the claim ("falsely shared as" -> "shared as", "false claim" ->
"claim", "fake letter" -> "purported letter"); `has_verdict_word` lets callers count what is left
for a human to look at.
"""
from __future__ import annotations

import re

_LABELS = (r"fact[\s-]*check(?:ed)?|live[\s-]*check|quick[\s-]*check|false|misleading|true|fake|"
           r"partly false|partly true|half true|mostly false|mostly true|no evidence|unverified|unproven|"
           r"manipulated|altered|doctored|out of context|satire|explainer|scam|malicious|ai[\s-]*generated|"
           r"don[\u2019']?t be fooled|debunked|verdict")
_DASH = r"\u2013\u2014"
_PREFIX = re.compile(rf"^\s*(?:{_LABELS})\s*[!:.|{_DASH}-]+\s*", re.I)
_SUFFIX = re.compile(
    rf"(?:[\s,;:{_DASH}-]+|\s*[?.!]\s*)"
    rf"(?:(?:no|yes)\s*[,.!]?\s*)?(?:(?:the\s+)?claims?\s+)?(?:(?:is|are|was|were|as|it'?s)\s+)?"
    rf"(?:{_LABELS})\s*[!.]*\s*$", re.I)
_NOUNS = (r"claims?|reports?|news|information|story|stories|narratives?|posts?|messages?|"
          r"letters?|documents?|images?|photos?|pictures?|videos?|clips?|audio|accounts?|pages?|"
          r"handles?|websites?|results?|statements?|quotes?|memos?|notices?|tweets?|graphics?|"
          r"flyers?|screenshots?|lists?|alerts?|announcements?|signatures?|links?|papers?|sheets?|cards?")
_NOT_AFTER_VERB = r"(?<!\bis )(?<!\bare )(?<!\bwas )(?<!\bwere )(?<!\bnot )(?<!\bas )"
# (pattern, replacement); applied after the leading/trailing labels are removed.
_REWRITES = (
    (re.compile(r"\b(?:falsely|wrongly)\s+", re.I), ""),
    (re.compile(r"\b(?:false|fake|fabricated|bogus)\s+news\b", re.I), "claims"),
    (re.compile(rf"\b(?:false|fabricated|bogus)\s+((?:{_NOUNS})\b)", re.I), r"\1"),
    (re.compile(rf"\b(?:fake|doctored|manipulated|forged)\s+((?:\w+\s+){{0,2}}?(?:{_NOUNS})\b)", re.I),
     r"purported \1"),
    # Any other "fake X" / "false X" used as an adjective (not "X is fake"): "purported X" / "X".
    (re.compile(rf"{_NOT_AFTER_VERB}\bfake\s+(?=[A-Za-z0-9])", re.I), "purported "),
    (re.compile(rf"{_NOT_AFTER_VERB}\bfalse\s+(?=[A-Za-z0-9])", re.I), ""),
)
_VERDICT_WORD = re.compile(r"\b(?:true|false|falsely|fake|genuine|authentic|fraud\w*)\b", re.I)


def strip_verdict(text: str) -> str:
    """'False! X' -> 'X'; 'X, misleading' -> 'X'; 'X? No, claim is false' -> 'X?';
    'Photo falsely shared as Y' -> 'Photo shared as Y'; 'Fake INEC letter' -> 'Purported INEC letter'."""
    text = (text or "").strip()
    prev = None
    while prev != text:
        prev = text
        text = _PREFIX.sub("", text).strip()
        m = _SUFFIX.search(text)
        if m and m.start() > 0:
            kept = text[:m.start()].rstrip()
            # Keep a question mark that ended the question before "No, claim is false".
            if text[m.start():].lstrip().startswith("?"):
                kept += "?"
            text = kept
    for pattern, repl in _REWRITES:
        text = pattern.sub(repl, text)
    return text[:1].upper() + text[1:] if text[:1].islower() and prev[:1].isupper() else text


def has_verdict_word(text: str) -> bool:
    return bool(_VERDICT_WORD.search(text or ""))
