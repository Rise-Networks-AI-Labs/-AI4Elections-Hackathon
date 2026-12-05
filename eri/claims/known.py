"""The known-claims index: the organisers' synthetic claims, grouped into claim families.

`known_claims.csv` holds the 207 distinct texts of the organisers' `misinformation_claims_synthetic.jsonl`
(CC BY 4.0, fully fictional). Each text belongs to one family: one claim told with a different place name.
The organisers' true/false/misleading/unverifiable column was dropped at import, so it cannot reach any
output (AGENTS.md rule 1).

Optional column `fact_check_url`: the published fact-check for that claim. Empty for the synthetic claims; in
production each family would link to the outlet's published fact-check, shown as "Fact-check: <url>".
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

KNOWN_CSV = Path(__file__).resolve().parent / "known_claims.csv"

SOURCE = {
    "name": "Organisers' synthetic claims (AI4Elections Hackathon 2026), fictional",
    "file": "data/synthetic/misinformation_claims_synthetic.jsonl",
    "repo": "https://github.com/Rise-Networks-AI-Labs/-AI4Elections-Hackathon",
    "commit": "899344b49a3b2bc98f45f4988c5ecad3a2c2ae33",
    "updated_at": "2026-09-29",       # date of that commit: the set's last update
    "imported_at": "2026-12-03",
    "licence": "CC BY 4.0",
}


@dataclass(frozen=True)
class KnownClaim:
    claim_id: str
    family_id: str
    text: str
    fact_check_url: str = ""


def load_known(path: Path = KNOWN_CSV) -> list[KnownClaim]:
    with Path(path).open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if rows and "label" in rows[0]:
        raise ValueError("known claims must not carry the organisers' labels")
    return [KnownClaim(r["claim_id"], r["family_id"], r["text"], (r.get("fact_check_url") or "").strip())
            for r in rows]
