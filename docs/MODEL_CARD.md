# Model / System Card: Ẹ̀rí image provenance matcher

## Summary
Ẹ̀rí takes an election image and finds where the same picture appeared before in published Nigerian fact-checks. It reports what it found as evidence for a human reviewer.

| Item | Detail |
|---|---|
| Model type | A classical computer-vision pipeline: perceptual hashes (pHash, dHash), ORB local features, a FLANN LSH descriptor index, and a RANSAC homography. **No trained neural network.** |
| Version | 0.4 prototype (CLI, FastAPI review API, Telegram bot) |
| Date | [fill in: submission date] |
| Authors | Team Ẹ̀rí: Mustopha Hammed (lead), EL Mustapha Abimbola |
| Licence | MIT |
| Code | `eri/matcher/` (`hashing.py`, `features.py`, `archive.py`, `match.py`) |

## Intended use
**Primary users:** fact-checkers and verification editors at Nigerian fact-checking organisations and newsrooms, especially in election-day situation rooms.

**Task:** given a suspicious election image, show the archive items that look like the same picture, with source link, date and the matching signals, so a trained person can judge faster.

**Interfaces:**
- `POST /submit`, `GET /reports/{id}` and `POST /reports/{id}/decision` (`eri/api/main.py`). These need an `X-API-Key` mapped to a reviewer name.
- A Telegram bot (`eri/bot/`) that works in private chats only, for allow-listed users, and accepts photos only.
- A CLI (`python -m eri.cli build|query`).

**Out-of-scope uses (not supported):**
- Saying an item is true, false, fake or genuine.
- Any finding of electoral fraud, or any decision on the validity of votes or results.
- Declaring results.
- Identifying or tracking people, including face recognition.
- Monitoring private groups or private messages.
- Automatic removal, reporting or sanction of any person or content.
- Persuasion, microtargeting, or profiling individuals.
- Use as legal evidence without independent human verification.

## Training and data
No model is trained. The system indexes an **archive** of images from published fact-checks (see `DATASHEET.md`):
- **Size:** 736 images from 636 articles, from 4 outlets: Dubawa, CDD Fact Check, FactCheckHub (ICIR) and RoundCheck.
- **Window:** articles published from 2023-01-01 to 2026-11-27.
- **Source:** all public; the images are copyrighted by their publishers.
- **Languages:** images have no language. Titles and descriptions are mostly English.
- **Real vs synthetic:** the archive is 100% real public images. Evaluation queries are synthetic degradations of archive images, stamped `TEST SAMPLE`.
- **Known gaps:** TheCable Fact Check could not be collected (Cloudflare 403, not worked around). Coverage is skewed to recent state elections and to images fact-checkers chose to cover.

### How the matcher decides (A3 pipeline)
Constants are in `eri/matcher/match.py:23-32` and `eri/matcher/archive.py:28-32`.

1. **Shortlist.** Archives above 100 items (`SHORTLIST_FROM`) are cut to the 30 items (`SHORTLIST`) with the most ORB descriptor votes from a FLANN LSH index over every stored descriptor. The shortlist also keeps the 5 nearest items by pHash/dHash (`HASH_KEEP`) and every item within hash distance 8. Smaller archives are checked in full.
2. **Local features.** ORB features (images normalised so the longest side is at most 800 px), ratio test 0.75, one match per archive keypoint. At least 8 good matches are needed. Then a RANSAC homography with a 5 px threshold, and a plausibility check that rejects:
   - flips (determinant ≤ 0);
   - scale outside 1/16 to 16×;
   - perspective terms above 0.002;
   - axis stretch outside 0.33 to 3×.
3. **Boilerplate suppression** happens at build time. Descriptors seen in at least 5% (and at least 3) of a sample of up to 150 archive images are removed, so outlet logos and banners are not evidence.
4. **Spread check.** The convex hull of the inliers must cover at least 8% of the archive image.
5. **Mirror search.** The query is also tried flipped, and the better result per item is kept.

| Label | Rule |
|---|---|
| `strong` | ≥25 inliers and spread ≥8% |
| `possible` | ≥12 inliers and spread ≥8%, or hash distance ≤8 (the smaller of the pHash and dHash distances) |
| `not_found` | everything else |

**Ranking:** by label, then by inliers, then by lower hash distance. The top 5 are reported.

## Evaluation
Full method and caveats are in `EVALUATION_REPORT.md`. The figures below come from the team's run on the 736-item archive, using a seeded sample of 30 images × 8 degradations (240 queries) and 181 negatives.

