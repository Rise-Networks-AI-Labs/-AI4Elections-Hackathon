# Model / System Card: Ẹ̀rí image matcher

> Organisers' template: `docs/05_templates/MODEL_CARD.md` in
> [Rise-Networks-AI-Labs/-AI4Elections-Hackathon](https://github.com/Rise-Networks-AI-Labs/-AI4Elections-Hackathon).
> Carried over from `docs/model_card_v0.1.docx` (Part A). Items in `[fill in]` need measured numbers or a
> team decision before submission on 13 December 2026. Do not claim anything here that is not in the build.

## Summary

| Item | Detail |
|---|---|
| What it does | Given a suspicious election image, finds where the same picture appeared before in an archive of published Nigerian fact-checks, and shows the source, date and matching signals for a human to judge. Given a text (a caption, a forwarded message, a typed claim, in English or Nigerian Pidgin), shows which known claims it most resembles, or that it found no close match |
| Track and problem statement | Track 1, AI and Trustworthy Electoral Information. 1B (claim matching), extended from text to images and video, following 1D's principle of guiding verification "rather than issuing a fake/real verdict" |
| Type | Image matching: classical computer vision, no neural network. Claim matching: character n-gram TF-IDF plus a pretrained multilingual sentence-embedding model, used as published (no training or fine-tuning by the team) |
| Components | pHash and dHash; an LSH index of ORB descriptors that shortlists candidates in large archives; ORB local features; brute-force matching with a ratio test; RANSAC homography and a plausibility check; suppression of features shared across many archive images; a spread check; a search of the mirrored image. Claim matching (`eri/claims/`): character 3–5-gram TF-IDF (wording similarity) and `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` run locally through ONNX Runtime (meaning similarity), against 207 known claim texts in 16 claim families |
| Interfaces | FastAPI service with per-reviewer keys (`POST /submit` for images, `POST /claims/match` for text); Telegram bot (private chats, allow-listed reviewers, replies in English or Nigerian Pidgin by the reviewer's choice): a photo runs image matching, a text message runs claim matching, a photo with a caption runs both; Confirm and Reject buttons record the submitting reviewer's decision; web review screen at `/app` (sign-in with a reviewer key, or as a guest on the sample archive only; side-by-side evidence with numbered matched points, decisions by the submitting reviewer only, reports list, English or Pidgin); public landing page at `/` whose demo is a separate, simplified matcher in the visitor's browser, not this model |
| Planned components | Video keyframe matching; an EC8A comparator on synthetic sheets only |
| Version and date | 0.4 prototype, `[fill in: version and date at submission]` |
| Authors | Team Ẹ̀rí. Lead: Mustopha Hammed. Second member: Ogundokun EL Mustapha Abimbola `[fill in: confirm organiser approval]` |
| Licence | Code MIT (`LICENSE`); documentation CC BY 4.0 |
| Contact | `[fill in: team contact email agreed for the public repo]` |

## Intended use

**Primary users:** fact-checkers and verification editors at Nigerian fact-checking organisations and newsrooms,
especially in election-day situation rooms.

**Intended task:** given a suspicious election image (later a video), show where similar media appeared before,
with the source link, date and a side-by-side view, so a trained person can judge it faster.

**Accepted images:** JPEG, PNG and WebP up to 15 MB; at most 64 megapixels for JPEG and 25 for PNG and WebP. JPEGs
over 16 megapixels are opened at half size to save memory. Every image is then reduced to at most 800 px on its longest
side before matching.

**Out-of-scope uses (not supported):**

- Declaring that an item is true, false, fake or genuine.
- Any finding of electoral fraud, or any decision about the validity of votes or results.
- Identifying or tracking people, including face recognition.
- Monitoring private groups or private messages.
- Automatic removal, reporting, labelling or sanction of any person or content.
- Use as legal evidence without independent human verification.
- Any partisan, persuasion, profiling or microtargeting use.

## Training and data

There is no model training. The image matcher compares a query with an **archive** built from published
fact-checks. The claim matcher compares a text with a set of **known claims** using a pretrained embedding
model as published. See [DATASHEET.md](DATASHEET.md).

| Dataset | Size | Languages | Collection | Licence | Use |
|---|---|---|---|---|---|
| Fact-check image archive | 736 images from 636 articles, 4 outlets, published 1 Jan 2023 to 27 Nov 2026 | Image content has no language; titles mostly English | Public WordPress REST APIs of Dubawa, CDD Fact Check, FactCheckHub (ICIR), RoundCheck | Images copyrighted by publishers; not redistributed | The searchable archive |
| Sample archive | 24 photos from Wikimedia Commons | Titles in English | Chosen by hand, `eri/demo` | CC BY, CC BY-SA, CC0; in the repository with credits | Trying the tool; no reported result uses it |
| Negatives | 181 images from the same outlets, 2019 to 2022 | As above | Same collector, earlier window; 7 near-copies of archive items removed | As above | False-match measurement |
| Degraded test copies | 8 per sampled archive image | n/a | Generated by `eval/degrade.py`, stamped TEST SAMPLE | Team-generated, never shared | Recall measurement |
| Organisers' synthetic pack | 300 claims (207 distinct texts), 900 polling-unit results | All 300 claim texts are English, including the 105 marked `pcm` | Organisers' repo, `data/synthetic/`, commit `899344b` | CC BY 4.0 | The known claims for claim matching (`eri/claims/known_claims.csv`, grouped into 16 families; the organisers' true/false labels dropped at import). EC8A: dropped for the submission |
| Claim evaluation set | 16 families × 9 rewordings (144) + 30 unseen claims | en, pcm (Nigerian Pidgin), mixed English–Pidgin | Written by the team with AI assistance (`eval/claims/`); typos made by a seeded rule script | CC BY 4.0, fully fictional | Tuning (8 families) and testing (8 families) of claim matching |
| Sentence-embedding model | `paraphrase-multilingual-MiniLM-L12-v2`, revision `e8f8c21` | 50+ languages in its training; Nigerian Pidgin not among them | Downloaded once from Hugging Face, run offline | Apache-2.0 | Meaning similarity, used as published |

**Synthetic vs real:** the archive and negatives are real published media. All test queries are synthetic
degradations of real images. Claim matching uses only synthetic, fictional text: the organisers' claims as the
known set and the team's rewordings as queries.

**Known gaps:** only content fact-checkers chose to cover; a few states and outlets; mostly English; TheCable
Fact Check could not be collected (Cloudflare challenge, not worked around).

## Evaluation

Test set: a seeded random sample of 30 archive images, each passed through the 8 degradations (240 queries),
plus 181 negatives. The query must find its own original. Same-article copies and the same photo published by
two outlets are kept out of the negatives, because matching them is correct.

| Slice (degradation) | n | Precision | Recall@1 | F1 | Notes |
|---|---|---|---|---|---|
| JPEG quality 35 | 30 | `[fill in]` | 100% (89–100%) | `[fill in]` | |
| Half size | 30 | `[fill in]` | 97% (83–99%) | `[fill in]` | |
| 70% centre crop | 30 | `[fill in]` | 87% (70–95%) | `[fill in]` | Weakest slice |
| Caption bar | 30 | `[fill in]` | 97% (83–99%) | `[fill in]` | |
| Phone screenshot frame | 30 | `[fill in]` | 93% (79–98%) | `[fill in]` | |
| 5° rotation | 30 | `[fill in]` | 100% (89–100%) | `[fill in]` | |
| Mirror | 30 | `[fill in]` | 100% (89–100%) | `[fill in]` | |
| WhatsApp-style (crop, caption, shrink, JPEG) | 30 | `[fill in]` | 90% (74–97%) | `[fill in]` | Closest to real re-shares |
| **All** | 240 | `[fill in]` | 95% (92–97%) (recall@5 96%) | `[fill in]` | Wrong match 1%; 0.73 s average query |

| Negatives | n | Result |
|---|---|---|
| Fact-check images 2019–2022, not in the archive | 181 | After human review, 7 strong matches were the same photo reused (correct, removed). On the remaining 174: false strong 0.6% (1, 95% CI 0.1–3.2%); false match 2.3% (4, 0.9–5.8%) |

**Language slices (claim matching).** Image matching has no language. Claim matching is tested on the 8 test
families only (the other 8 chose the weight and thresholds), with 15 unseen claims that should get `not_found`.
Command: `python -m eval.run_claims_eval`. main = meaning + wording; baseline = wording (character TF-IDF) only.

| Slice | n | Precision (main) | Recall@1 (main) | F1 (main) | Abstention (main) | Recall@1 (baseline) |
|---|---|---|---|---|---|---|
| English (`en`) | 48 | 98% (89–100%) | 96% (86–99%) | 0.97 | 2% | 83% (70–91%) |
| Nigerian Pidgin (`pcm`) | 16 | 93% (70–99%) | 88% (64–96%) | 0.90 | 6% | 75% (50–90%) |
| English–Pidgin mixed | 8 | 100% (68–100%) | 100% (68–100%) | 1.00 | 0% | 100% (68–100%) |
| Typos | 16 | 100% (80–100%) | 94% (72–99%) | 0.97 | 6% | 75% (50–90%) |
| **All** | 72 | 97% (90–99%) | 94% (87–98%) | 0.96 | 3% | 83% (73–90%) |
| Unseen claims (should be `not_found`) | 15 | false match 7% (1–30%), false strong 0% | | | 93% | false match 7% (1–30%) |

No test query got a wrong `strong`. The one unseen claim matched was in Pidgin (`possible`; Pidgin unseen false
match 20%, 1 of 5). Run of 4 Dec 2026, seed 0. The Pidgin and mixed rewordings were drafted with AI assistance
and reviewed by Ogundokun EL Mustapha Abimbola (Team Ẹ̀rí) on 4 Dec 2026; 4 of 58 were corrected. With 8–16 queries per language slice, each interval spans tens of
points.

**Baseline:** pHash/dHash only, same 240 queries and 181 negatives: recall@1 33% (27–39%), recall@5 33%, false
match 1.1% (0–4%) before review. It finds none of the 70% crops, screenshots or WhatsApp-style copies (0%).

**Confidence intervals:** Wilson 95% intervals, shown in the table. With n = 30 per slice, an interval can span
25 points (70% crop: 70–95%).

**Leakage checks:** negatives come from an earlier date window; near-copies of archive items (hash distance ≤ 4)
are removed from the negatives automatically.

## Error analysis

| Failure mode | Example | Consequence | Who bears it |
|---|---|---|---|
| Missed match after heavy cropping | 70% crop recall@1 is 87% | Recycled media looks new and passes | The public; fact-checkers lose time |
| Wrong item ranked first | 1% of queries | Genuine footage could be wrongly tied to an old event | Witnesses, communities, honest reporters |
| Look-alike scenes | Crowds, queues and polling units resemble each other | Possible matches between unrelated photos | Same as above; mitigated by the reviewer |
| Flat graphics | Diagrams, plain backgrounds | Few local features, weaker matching | Fact-checkers |
| Not tested | Heavy edits, collages, large overlays, AI-regenerated images | Unknown; likely missed | The public |

Human review of the negatives (team, 2 Dec 2026): 7 of the 8 `strong` were the same photo reused years later
(correct matches, removed); 1 `strong` was wrong, from a shared element such as a logo or header; the 3
`possible` were wrong, on hash distance alone with 0 matched points. Details in `docs/EVALUATION_REPORT.md`
section 8. The failures are described in text, without screenshots: they are real published images, and test
copies are never published.

## Fairness and bias

- **Language:** image matching has no language. The archive's titles and coverage are mostly English. Claim
  matching is measured in English, Nigerian Pidgin and mixed English–Pidgin only, on synthetic text. The
  embedding model was not trained on Pidgin; Hausa, Yoruba and Igbo are not tested and not claimed.
- **Geography:** strongest coverage of recent off-cycle elections (Ekiti 2026, Osun 2026, Anambra 2025, Edo and
  Ondo 2024). Regions with fewer fact-checks are under-represented, so their media is more often "not found".
- **Content type:** screenshots of social posts are over-represented compared with original photographs.
- `[fill in: disparities measured by election and by outlet]`

## Uncertainty and abstention

- Three labels only: `strong`, `possible`, `not_found`. No combined score.
- Each signal is shown separately: geometric inliers, spread, hash distance. Each candidate also lists its
  matched point pairs (fractions of the submitted and the archive image), so a reviewer can see where the
  two pictures agree rather than only how many points do.
- `strong`: at least 25 inliers and spread of at least 8%. `possible`: at least 12 inliers and spread of at
  least 8%, or hash distance 8 or less. Everything else: `not_found`.
- `possible` exists so that uncertain cases go to a person instead of being forced into a yes or no.
- "Not found" always reads "not found in archive of N items" and never implies the item is new or authentic.
- **Claim matching** uses the same three labels. Each candidate shows two signals separately: meaning
  similarity (sentence embeddings) and wording similarity (character TF-IDF). The label comes from
  `weight × meaning + (1 − weight) × wording` against two thresholds (`strong`, `possible`), chosen on the
  tuning families only and recorded in `eri/claims/thresholds.json`: weight 0.4, strong 0.733, possible 0.46; wording-only fallback:
  strong 0.73, possible 0.486 (tuned 4 Dec 2026 on the reviewed set, seed 0). `strong` is set just above the highest score any wrong family or unseen claim reached
  on the tuning split. Without the embedding model, the matcher runs wording-only with its own thresholds and
  the report says so. Not found reads "No close match among N known claims" and never implies a claim is new
  or accurate. The organisers' true/false/misleading/unverifiable labels are not loaded, so they cannot appear
  in any output.
- **Link to the published fact-check.** `known_claims.csv` has an optional `fact_check_url` column. When it is
  filled, the report and the bot reply show "Fact-check: <url>" under that candidate, so the reviewer reads the
  outlet's own published work instead of any label from Ẹ̀rí. It is empty for the synthetic claims. In
  production, each claim family would be built from published fact-checks and link to them.

## Human oversight

- A verified fact-checker reviews every match, confirms or rejects it, writes any verdict and decides what is
  published.
- Every confirm or reject is written to `audit_log` with the reviewer's name, time and report ID.
- Nothing is added to the archive without a named reviewer. When a reviewer confirms a candidate, the
  submitted image joins the archive under that reviewer's name with the confirmed candidate's source details,
  and the addition is logged as `archive_add`. A reject adds nothing. One decision per report.
- The tool never posts, reports or removes anything.
- Only the reviewer who submitted an item may confirm or reject it (the API refuses anyone else), so a
  decision is always made by a named person who saw the evidence.
- Claim reports can be confirmed or rejected too. The decision is logged in `audit_log` with the claim family;
  nothing is ever added to the known claims.
- In Telegram, the Confirm and Reject buttons call the same decision endpoint with the tapping reviewer's own
  key. The bot records that person's decision; it never decides by itself.

## Ethical and legal considerations

- **Nonpartisan:** no persuasion, profiling or microtargeting features. Access is limited to verified
  fact-checkers.
- **Data protection (NDPA 2023):** uploads deleted after 24 hours unless a reviewer saves them; no face
  recognition; no phone numbers or profiles from bot users.
- **Electoral-law constraints:** no access to INEC IReV or any live system; INEC and IReV domains are blocked in
  code. EC8A work uses synthetic sheets only.
- **Misuse risks:** using matches to discredit real incidents or attack opponents. Mitigations in
  [SAFETY_AND_LIMITATIONS.md](SAFETY_AND_LIMITATIONS.md).
- **AI assistance:** parts of the code, research and documentation were produced with the help of Claude, an AI
  assistant made by Anthropic, under the team's direction. The team reviewed, tested and takes responsibility
  for all submitted work. The claim evaluation set (English rewordings, Nigerian Pidgin and mixed drafts, unseen
  claims) was drafted with Claude; the Pidgin and mixed drafts were reviewed by Ogundokun EL Mustapha Abimbola (Team Ẹ̀rí) on 4 Dec 2026 before any number
  was reported. The Telegram bot's Pidgin reply strings were also drafted with Claude and reviewed by the same
  team member on 5 Dec 2026. The web review screen, the landing page (including choosing and cropping its demo photos) and their tests were written with Claude;
  the Pidgin screen and landing page strings are drafts awaiting native-speaker review. `[fill in: any other AI tools used]`

## Maintenance

- Maintained by Team Ẹ̀rí during the hackathon. After it, ownership may move to a fact-checking partner under a
  written agreement.
- Thresholds are retuned only with evaluation numbers; any change updates this card in the same pull request.
- Issues and removal requests: `[fill in: contact]`.
