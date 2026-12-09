"""Answer cards: the only source of answer text in Verity."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from engine import LANGS

KINDS = ("answer", "cant_confirm", "not_our_area")
STATUSES = ("draft", "checked", "reviewed", "live")
ID_RE = re.compile(r"^C-\d{3}$")
CANT_CONFIRM = "C-000"
NOT_OUR_AREA = "C-001"


class CardError(Exception):
    """The cards file is missing or invalid."""


@dataclass(frozen=True)
class LangEntry:
    question: str
    paraphrases: tuple[str, ...]
    answer: str
    status: str
    reviewer: str | None = None
    audio: str | None = None

    @property
    def texts(self) -> tuple[str, ...]:
        return (self.question, *self.paraphrases)


@dataclass(frozen=True)
class Card:
    card_id: str
    faq_id: str | None
    topic: str | None
    kind: str
    source: dict
    checked_on: str | None
    langs: dict[str, LangEntry] = field(default_factory=dict)


def parse_cards(items: list) -> list[Card]:
    if not isinstance(items, list):
        raise CardError("The cards file must hold a JSON list of cards.")
    cards: list[Card] = []
    seen: set[str] = set()
    for item in items:
        cid = item.get("card_id", "") if isinstance(item, dict) else ""
        if not ID_RE.match(str(cid)):
            raise CardError(f"Bad card ID: {cid!r}")
        if cid in seen:
            raise CardError(f"Card {cid} appears more than once")
        seen.add(cid)
        kind = item.get("kind")
        if kind not in KINDS:
            raise CardError(f"Card {cid}: unknown kind {kind!r}")
        source = item.get("source") or {}
        if kind == "answer" and not (source.get("title") and source.get("section")):
            raise CardError(f"Card {cid}: answer cards need source.title and source.section")
        langs: dict[str, LangEntry] = {}
        for lang, entry in (item.get("langs") or {}).items():
            if lang not in LANGS:
                raise CardError(f"Card {cid}: unknown language {lang!r}")
            status = entry.get("status")
            if status not in STATUSES:
                raise CardError(f"Card {cid}/{lang}: unknown status {status!r}")
            langs[lang] = LangEntry(
                question=entry.get("question") or "",
                paraphrases=tuple(entry.get("paraphrases") or ()),
                answer=entry.get("answer") or "",
                status=status,
                reviewer=entry.get("reviewer"),
                audio=entry.get("audio"),
            )
        cards.append(
            Card(
                card_id=cid,
                faq_id=item.get("faq_id"),
                topic=item.get("topic"),
                kind=kind,
                source={"title": source.get("title") or "", "url": source.get("url") or "", "section": source.get("section") or ""},
                checked_on=item.get("checked_on"),
                langs=langs,
            )
        )
    for required in (CANT_CONFIRM, NOT_OUR_AREA):
        if required not in seen:
            raise CardError(f"Card {required} is missing; the engine needs it to refuse safely.")
    return cards


def load_cards(path: str | Path) -> list[Card]:
    p = Path(path)
    if not p.is_file():
        raise CardError(
            f"Cards file {p} not found. Run `make export` (or `make export-dev` for the dummy cards) first."
        )
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CardError(f"Cards file {p} is not valid JSON: {exc}") from exc
    return parse_cards(data)


class CardStore:
    """Cards plus the rule for which entries may be shown to users."""

    def __init__(self, cards: list[Card], include_drafts: bool = False):
        self.cards = {c.card_id: c for c in cards}
        self.include_drafts = include_drafts

    @classmethod
    def from_file(cls, path: str | Path, include_drafts: bool = False) -> "CardStore":
        return cls(load_cards(path), include_drafts=include_drafts)

    def card(self, card_id: str) -> Card | None:
        return self.cards.get(card_id)

    def _entry_usable(self, entry: LangEntry | None) -> bool:
        return bool(entry and entry.answer.strip() and (entry.status == "live" or self.include_drafts))

    def usable(self, card_id: str, lang: str) -> bool:
        card = self.cards.get(card_id)
        return bool(card) and self._entry_usable(card.langs.get(lang))

    def usable_entries(self, lang: str) -> list[tuple[Card, LangEntry]]:
        return [
            (self.cards[cid], self.cards[cid].langs[lang])
            for cid in sorted(self.cards)
            if self.usable(cid, lang)
        ]

    def entry_for(self, card_id: str, lang: str) -> tuple[str, LangEntry] | None:
        """The usable entry for `lang`, falling back to English. Returns (lang_used, entry)."""
        for candidate in (lang, "en"):
            if self.usable(card_id, candidate):
                return candidate, self.cards[card_id].langs[candidate]
        return None

    def languages(self) -> list[str]:
        return [
            lang
            for lang in LANGS
            if any(card.kind == "answer" for card, _ in self.usable_entries(lang))
        ]

    def live_count(self) -> int:
        """Number of cards with at least one usable entry."""
        return sum(1 for cid in self.cards if any(self.usable(cid, lang) for lang in LANGS))

    def check_ready(self) -> None:
        for required in (CANT_CONFIRM, NOT_OUR_AREA):
            if not self.usable(required, "en"):
                raise CardError(
                    f"Card {required} has no usable English entry (needs an answer and status live, "
                    "or INCLUDE_DRAFTS=true)."
                )