| Slice | n | Precision | Recall | F1 | Notes |
|---|---|---|---|---|---|
| All degradations | 240 | [fill in] | recall@1 95%, recall@5 96% | [fill in] | Different item ranked first: 1% |
| jpeg35 / half / crop70 / caption | 30 each | [fill in] | recall@1 100% / 97% / 87% / 97% | [fill in] | |
| screenshot / rotate5 / mirror / whatsapp | 30 each | [fill in] | recall@1 93% / 100% / 100% / 90% | [fill in] | |
| Negatives (not in archive) | 181 | n/a | n/a | n/a | 3 `possible` (hash only); 8 `strong` (47–358 inliers), likely reused photos pending human review. False strong rate up to 4.4% |
| Per language | n/a | n/a | n/a | n/a | Image matching has no language. Caption/claim matching is not built |

**Confidence intervals:** [fill in]. With n = 30 per degradation, each figure could be several points off.

**Baseline (pHash/dHash only):** [fill in].

**Leakage:** the negatives come from 2019–2022, before the archive window. Near-copies of archive items (hash distance ≤4) are excluded automatically; 7 were removed.

## Error analysis
- **Wrong match.** The most likely cause is look-alike scenes: crowds, queues, polling units. On synthetic look-alike scenes, unrelated images reach 12–14 inliers. That falls in the `possible` band, but true matches start at about 37, so these never reach `strong`. A wrong match could discredit genuine footage, which harms witnesses and honest reporters. That is why a human confirms every match.
- **Missed match.** Heavy crops (crop70 recall@1 is 87%), WhatsApp-style copies (90%), heavy edits, collages, large overlays and AI-regenerated images. A missed match could let recycled media pass, which harms the public and fact-checkers. That is why "not found" is worded as "not found in archive of N items".
- **Flat graphics** and plain backgrounds give few features and match less reliably.
- **Fixed in v0.3:** before boilerplate suppression and the spread check, every negative matched something, because of shared outlet logos.

## Fairness and bias
Image matching works the same regardless of language. The archive itself is skewed:
- **Outlets:** 4 outlets, and TheCable is missing.
- **Language:** mostly English article text.
- **Region:** mainly recent state elections, such as Ekiti and Osun 2026.
- **Content type:** screenshots of social posts are over-represented compared with original photos.

Items from places that fact-checkers covered less are less likely to be found.

**Per-language accuracy:** not applicable until caption/claim matching exists. Once it does, it will be reported for each language.

## Uncertainty and abstention
- **No combined score and no probability.** Each signal is shown on its own: inliers, spread, hash distance and whether the match was mirrored.
- **Three labels with fixed thresholds** (table above).
- **Abstention** is the `not_found` label. The report says "Not found in archive of N items. This does not mean the item is new or authentic."
- **Every report** includes the archive size, the archive's last-updated date, the top 5 candidates, and the note "This tool reports evidence. A person decides."
- **Verdicts are stripped.** Outlet verdict labels in titles and descriptions are removed by `eri/wording.py` (`strip_verdict`), once at collection and again in reports.

## Human oversight
- **Reviewers.** Every API call is tied to a named reviewer through `ERI_REVIEWER_KEYS`.
- **Decisions.** A reviewer confirms or rejects a candidate through `POST /reports/{id}/decision`. Each decision is written to `audit_log` with the time, reviewer, report, item, decision and note.
- **No automatic actions.** The tool never posts, reports, takes anything down, or adds to the archive by itself.
- **Not built yet:** confirmed items do not yet join the archive automatically. See `SUBMISSION_CHECKLIST.md`.

## Ethical and legal considerations
- **Nonpartisan.** There are no persuasion, targeting or profiling features.
- **No electoral systems.** INEC and IReV domains are blocked in the collector (`eri/collect/http.py`), including through redirects.
- **Data minimisation (NDPA 2023).** Uploads are deleted after 24 hours (`eri/retention.py`). The bot stores nothing about users.
- **No identification.** There is no face recognition.
- **Copyright.** Archive images stay on team machines and are never redistributed.
- **Misuse risks** (discrediting real incidents, harassment) and their mitigations are in `SAFETY_AND_LIMITATIONS.md`.

## Maintenance
- **During the hackathon:** maintained by Team Ẹ̀rí.
- **Thresholds:** change only with eval numbers.
- **Refresh:** the archive is refreshed by re-running the collector and `eri.cli build`. Thresholds are re-checked with `eval.run_eval`.
- **Contact for issues:** [fill in].
