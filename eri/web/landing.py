"""The published cases and the demo photos shown on the landing page.

Cases. Source: docs/PROBLEM_STATEMENT.md, one link each.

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

# Demo photos, one per slot of SCENES in static/landing.js. The files are in static/img/ (under 200 KB each).
#   src     "" keeps the drawn scene for that slot
#   fx, fy  which part to keep when cropped to 640x420 (0 = left/top, 1 = right/bottom); zoom above 1 crops in further
#   credit, licence, source, licence_url  shown under Questions
# Only photos we took, have written permission for, or that are CC BY / CC BY-SA. Never from data/, never from a
# news agency; no party logos, candidates or voter registers. An empty credit must be filled in before publishing.
_COMMONS = "https://commons.wikimedia.org/wiki/File:"
_BY_SA = {"licence": "CC BY-SA 4.0", "licence_url": "https://creativecommons.org/licenses/by-sa/4.0/"}
PHOTOS = {
    "S-01": {"src": "voters-queue.jpg", "fx": .5, "fy": .5, "credit": "Jeremy Weate",
             "source": _COMMONS + "Kubwa_Voting.jpg",
             "licence": "CC BY 2.0", "licence_url": "https://creativecommons.org/licenses/by/2.0/"},
    "S-02": {"src": "polling-unit.jpg", "fx": .7, "fy": 1, "zoom": 1.15, "credit": "Ibukun Emiola",
             "source": _COMMONS + "Area_shot_of_polling_units.jpg", **_BY_SA},
    "S-03": {"src": "crowd-flags.jpg", "fx": .5, "fy": .2, "zoom": 1.15, "credit": "Asokeretope",
             "source": _COMMONS + "Series_of_images_shot_at_Abeokuta_EndSARS_Brutality_protest_in_Africa_Nigeria_"
                                  "3_10_46_001000_PM.jpeg",
             "licence": "CC BY 4.0", "licence_url": "https://creativecommons.org/licenses/by/4.0/"},
    "S-04": {"src": "ballot-box.jpg", "fx": .8, "fy": .5, "zoom": 1.6, "credit": "Yemi festus",
             "source": _COMMONS + "2023_Elections_in_Nigeria_06.jpg", **_BY_SA},
    "S-05": {"src": "voting-booth.jpg", "fx": .15, "fy": .65, "zoom": 1.5, "credit": "Yemi festus",
             "source": _COMMONS + "2023_Elections_in_Nigeria_26.jpg", **_BY_SA},
    "S-06": {"src": "three-boxes.jpg", "fx": 1, "fy": .4, "zoom": 1.15, "credit": "Yemi festus",
             "source": _COMMONS + "2023_Elections_in_Nigeria_15.jpg", **_BY_SA},
}


def demo_photos() -> dict[str, dict]:
    """What landing.js needs to draw each slot."""
    return {k: {"src": f"/app/static/img/{p['src']}" if p["src"] else "", "fx": p["fx"], "fy": p["fy"],
                "zoom": p.get("zoom", 1)} for k, p in PHOTOS.items()}
