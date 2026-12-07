# Ẹ̀rí build plan: 4 to 13 December 2026

This is the agent's work queue for the rest of the hackathon. AGENTS.md rules always win over this plan.
`docs/FRONTEND_BRIEF.md` is the detailed spec for task B3.

Submission is due **13 December 2026**. Demo Day and judging are 15–16 December.

## How to use this plan

- Work on **one task at a time**, in the order below, each on its own branch. Never start the next task
  until the user has merged the current one.
- Every task follows the AGENTS.md **Workflow**: Explore → Plan → Code → Review/Commit.
  - **Explore:** read what the task touches; report anything that contradicts this plan or AGENTS.md.
  - **Plan:** post the plan, then **wait for the user's OK.**
  - **Code:** small steps, tests alongside, docs and checklist in the same branch.
  - **Review:** `ruff check .` and `pytest -q`, re-read the diff against the non-negotiable rules,
    summarise. **The user reviews, commits and merges. Never push to main.**
- **STOP points** (marked ⏸) are where the user must do something only a person can do: review
  Pidgin, run an evaluation on real data, look at screenshots. Stop there and say exactly what is
  needed.
- Numbers in docs come only from runs on the user's machine. Until then, leave `[fill in]`.
- Never read or commit `data/` or `.env`. Synthetic data only in tests and screenshots.
- At the end of each task, update the **Status** table at the bottom of this file.

## Order and dependencies

```
B1 Claim matching ──┐
                    ├──> B2 Bot upgrade ──> B3 Web review screen ──> B4 Video (if time)
                    │                              │
                    └──────────────────────────────┴──> B5 Freeze and docs ──> B6 Submission
```

| Task | Branch | Target dates | Depends on | Can be cut? |
|---|---|---|---|---|
| B1 Claim matching | `feat/claim-matching` | 4–5 Dec | — | No (15% of score) |
| B2 Bot upgrade | `feat/bot-review` | 5 Dec | B1 (text messages) | Pidgin no; buttons only if late |
| B3 Web review screen | `feat/web-review` | 6–8 Dec (start by 6 Dec) | — | No (demo centrepiece) |
| B4 Video keyframes | `feat/video` | Cut on 7 Dec | B3 merged | Cut |
| B4a–B4c Sample archive, guest access, live site | `feat/demo-archive`, `feat/guest-access`, `feat/deploy` | 7–9 Dec | B3 merged | Live site yes; sample archive no |
| B5 Freeze and docs | `docs/freeze` | 10–11 Dec | all merged | No |
| B6 Submission | — | 12–13 Dec | B5 | No |

EC8A is **dropped** for the submission. Mention it only as future work.

**Cut rule:** if B3 isn't merged by the end of 8 December, skip B4 and go straight to B5.

---

## B1 · Caption and claim matching

**Goal:** a reviewer sends text (a caption, a forwarded message, a typed claim) and Ẹ̀rí shows which
known claims it most resembles, or says it found no close match. This targets the "inclusion and
multilingual" criterion (15%) and the Track 1 success criteria: precision and recall per language,
abstention rate, robustness to paraphrase, typos and code-switching.

**Rules for this feature:**
- Labels: `strong`, `possible`, `not_found`. Similarity is shown as its own signal.
- The organisers' `true` / `false` / `misleading` / `unverifiable` labels are **never** shown or used in
  any output. They may appear only in evaluation tables.
- Not found reads: "No close match among N known claims." Never imply a claim is new or true.

**Explore:**
- Read the organisers' `data/synthetic/misinformation_claims_synthetic.jsonl` (their repo, CC BY 4.0,
  fully fictional) and `DATA_DICTIONARY.md`.
- Confirm these known issues:
  - all 300 texts are English, even the 105 labelled `pcm`;
  - they come from about 29 templates with a state or LGA name swapped in;
  - there is no ground truth for which claims are the same claim.
