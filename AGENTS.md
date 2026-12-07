# AGENTS.md — Ẹ̀rí

Instructions for AI coding agents working in this repository. Read this fully before changing code.

## What this project is

Ẹ̀rí ("evidence" in Yoruba) tells a Nigerian fact-checker, within a minute, where a viral
election image, video or result sheet came from, and for result sheets how they differ
from the official copy. **It gives evidence. Humans give the verdict.**

- Built for the Rise Networks **#AI4Elections Hackathon 2026**, Track 1: AI and Trustworthy
  Electoral Information, problem statement **1B** (claim matching, extended to images and video)
  with **1D**'s no-verdict principle. **Prototype submission due 13 December 2026** (time to be
  confirmed by the organisers). Demo Day 15–16 December; grand finale 16 December.
- Team: Mustopha Hammed (lead), EL Mustapha Abimbola (GitHub: Jacobi100).
- Primary users: fact-checkers at FactCheckHub (ICIR), Dubawa, CDD and the Nigerian
  Fact-Checkers' Coalition, especially in election-day situation rooms. Later: newsroom
  verification desks. The public is **not** a direct user of the fact-check
  archive; anyone may try the tool as a guest, on the sample archive only (team decision, 7 Dec 2026).
- Licence: code MIT (`LICENSE`); documentation CC BY 4.0.

The governing documents are the Markdown files in `docs/`, written in the organisers' templates:
`MODEL_CARD.md`, `SAFETY_AND_LIMITATIONS.md`, `DATASHEET.md`, plus `PROBLEM_STATEMENT.md`,
`EVALUATION_REPORT.md` and `SUBMISSION_CHECKLIST.md`. `docs/model_card_v0.1.docx` is the earlier
draft they were carried over from; do not edit it further. If code and these documents disagree,
stop and flag it. Do not silently pick one.

## Organisers' rules (official source)

The official hackathon documentation is
https://github.com/Rise-Networks-AI-Labs/-AI4Elections-Hackathon (general rules:
`docs/01_technical_briefs/00_general_challenge_rules.md`; Track 1 brief:
`docs/01_technical_briefs/track1_information_integrity.md`; templates: `docs/05_templates/`;
synthetic data: `data/synthetic/`). When it changes, update this file and `docs/SUBMISSION_CHECKLIST.md`.

- **Minimum package (13 Dec):** working prototype that runs from the README; public repo
  (the rules say forked from the hackathon template; pending organiser answer, see checklist);
  one-page problem statement; methodology; evidence (metrics with test-set description,
  screenshots or recording, failure cases); model card, safety and limitations, datasheet in the
  organisers' templates; demo video of 3 minutes or less. Idea-only or mock-up entries are ineligible.
- **Judging:** technical functionality and innovation 25%, electoral relevance 20%, security,
  privacy and responsible AI 20%, **inclusion and multilingual 15%**, scalability and feasibility
  15%, demo and documentation 5%. Critical security, privacy, safety or legal concerns can exclude
  a project regardless of score.
- **Track 1 success criteria:** precision and recall per language (en, pcm, then others),
  calibration and abstention rate, time-to-triage saved for a reviewer, robustness to paraphrase,
  typos and code-switching.
- **Track 1 red lines:** no auto-removal or public labelling of speech as false without human
  review; no political-opinion profiling; no deceptive content.
- **Data:** real published fact-checks only if the licence permits and personal data is excluded;
  no scraping of personal data. Clearly labelled, harmless samples only; never realistic election
  deepfakes.

## User flow

1. **Submit**: a fact-checker uploads or forwards an item (web, Telegram bot; WhatsApp later).
2. **Recognise type**: photo, video, or EC8A result sheet.
3. **Search**:
   - photo/video: match against the archive of past Nigerian election media and fact-checks;
   - result sheet: read the polling-unit code, fetch the reference copy, compare figures.
4. **Report** evidence, e.g. "Seen before: first appeared on <outlet>, <date>. Similarity: high",
   "3 of 14 figures differ from the reference copy", or "Not found in archive of N items".
5. **Confirm**: the reviewer accepts or rejects. Every item shows source, date, status.
6. **Learn**: confirmed items join the archive.

## Non-negotiable rules (hackathon rules + model card Part B)

Breaking any of these is a bug, whatever the task asked. Agents must refuse and explain.

1. **No verdicts.** Output never says an item is true, false, fake, genuine or authentic, and
   never alleges fraud. Allowed labels: `strong`, `possible`, `not_found`. No combined
   "fake score". Each signal (inliers, spread, hash distance) is shown separately.
   Outlet headlines often carry the outlet's own verdict ("False! ...", "FACT-CHECK: ..."); titles
   and descriptions pass through `eri/wording.py` (`strip_verdict`) at collection and again in reports.
