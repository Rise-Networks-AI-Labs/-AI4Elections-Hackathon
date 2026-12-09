"""Suggest a THRESHOLD from off-topic questions, then check it on held-out paraphrases.

Usage:
    python scripts/choose_threshold.py --cards data/cards/cards.json \
        --offtopic tests/dev_offtopic.csv [--variants data/spelling_variants.csv] [--include-drafts] \
        [--matcher tfidf|embed]

--matcher defaults to MATCHER from .env. Scores from different matchers sit on
different scales, so re-run this whenever MATCHER changes.

The suggested THRESHOLD is the highest score any off-topic question gets
against an *answer* card, plus 0.01. Matches to C-001 are refusals anyway, so
they don't count.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.cards import NOT_OUR_AREA, CardStore  # noqa: E402
from engine.config import MATCHERS, ConfigError, Settings  # noqa: E402
from engine.match import Matcher, build_matcher  # noqa: E402
from engine.normalize import load_variants, normalize  # noqa: E402


def suggest_threshold(store: CardStore, matcher: Matcher, offtopic: list[dict]) -> tuple[float, list]:
    scored = []
    for row in offtopic:
        m = matcher.best(row["text"])
        if m is None:
            continue
        kind = store.card(m.card_id).kind
        scored.append((row["text"], m, kind))
    answer_scores = [m.score for _, m, kind in scored if kind == "answer"]
    top = max(answer_scores) if answer_scores else 0.0
    return round(top + 0.01, 3), scored


def held_out(store: CardStore, variants: dict, threshold: float, kind: str = "tfidf"):
    """Hold out each paraphrase in turn and see what it gets matched to."""
    results = {"right": 0, "wrong": 0, "refused": 0}
    misses = []
    for lang in store.languages():
        for card, entry in store.usable_entries(lang):
            if card.kind == "cant_confirm":
                continue
            for para in entry.paraphrases:
                key = (card.card_id, lang, normalize(para, variants))
                matcher = build_matcher(kind, store, variants=variants, exclude={key})
                m = matcher.best(para)
                if m is None or m.score < threshold:
                    outcome, got = "refused", "C-000"
                elif m.card_id == card.card_id:
                    outcome, got = "right", m.card_id
                elif m.card_id == NOT_OUR_AREA:
                    outcome, got = "refused", m.card_id
                else:
                    outcome, got = "wrong", m.card_id
                results[outcome] += 1
                if outcome != "right":
                    misses.append((outcome, card.card_id, lang, para, got, m.score if m else 0.0))
    return results, misses


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Suggest a THRESHOLD for the matcher.")
    parser.add_argument("--cards", default="data/cards/cards.json")
    parser.add_argument("--offtopic", default="tests/dev_offtopic.csv")
    parser.add_argument("--variants", default="data/spelling_variants.csv")
    parser.add_argument("--include-drafts", action="store_true")
    parser.add_argument("--matcher", choices=MATCHERS, help="default: MATCHER from .env")
    args = parser.parse_args(argv)
    matcher_kind = args.matcher or Settings.from_env().matcher
    print(f"Matcher: {matcher_kind}")

    store = CardStore.from_file(args.cards, include_drafts=args.include_drafts)
    variants = load_variants(args.variants)
    try:
        matcher = build_matcher(matcher_kind, store, variants=variants)
    except ConfigError as exc:
        print(exc)
        return 1
    if not matcher.languages:
        print("No usable cards to match against. Export live cards (or pass --include-drafts).")
        return 1
    with open(args.offtopic, newline="", encoding="utf-8") as fh:
        offtopic = list(csv.DictReader(fh))

    threshold, scored = suggest_threshold(store, matcher, offtopic)
    print(f"Off-topic questions: {len(scored)}")
    for text, m, kind in sorted(scored, key=lambda s: -s[1].score)[:10]:
        print(f"  {m.score:.3f}  {m.card_id} ({kind}, {m.lang})  {text}")

    results, misses = held_out(store, variants, threshold, matcher_kind)
    total = sum(results.values())
    print(f"\nHeld-out paraphrases at THRESHOLD={threshold}: {total}")
    for k in ("right", "wrong", "refused"):
        print(f"  {k}: {results[k]}")
    if misses:
        print("Misses (up to 10):")
        for outcome, cid, lang, para, got, score in misses[:10]:
            print(f"  {outcome:7s} {cid}/{lang} -> {got} ({score:.3f})  {para}")
    print(f"\nSuggested: THRESHOLD={threshold}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