- Read `eri/bot/bot.py`, `eri/api/main.py`, `eri/wording.py` and `eval/run_eval.py` (match its output style).

**Plan must cover:**
- How claim families are derived. List them for the user to check.
- The model choice and how it runs offline after one download.
- How the char-TF-IDF and embedding scores are combined.
- The seeded 50/50 split of families into tuning and test sets.
- New dependencies, kept minimal.

**Code:**
1. Evaluation set under `eval/claims/` (synthetic, so it's committed):
   - `claim_families.csv`: one row per template, with `family_id` and the canonical English text.
   - `variants.csv`: `family_id, language (en|pcm|mixed), kind (paraphrase|typo|code_switch|place_swap),
     text, review`.
     - English paraphrases: generated.
     - Typos: by rule (swapped letters, dropped vowels, WhatsApp shorthand such as "pls", "dem", "d").
     - Nigerian Pidgin (2 per family) and English–Pidgin code-switched (1 per family): **drafts**, with
       `review = draft, needs native-speaker review`.
   - `unseen.csv`: about 30 election-related claims that match no family, in `en` and `pcm`, same review
     marking.
2. ⏸ **STOP:** the user and a teammate correct the Pidgin and code-switched drafts and mark them
   `reviewed`. Run nothing until they're done.
3. Matcher in `eri/claims/`:
   - load the families, embed once, cache;
   - `match(text)` returns a report with the rule-3 parts adapted for text: label, summary, "Known claims
     searched: N", the top 5 candidates with their separate signals, and the note.
   - Baseline: TF-IDF on character 3–5-grams, cosine similarity.
   - Main: a local multilingual sentence-embedding model (e.g.
     `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`) combined with the char-TF-IDF score.
   - Thresholds chosen on the tuning split only, and recorded.
4. `eval/run_claims_eval.py` (test split only):
   - per language (`en`, `pcm`, `mixed`) and per kind: precision, recall@1, F1;
   - on `unseen.csv`: abstention rate and false match rate;
   - each with a Wilson 95% interval, baseline and main side by side.
5. API: `POST /claims/match` (reviewer key), logged like image submissions.
6. Telegram:
   - a text message from an allow-listed reviewer runs claim matching;
   - a photo with a caption runs both and replies with both sections.
7. Tests: report shape and wording, no organiser labels in any output, abstention on unseen,
   bot text routing, API auth.
8. Docs:
   - `EVALUATION_REPORT.md`: language slices;
   - `MODEL_CARD.md`: component, data, per-language table;
   - `DATASHEET.md`: how the evaluation set was built, who reviewed the Pidgin, licence;
   - `SAFETY_AND_LIMITATIONS.md`: Pidgin coverage limits, synthetic-only test;
   - README and checklist.
   Numbers stay `[fill in]`.

⏸ **STOP after review:** the user runs `python -m eval.run_claims_eval` on their machine and pastes
the table, and the numbers go into the docs in a follow-up commit.

**Done when:** per-language results with intervals are in the docs; the Telegram bot answers text
messages; no organiser label appears in any output.

---

## B2 · Bot upgrade

**Goal:** a reviewer can finish the whole loop from Telegram, in English or Pidgin. This is also the
demo fallback if B3 runs late.

**Explore:** `eri/bot/`, the decision endpoint, `audit_log`, how reviewer names map to keys.

**Code:**
1. **Confirm / Reject buttons** under each `strong` or `possible` candidate (inline keyboard,
   `callback_query` added to `allowed_updates`):
   - a tap calls the decision endpoint with that reviewer's key;
   - the message is edited to "Confirmed by <reviewer>" or "Rejected by <reviewer>", and the buttons
     are removed;
   - only the reviewer who submitted may decide; anyone else gets an alert;
   - a second tap records nothing.
2. Update the bot's module docstring: it records a named reviewer's decision, never decides by itself.
3. **Pidgin replies:**
   - a `/language` command (English / Pidgin), stored as a setting of the reviewer name in the API
     database, never as a Telegram profile;
   - every fixed bot string in one file per language;
   - the labels (`strong`, `possible`, `not_found`), the signal names and the note
     "This tool reports evidence. A person decides." stay identical in both languages.
4. Pidgin strings marked `needs native-speaker review`. ⏸ **STOP:** the user corrects them before merge.
5. Leave a placeholder for the "View in browser" link; B3 fills it.
   - Added 5 Dec after a manual test: a message that is only a control word (`confirm`, `reject`,
     `pidgin`, `english`, …) gets a hint (`hint_decide`, `hint_language`) instead of a claim search.
6. Tests:
   - button by the submitting reviewer;
   - by another reviewer (refused);
   - double tap (one decision only);
   - no verdict words in either language;
   - the note unchanged;
   - the two language files have the same keys.
7. Docs: README (Telegram section, Accessibility and languages), MODEL_CARD "Interfaces", checklist.

**Done when:** a reviewer can submit, read the evidence and confirm or reject from Telegram, in either
language; the Pidgin has been reviewed by a native speaker.

---

## B3 · Web review screen

**Spec:** `docs/FRONTEND_BRIEF.md`, in full.

**Explore:**
- The report shape and `points` pairs in `eri/matcher/match.py`, and thumbnails in `archive.py`.
- `GET /items/{id}/thumbnail` (already exists).
- Retention.
- Note what's missing: a route that serves the uploaded image only to the reviewer who submitted it,
  returning 410 after the 24-hour deletion.

**Plan must cover:**
- the missing upload route and its reviewer check;
- the layout under `eri/web/`;
- the session cookie and CSRF;
- how `/app` pages reuse the API logic instead of duplicating it;
- tests;
- dependencies (e.g. `jinja2`, `itsdangerous`; HTMX vendored, no CDN).

**Code, in this order:**
1. Base layout, design tokens (light and dark), top bar and mobile bottom tabs, sign in.
2. Check an image: drop zone, paste, camera, preview, searching state, errors. Also a text box for
   claims (uses B1).
3. Report page:
   - header with the label, summary, archive size and date, and the note;
   - side-by-side images with the numbered matched-points overlay and toggle;
   - the separate signals, Confirm and Reject, and the not-found panel;
   - on mobile: segmented control and sticky action bar;
   - a claim report variant for text.
4. ⏸ **STOP:** send screenshots at 390 px and 1440 px, light and dark (synthetic or TEST SAMPLE only).
   Wait for the user's OK.
5. Reports list with filters and Load more.
6. Pidgin interface strings (marked for review), CSRF, CSP and security headers. Fill the bot's
   "View in browser" link using `ERI_PUBLIC_URL`.
7. Tests and docs as the brief's Definition of done says.

**Done when:** the brief's Definition of done is met.

---

## B4 · Video keyframes (only if B3 merged by the end of 8 December)

**Goal:** a screen-recorded, cropped, captioned copy of an old video is matched to its source.

**Explore:** the matcher API, the bot's current "photos only" refusal, upload limits, retention.

**Code:**
1. `eri/video/`:
   - extract keyframes with PySceneDetect at scene changes, plus one frame every N seconds;
   - cap at about 40 frames;
   - ffmpeg as a system dependency, documented in the README.
2. Run each frame through the image matcher. Report a video match when at least K frames agree on the
   same archive item; propose N and K in the plan.
3. The report shows the agreeing frames, their timestamps and the per-frame signals. Same labels and
   wording rules.
4. Accept short videos (e.g. up to 60 s and 50 MB) in the API, the web screen and the bot. Delete them
   after 24 hours like images.
5. Test fixtures: synthetic videos generated in tests from synthetic scenes (e.g. pan, crop, caption
   bar, re-encode), never real footage.
6. Eval: `eval/run_video_eval.py` on synthetic re-encoded clips made from archive images (TEST SAMPLE
   stamped, kept in `data/`). ⏸ **STOP:** the user runs it and pastes the results.
7. Docs: model card, evaluation report, limitations (short clips only, keyframe gaps), checklist.

**Done when:** the synthetic screen-recorded clip test passes, and the results are in the docs.

---

## B5 · Feature freeze and docs (10–11 December)

**No new features.** Fixes for bugs found in testing only.

1. Every `[fill in]` in `docs/` and the README is filled from a real run, or replaced with a plain
   statement that it wasn't done. List anything left for the user.
2. Check every claim in `docs/` and the README against the code. Remove or reword anything not built
   or not measured.
3. `docs/EVALUATION_REPORT.md` section 8: 3–5 failure cases with screenshots (TEST SAMPLE copies only).
4. README:
   - "Quick start" that works from a clean clone: install, `.env` from the example, build a small
     synthetic demo archive, run the API, the web screen and the bot;
   - a `make demo` or `python -m eri.demo` that seeds a synthetic archive so judges can try it without
     real data.
5. Clean-clone test: fresh clone in a temporary folder, follow the README exactly, fix every step that
   fails.
6. `docs/SUBMISSION_CHECKLIST.md` fully reviewed; AI-assistance statements up to date.
7. ⏸ **STOP:** hand the user the list of human tasks for B6.

---

## B6 · Submission (user-led, 12–13 December)

The agent assists; the user does these:
1. Record the demo video (3 minutes or less). Synthetic or TEST SAMPLE media only. The flow: problem
   in one line → bot photo → evidence → web report with matched points → confirm → claim in Pidgin →
   not found → safety and limits.
2. Organisers' answer on the repo: a standalone public repo or a fork. If a fork, the agent gives the
   exact commands to move the full history.
3. Before making the repo public:
   - `git log --all -- data .env` is empty;
   - no secrets in history;
   - the rotated keys are only in `.env`;
   - the contact email is agreed.
4. Make the repo public, add the video link to the README, and sign the safety statement.
5. Submit through the organisers' channel.

---

## Status (update at the end of every task)

| Task | Status | Branch / PR | Notes |
|---|---|---|---|
| Matcher, collector, eval, API, retention, CI | Done | merged | |
| Telegram bot (photos, English) | Done | merged | |
| Docs in organiser templates | Done | PR #2 | |
| Evidence and learn loop | Done | PR #3 | |
| Real eval, baseline, intervals, negatives review | Done | PR #4 | 95% vs 33% baseline; false strong 0.6% |
| B1 Claim matching | Done | PR #5 | 16 families; ONNX MiniLM + char TF-IDF; Pidgin reviewed 4 Dec; recall@1 94% (87–98%) vs 83% baseline; pcm 88% (64–96%); 0 wrong strong |
| B2 Bot upgrade | Built; waiting at ⏸ (Pidgin strings review) | `feat/bot-review` | Confirm N / Reject: none match; API: submitter-only (403), claim decisions logged with family_id, /me/settings; replies in en/pcm; photo + caption = two replies |
| B3 Web review screen | Built; waiting at ⏸ (user to review screenshots and the Pidgin screen strings) | `feat/web-review` | `/app`: sign in, check photo or text, report with side-by-side matched points, decisions, reports list, account; no HTMX (plain forms + small script); CSP, CSRF, signed cookie; public landing page at `/` with a browser-only demo |
| B4 Video keyframes | Cut on 7 Dec | | Replaced by B4a–B4c |
| B4a Sample archive | Built; waiting for review | `feat/demo-archive` | `python -m eri.demo serve`; 24 openly licensed photos, 4 stamped photos to try |
| B4b Guest access | Not started | `feat/guest-access` | Sample archive only; own reports; practice decisions; deleted after 24 h |
| B4c Live site | Not started | `feat/deploy` | Limits, image size check, Render |
| B5 Freeze and docs | Not started | | |
| B6 Submission | Not started | | |
