"""The published cases shown on the landing page. Source: docs/PROBLEM_STATEMENT.md, one link each.

The text is in i18n/landing/<lang>.json (<key>_shared, <key>_reported). Each says what was shared
and what the named outlet reported, in neutral words: no verdict of our own, no politician and no party
(AGENTS.md rules 1 and 9).
"""
from __future__ import annotations

CASES = [
    {"election": "Osun, Aug 2026", "outlet": "Dubawa", "key": "case1",
     "url": "https://dubawa.org/misleading-video-portraying-osun-voters-confrontation-with-military-officers-recycled/"},
    {"election": "Osun, Aug 2026", "outlet": "CDD", "key": "case2",
     "url": "https://cddfactcheck.org/fact-check-does-video-show-shooting-scene-in-ilesa-east-lga-during-2026-osun-poll/"},
    {"election": "Ekiti, Jun 2026", "outlet": "CDD", "key": "case3",
     "url": "https://cddfactcheck.org/fact-check-voters-show-off-food-items-ahead-of-the-governorship-election-in-ekiti-state/"},
    {"election": "Anambra, Nov 2025", "outlet": "ICIR", "key": "case4",
     "url": "https://www.icirnigeria.org/?p=267311"},
    {"election": "Edo, Sep 2024", "outlet": "TheCable", "key": "case5",
     "url": "https://factcheck.thecable.ng/fact-check-images-alleging-disruption-of-edo-election-are-from-2019-2023-polls"},
]