2. **"Not found" wording** must say "not found in archive of N items" and must never imply the
   item is new or authentic.
3. **Every report** includes archive size, archive last-updated date, top 5 candidates, and the
   note `This tool reports evidence. A person decides.`
4. **Human in the loop.** The tool never takes a consequential action by itself: no auto-posting,
   reporting, takedowns or archive additions without a named reviewer. The sample archive never grows: decisions
   on it are practice, and guests' are deleted with their checks after 24 hours. Every confirm/reject and
   archive addition is written to `audit_log` with the reviewer's name.
5. **No live electoral systems.** Do **not** call, scrape or test INEC IReV or any INEC
   production system. The EC8A comparator works only against the organisers' synthetic pack
   through a **mock reference service**. Live IReV needs written INEC authorisation first.
6. **Data**: only public, synthetic, anonymised or authorised data. No voter register, no
   biometrics. Synthetic electoral data comes from the organisers' pack (`data/synthetic/` in their
   repo): `misinformation_claims_synthetic.jsonl` for caption/claim matching,
   `results_synthetic.csv` + `polling_units_synthetic.csv` for the EC8A mock reference service.
   `anomaly_labels_HELD_OUT.csv` is for evaluation only, never for tuning.
7. **No face recognition**, no identifying or tracking people, no monitoring of private groups
   or messages, no collecting phone numbers or user profiles from bot channels.
8. **Data minimisation** (Nigeria Data Protection Act 2023): uploads are deleted after 24 hours
   unless a reviewer saves them (`eri/retention.py`). The archive stores fingerprints, small
   thumbnails (`thumbs/<id>.jpg`, longest side 320 px), links, dates and decisions, **not**
   original images.
9. **Nonpartisan.** No persuasion, microtargeting or partisan features.
10. **Test media** is stamped `TEST SAMPLE`. Copies of outlets' images (`eval/degrade.py` on the archive) stay
    local and are never published or committed. Stamped copies of openly licensed photos (CC BY, CC BY-SA, CC0;
    credited) may be published, as on the landing page and in `eri/demo` (team decision, 7 Dec 2026).
11. **Scraping** (archive collection only): public fact-check pages, 2–3 s pause between requests,
    a user agent identifying a research prototype, article-body and featured images only (featured images
    allowed by the team on 2026-11-27; site logos, icons, share buttons and ads are still skipped).
12. **Secrets** never go in the repo. Config comes from `.env` (see `.env.example`).

## Architecture

```
eri/
  matcher/
    hashing.py    pHash + dHash (64-bit, stored as hex)
    features.py   load, normalise (longest side <= 800 px), ORB features
    archive.py    SQLite metadata + per-item .npz features + 320 px thumbnails + boilerplate bank
                  + LSH descriptor index
    match.py      the A3 pipeline and labels; matched point pairs per candidate
  api/main.py     FastAPI: /submit, /reports/{id}, /reports/{id}/decision (confirm adds the
                  submitted image to the archive), /items/{id}/thumbnail, /claims/match
  claims/         caption and claim matching (build plan B1)
    known_claims.csv  the organisers' 207 synthetic claim texts in 16 families, labels dropped
    known.py      loads them; SOURCE (commit, date, licence)
    embed.py      paraphrase-multilingual-MiniLM-L12-v2 via ONNX Runtime; one-time download to ERI_MODELS
    match.py      char 3-5-gram TF-IDF (wording) + embeddings (meaning); labels from thresholds.json
  web/            landing page at / (landing.py: cases; its demo runs only in the browser) and web review
                  screen at /app (docs/FRONTEND_BRIEF.md): routes.py (pages, media, security
                  headers), views.py (report -> page data, pure), session.py (signed cookie, CSRF),
                  i18n/ (en, pcm screen strings; report sentences come from bot/strings), templates/, static/
  bot/            Telegram bot (long polling) -> POST /submit, POST /claims/match, decisions by button;
                  private chats, allow-listed users only; strings/en.json + strings/pcm.json
  collect/        archive collector: public fact-check pages -> data/manifest.csv + data/images/
    http.py       polite client: robots.txt + Crawl-delay, 2-3 s pause, retries, INEC/IReV hard block
    sources.py    one adapter per outlet (WordPress REST API), body + featured images, election filter
    collector.py  download, size/duplicate skips, resumable state, manifest append
  db.py           one SQLite connection per thread; never share one between threads
  limits.py       limits for public use, counted in memory (one worker); the numbers are in api/main.py
  guests.py       guest access: who is a guest, who may see which report; needs ERI_GUESTS=1 and a sample archive
  demo/           sample archive for anyone to try: 24 openly licensed photos (photos/, archive.csv) and four
                  stamped photos to check; marks its archive as a sample (Archive.is_sample)
  retention.py    24h deletion of uploads and of guests' reports (run hourly; by itself when guests are on)
  cli.py          build / query / thumbs (backfill)
eval/
  degrade.py      the 8 synthetic degradations (+ TEST SAMPLE stamp)
  run_eval.py     recall@1, recall@5, found, wrong match, false match rate; Wilson 95% CIs;
                  pHash/dHash-only baseline
  run_claims_eval.py  claim matching per language and kind, test families only; --tune on the others
  claims/         claim families, variants (en, pcm, mixed), unseen claims; make_typos.py
tests/            pytest; synthetic.py makes test scenes with a shared fake logo
data/             GITIGNORED: archive/, images/, uploads/, negatives/
docs/             GUIDE (collector, API, bot, review screen in detail), MODEL_CARD,
                  SAFETY_AND_LIMITATIONS, DATASHEET, PROBLEM_STATEMENT, EVALUATION_REPORT,
                  SUBMISSION_CHECKLIST (.md, organisers' templates)
```

