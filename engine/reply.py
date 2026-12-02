"""Turn a match into a reply. The text is always a card's stored answer or a fixed system line."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from engine.cards import CANT_CONFIRM, NOT_OUR_AREA, Card, CardStore, LangEntry
from engine.match import Match
from engine.system_lines import line

TYPES = ("answer", "rumour", "cant_confirm", "not_our_area", "language_check", "info", "error")


@dataclass
class Reply:
    type: str
    card_id: str | None
    lang: str
    text: str
    source: dict | None = None
    audio_url: str | None = None
    audio_path: str | None = None  # server-side only, never sent to clients
    score: float | None = None
    refused: bool = False

    def public(self) -> dict:
        data = asdict(self)
        data.pop("audio_path")
        return data


def audio_path_for(card_id: str, lang: str, entry: LangEntry | None, audio_dir: str | Path) -> Path | None:
    """The clip for this card and language, if it exists on disk."""
    candidates = []
    if entry is not None and entry.audio:
        candidates.append(Path(entry.audio))
    candidates.append(Path(audio_dir) / f"{card_id}.{lang}.ogg")
    for p in candidates:
        if p.is_file():
            return p
    return None


def source_line(source: dict, lang: str = "en") -> str:
    title = (source.get("title") or "").strip()
    section = (source.get("section") or "").strip()
    label = line("source_label", lang)
    if section and section.lower() != "n/a":
        return f"{label} {title}, {section}."
    return f"{label} {title}."


def card_reply(
    card: Card,
    lang: str,
    entry: LangEntry,
    rtype: str,
    audio_dir: str | Path,
    score: float | None = None,
) -> Reply:
    refused = rtype in ("cant_confirm", "not_our_area")
    text = entry.answer.strip()
    source = None
    if rtype in ("answer", "rumour"):
        source = dict(card.source)
        text = f"{text} {source_line(card.source, lang)}"
        if rtype == "rumour":
            text = f"{line('rumour_prefix', lang)} {text}"
    clip = audio_path_for(card.card_id, lang, entry, audio_dir)
    return Reply(
        type=rtype,
        card_id=card.card_id,
        lang=lang,
        text=text,
        source=source,
        audio_url=f"/v1/audio/{card.card_id}/{lang}" if clip else None,
        audio_path=str(clip) if clip else None,
        score=None if score is None else round(float(score), 4),
        refused=refused,
    )


def system_reply(key: str, lang: str = "en", rtype: str = "info", refused: bool = True, **fmt) -> Reply:
    return Reply(type=rtype, card_id=None, lang=lang, text=line(key, lang, **fmt), refused=refused)


def decide(
    match: Match | None,
    store: CardStore,
    lang: str | None,
    forwarded: bool,
    threshold: float,
    audio_dir: str | Path,
) -> Reply:
    want = lang or (match.lang if match else "en")
    if match is None or match.score < threshold:
        card_id, rtype = CANT_CONFIRM, "cant_confirm"
    elif match.card_id == NOT_OUR_AREA:
        card_id, rtype = NOT_OUR_AREA, "not_our_area"
    else:
        card_id, rtype = match.card_id, ("rumour" if forwarded else "answer")
    found = store.entry_for(card_id, want)
    if found is None:
        if card_id == CANT_CONFIRM:
            # check_ready() guarantees this never happens in a running service.
            return system_reply("internal", want, rtype="error")
        found = store.entry_for(CANT_CONFIRM, want)
        card_id, rtype = CANT_CONFIRM, "cant_confirm"
    used_lang, entry = found
    return card_reply(store.card(card_id), used_lang, entry, rtype, audio_dir, score=match.score if match else None)


def render(reply: Reply, channel: str) -> dict:
    """Shape a reply for a channel."""
    if channel == "whatsapp":
        return {"text": reply.text, "audio_path": reply.audio_path}
    if channel == "instagram":
        return {"text": reply.text}
    if channel == "phone":
        return {"audio_path": reply.audio_path, "fallback_text": reply.text}
    return reply.public()
