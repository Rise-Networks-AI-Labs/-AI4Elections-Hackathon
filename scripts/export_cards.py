"""Export the shared card spreadsheet (CSV) to the JSON the engine loads.

Usage:
    python scripts/export_cards.py --in data/cards/cards.csv --out data/cards/cards.json [--include-drafts]

Nothing is written if any row has an error.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine import LANGS  # noqa: E402

COLUMNS = [
    "card_id", "faq_id", "topic", "lang", "question", "paraphrases", "answer",
    "source_title", "source_url", "source_section", "checked_on", "status",
    "reviewer", "audio_file",
]
STATUSES = ("draft", "checked", "reviewed", "live")
TOPICS = (
    "registration", "pvc", "voting_day", "accessibility", "results",
    "security", "misinformation", "observers", "system",
)
CARD_LEVEL = ("faq_id", "topic", "source_title", "source_url", "source_section", "checked_on")
ID_RE = re.compile(r"^C-\d{3}$")
WORD_LIMIT = 60
WORD_WARN = 40


def kind_for(card_id: str) -> str:
    if card_id == "C-000":
        return "cant_confirm"
    if card_id == "C-001":
        return "not_our_area"
    return "answer"


def _valid_date(value: str) -> bool:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def build_cards(rows, include_drafts: bool = False):
    """Validate spreadsheet rows (dicts keyed by COLUMNS) and build card dicts.

    Returns (cards, report); report has lists "errors", "warnings" and "skipped".
    """
    errors: list[str] = []
    warnings: list[str] = []
    skipped: list[str] = []
    seen: set[tuple[str, str]] = set()
    first_card_fields: dict[str, tuple[int, dict]] = {}
    cards: dict[str, dict] = {}

    for index, raw in enumerate(rows):
        n = index + 2  # the header is row 1
        row = {c: (raw.get(c) or "").strip() for c in COLUMNS}
        cid, lang = row["card_id"], row["lang"]
        where = f"row {n} ({cid or '?'}/{lang or '?'})"
        row_errors: list[str] = []

        def err(problem: str) -> None:
            row_errors.append(f"{where}: {problem}")

        status = row["status"] or "draft"
        if not ID_RE.match(cid):
            err(f"card_id {cid!r} must look like C-123")
        if lang not in LANGS:
            err(f"lang {lang!r} must be one of {', '.join(LANGS)}")
        if status not in STATUSES:
            err(f"status {status!r} must be one of {', '.join(STATUSES)}")
        if (cid, lang) in seen:
            err("this card_id and lang pair appears more than once")
        seen.add((cid, lang))
        if not row["question"] and cid != "C-000":
            err("question is required")
        if row["topic"] and row["topic"] not in TOPICS:
            err(f"topic {row['topic']!r} must be one of {', '.join(TOPICS)}")
        if row["checked_on"] and not _valid_date(row["checked_on"]):
            err(f"checked_on {row['checked_on']!r} must be a date like 2026-12-02")

        card_fields = {k: row[k] for k in CARD_LEVEL}
        if cid in first_card_fields:
            first_n, first = first_card_fields[cid]
            for k in CARD_LEVEL:
                if card_fields[k] != first[k]:
                    err(f"{k} {card_fields[k]!r} differs from row {first_n} ({first[k]!r}); card-level fields must match")
        else:
            first_card_fields[cid] = (n, card_fields)

        if status == "draft" and not include_drafts:
            skipped.append(f"{where}: draft")
            errors.extend(row_errors)
            continue
        if status == "draft" and not row["answer"]:
            warnings.append(f"{where}: draft with an empty answer, skipped")
            skipped.append(f"{where}: draft with an empty answer")
            errors.extend(row_errors)
            continue

        kind = kind_for(cid)
        answer = row["answer"]
        if not answer:
            err(f"status is {status} but the answer is empty")
        if kind == "answer" and not (row["source_title"] and row["source_section"]):
            err("answer cards need source_title and source_section")
        words = len(answer.split())
        if words > WORD_LIMIT:
            err(f"answer has {words} words; the limit is {WORD_LIMIT}")
        elif words > WORD_WARN:
            warnings.append(f"{where}: answer has {words} words; aim for {WORD_WARN} or fewer")
        if lang != "en" and status in ("reviewed", "live") and not row["reviewer"]:
            err(f"a {status} non-English entry needs a reviewer")

        errors.extend(row_errors)
        if row_errors:
            continue

        card = cards.setdefault(
            cid,
            {
                "card_id": cid,
                "faq_id": row["faq_id"] or None,
                "topic": row["topic"] or None,
                "kind": kind,
                "source": {
                    "title": row["source_title"],
                    "url": row["source_url"],
                    "section": row["source_section"],
                },
                "checked_on": row["checked_on"] or None,
                "langs": {},
            },
        )
        card["langs"][lang] = {
            "question": row["question"],
            "paraphrases": [p.strip() for p in row["paraphrases"].split("|") if p.strip()],
            "answer": answer,
            "status": status,
            "reviewer": row["reviewer"] or None,
            "audio": row["audio_file"] or f"audio/{cid}.{lang}.ogg",
        }

    result = [cards[k] for k in sorted(cards)]
    return result, {"errors": errors, "warnings": warnings, "skipped": skipped}


def summarise(cards) -> list[str]:
    counts: dict[str, Counter] = defaultdict(Counter)
    for card in cards:
        for lang, entry in card["langs"].items():
            counts[lang][entry["status"]] += 1
    lines = [f"Exported {len(cards)} cards."]
    for lang in LANGS:
        if counts[lang]:
            parts = ", ".join(f"{counts[lang][s]} {s}" for s in STATUSES if counts[lang][s])
            lines.append(f"  {lang}: {parts}")
    ids = {c["card_id"] for c in cards}
    for cid, what in (("C-000", "the \"can't confirm\" card"), ("C-001", "the partisan-question card")):
        if cid not in ids:
            lines.append(f"WARNING: {cid} ({what}) was not exported; the engine will not start without it.")
    return lines


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--in", dest="inp", default="data/cards/cards.csv")
    parser.add_argument("--out", default="data/cards/cards.json")
    parser.add_argument("--include-drafts", action="store_true")
    args = parser.parse_args(argv)

    with open(args.inp, newline="", encoding="utf-8-sig") as fh:
        reader = csv.reader(fh)
        header = next(reader, [])
        if header != COLUMNS:
            print("The header does not match the expected columns.")
            print("Expected: " + ",".join(COLUMNS))
            print("Found:    " + ",".join(header))
            return 1
        rows = [dict(zip(COLUMNS, r + [""] * (len(COLUMNS) - len(r)))) for r in reader if any(c.strip() for c in r)]

    cards, report = build_cards(rows, include_drafts=args.include_drafts)
    for w in report["warnings"]:
        print(f"warning: {w}")
    if report["errors"]:
        print(f"{len(report['errors'])} error(s); nothing written:")
        for e in report["errors"]:
            print(f"  {e}")
        return 1

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(cards, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for line in summarise(cards):
        print(line)
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