### Matching pipeline (model card A3). Keep it in sync with the card.

1. **Shortlist.** Archives above `SHORTLIST_FROM` (100) items are cut to the `SHORTLIST` (30) items
   with the most ORB descriptor votes from a FLANN LSH index over every stored descriptor (built
   on the first query, cached until the archive changes), plus the `HASH_KEEP` (5) nearest by
   pHash/dHash and every item within hash distance 8. Smaller archives are checked in full.
2. ORB, ratio test 0.75, one match per archive keypoint, RANSAC homography (5 px), then a
   **plausibility check** that rejects flips, scale outside 1/16–16x, strong perspective and
   extreme stretch (degenerate fits on random points).
3. **Boilerplate suppression** at build time: descriptors seen in ≥5% (min 3) of a sample of
   up to 150 archive images are removed, so outlet logos and banners are not evidence.
4. **Spread check**: inliers' convex hull must cover ≥8% of the archive image.
5. **Mirror search**: the query is also tried flipped.

| Label | Rule |
|---|---|
| strong | ≥25 inliers and spread ≥8% |
| possible | ≥12 inliers and spread ≥8%, or hash distance ≤8 |
| not_found | everything else |

Thresholds are starting points. Change them only with eval numbers. If you change them,
update `docs/MODEL_CARD.md` (Uncertainty and abstention, Evaluation) in the same PR. Known: on synthetic look-alike scenes, unrelated
images reach 12–14 inliers (the possible band) while true matches start at about 37. The test
suite requires **zero false `strong` matches**.

## Commands

```bash
python3.14 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

pytest -q                                   # must pass before every commit
ruff check .

python -m eri.cli build --manifest data/manifest.csv --images data/images --archive data/archive
python -m eri.cli query path/to/item.jpg --archive data/archive
python -m eri.cli thumbs --images data/images --archive data/archive   # backfill thumbnails
python -m eri.collect --since 2023-01-01 --max-articles 300 --out data --dry-run   # then without --dry-run
python -m eri.collect --outlets cdd,icir,roundcheck,dubawa --since 2019-01-01 --until 2022-12-31 \
    --max-articles 150 --out data/negatives_src      # negatives: fact-checks from before the archive window
python -m eval.run_eval --archive data/archive --images data/images \
    --negatives data/negatives_src/images --sample 30
python -m eri.demo serve                    # sample archive in data/demo, guest access, one-time key; no .env needed
uvicorn eri.api.main:app --reload           # needs ERI_REVIEWER_KEYS in .env
python -m eri.bot                           # needs TELEGRAM_BOT_TOKEN, ERI_BOT_USERS; API running
python -m eri.retention                     # schedule hourly
python -m eri.claims download               # once: embedding model (about 470 MB) into data/models
python -m eval.run_claims_eval --tune       # claim thresholds from the tuning families
python -m eval.run_claims_eval              # per-language claim matching results, test families
```

Manifest CSV columns: `file, source_url, outlet, published, title, description` (required), plus
`image_url, election` written by the collector (optional; `build` ignores extra columns).

## Roadmap (in priority order, to the 13 December submission)

Done: real archive (736 images, 4 outlets; TheCable skipped, Cloudflare), first eval, LSH
shortlist (0.73 s average query), Telegram bot for photos (`eri/bot/`, English replies, private
chats, allow-listed users). Items 1 and 2 below are built (`feat/evidence-and-learn`); baseline and
interval numbers measured (seed 0, `docs/EVALUATION_REPORT.md`). Revisit embeddings + FAISS only if eval shows the shortlist
losing recall or speed past ~3,000 items.

1. **Evidence for the side-by-side view (1–3 Dec).** Store a small thumbnail per archive item
   (longest side ≤ 320 px, JPEG) and return the matched inlier points per candidate, so the
   review screen can draw both. Add the pHash/dHash-only **baseline** to `eval/run_eval.py` and
   confidence intervals per slice.
2. **Close the learn loop (1–3 Dec).** A `confirm` decision adds the item to the archive under
   the reviewer's name via `Archive.add_item`; every addition goes to `audit_log`.
3. **Telegram bot, next steps (2–4 Dec)**: buttons and Pidgin replies built (`feat/bot-review`); the
   Pidgin strings wait for native-speaker review. Originally: add replies in
   Nigerian Pidgin (a per-user language choice, stored only as the reviewer's setting); video once
   item 6 exists; a link to the review screen once item 4 exists. Keep it thin. No phone numbers
   or profiles stored.
4. **Web review UI (3–5 Dec):** built (`feat/web-review`, `eri/web/`): side-by-side view, top 5
   candidates, separate signals, confirm/reject, works without JavaScript and on a slow connection.
5. **Multilingual caption/claim matching (4–6 Dec)**: built (`feat/claim-matching`, `eri/claims/`);
   numbers wait for the native-speaker review of the Pidgin test texts. On the organisers'
   `misinformation_claims_synthetic.jsonl`: TF-IDF baseline, then multilingual sentence
   embeddings; precision, recall, F1 and abstention rate **reported per language** (en, pcm
   first); abstain when unsure. Never output the claims' true/false labels as a verdict; they are
   for evaluation only.
6. **Video: cut from the submission (7 Dec)** in favour of the sample archive, guest access and a live site
   (`docs/BUILD_PLAN.md`, B4a–B4c). The idea, for later: keyframes (PySceneDetect + one frame every N s) → matcher. A video matches
   when several frames agree on one source. Test case: a screen-recorded, cropped, captioned copy
   of an old video.
7. **EC8A (stretch, only if ahead on 8 Dec):** generate clearly fictional EC8A sheet images from
   the organisers' `results_synthetic.csv` (stamped TEST SAMPLE, parties A–E), serve that CSV
   through a **mock** reference service, read the PU code (manual fallback) and figures, and list
   "differences for human review", never fraud.
8. **Freeze (10–11 Dec):** no new features; fill every `[fill in]` in `docs/` or state it as not
   done; record the demo video (≤ 3 min); test the README from a clean clone.
9. Before any pilot (not for submission): real logins with hashed credentials,
   encrypted storage, second review.

## Conventions

- Python 3.11+, type hints, small pure functions; ruff-clean.
- New features ship with tests. Use synthetic data in tests, never real archive images.
- Any user-facing string goes through the wording rules above. When in doubt, describe what
  was found, not what it means.
- Do not claim a capability in docs, README or pitch text that is not in the build and measured.
  Placeholders stay as `[fill in]` until real numbers exist.
- Commit messages: imperative, short. Record AI assistance in `docs/MODEL_CARD.md` (Ethical and
  legal considerations) and the README.
- When a pull request finishes a checklist item, tick it in `docs/SUBMISSION_CHECKLIST.md` in the
  same pull request, and replace the matching `[fill in]` in `docs/` with the measured value.

## Workflow (every task)

The current work queue is docs/BUILD_PLAN.md.

Work in four phases, in order. Don't skip ahead.

1. **Explore.** Read the files the task touches, their tests and the docs that describe them.
   Read; don't edit. Note anything in code or docs that contradicts the task or these rules.
2. **Plan.** Before writing code, post a short plan: what will change and in which files,
   the tests to add or change, the docs to update, and any risks or open questions.
   Wait for the user's go-ahead on anything non-trivial (new modules, changed thresholds,
   schema or API changes, anything touching the non-negotiable rules).
3. **Code.** Implement the plan in small steps. Add tests alongside the code (synthetic data
   only). Update docs/ and tick docs/SUBMISSION_CHECKLIST.md in the same change. If the plan
   turns out wrong, stop and re-plan rather than improvising.
4. **Review/Commit.** Run `ruff check .` and `pytest -q`. Re-read the diff against the
   non-negotiable rules and wording rules. Summarise what changed, what was tested and what
   is left. The user reviews and commits; don't push to main.
