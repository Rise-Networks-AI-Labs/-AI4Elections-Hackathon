# Submission checklist: due 13 December 2026

Source of truth for the rules: [Rise-Networks-AI-Labs/-AI4Elections-Hackathon](https://github.com/Rise-Networks-AI-Labs/-AI4Elections-Hackathon),
`docs/01_technical_briefs/00_general_challenge_rules.md` and `track1_information_integrity.md`.
Demo Day and judging: 15–16 December. Final deadline time: to be confirmed by the organisers.

Tick items here as they land, in the same pull request as the work.

## Decisions to get from the organisers or mentors (do first)

- [x] Repo: public fork of the hackathon template, <https://github.com/Jacobi100/Eri-AI4Elections> (7 Dec). The
      template's files were replaced by the project and stay in the history.
- [ ] Ask the organisers whether replacing the template's files is fine. Owner: `[ ]`
- [ ] Team: written confirmation that both members are registered (membership was fixed at kickoff). Owner: `[ ]`
- [ ] Legal/data-protection mentor clinic (clinics run until 30 Nov): archive of copyrighted fact-check images
      that may show faces. Record the advice in SAFETY_AND_LIMITATIONS.md section 3. Owner: `[ ]`
- [ ] Permission emails to Dubawa, CDD, FactCheckHub and RoundCheck. Owner: `[ ]`

## Minimum submission package (general rules)

- [ ] Working prototype runs from the README on a clean clone (test it on a fresh machine or Codespace)
- [x] Public repo, open licence (code MIT in `LICENSE`; docs CC BY 4.0 stated in README)
- [ ] Problem statement, at most one page: `docs/PROBLEM_STATEMENT.md`
- [ ] Methodology: approach, data used, evaluation method (README "How it works" + `docs/EVALUATION_REPORT.md`)
- [ ] Evidence: metrics with test-set description, screenshots or recording, failure cases: `docs/EVALUATION_REPORT.md`
- [ ] Model card: `docs/MODEL_CARD.md`, every `[fill in]` resolved or stated as not done
- [ ] Safety and limitations: `docs/SAFETY_AND_LIMITATIONS.md`, signed statement
- [ ] Datasheet: `docs/DATASHEET.md`, including checksum of the manifest
- [ ] Demo video, 3 minutes or less

## Before the repo goes public

- [x] No `.env`, fact-check images, manifest or archive DB in the public history (checked 7 Dec; its `data/synthetic/`
      is the organisers' own)
- [ ] Telegram bot token and reviewer API keys rotated (they appeared in screenshots); new values only in `.env`
- [ ] Contact email in docs agreed by the team
- [ ] No fact-check archive images in screenshots or the demo video; use the sample archive (`python -m eri.demo serve`) or synthetic scenes only (TEST SAMPLE copies of real images are never published either)

## Judging rubric coverage

| Criterion | Weight | Where Ẹ̀rí shows it | Status |
|---|---|---|---|
| Technical functionality and innovation | 25% | Crop-robust matching, LSH shortlist, live demo | `[ ]` |
| Electoral relevance and practical usefulness | 20% | Real 2024–2026 cases, fact-checker test | `[ ]` |
| Cybersecurity, privacy and responsible AI | 20% | No verdicts, audit log, 24 h deletion, INEC block, safety doc | `[ ]` |
| Inclusion and multilingual | 15% | Caption and claim matching per language (en, pcm), bot replies in English and Pidgin, low-bandwidth Telegram | `[ ]` |
| Scalability and feasibility | 15% | 0.73 s queries at 736 items, offline mode, partner handover path | `[ ]` |
| Demonstration and documentation | 5% | Video, templates complete | `[ ]` |

## Built so far (keep in step with AGENTS.md)

- [x] Image matcher, archive of 736 images, first eval (95% recall@1 on 240 queries)
- [x] Archive collector with INEC/IReV block
- [x] API with per-reviewer keys and audit log; 24-hour upload deletion; CI
- [x] Telegram bot for photos: private chats, allow-listed users, English replies, nothing stored about users
- [x] Bot replies in Nigerian Pidgin (built on `feat/bot-review`: `/language`, `eri/bot/strings/pcm.json`;
      Pidgin strings reviewed by Ogundokun EL Mustapha Abimbola (Team Ẹ̀rí) on 5 Dec 2026)
- [x] Confirm and Reject from Telegram, submitter only, one decision per report, logged in `audit_log`
      (image and claim reports; claim decisions add nothing to the known claims)
- [x] Thumbnails and matched points; pHash-only baseline; confidence intervals (measured, seed 0:
      recall@1 95% (92–97%) vs baseline 33% (27–39%), see `EVALUATION_REPORT.md`)
- [x] 8 strong negatives reviewed (team, 2 Dec 2026): 7 reused photos removed, 1 wrong `strong`; recorded
      in `EVALUATION_REPORT.md` section 8
- [x] Confirmed items added to the archive (learn loop), logged as `archive_add`
- [x] Web review screen (`/app`) and landing page (`/`)
- [x] Guest access on the sample archive (no key needed)
- [x] Limits for public use, and `render.yaml`
- [x] Live site deployed: <https://eri-topx.onrender.com> (tested as a guest on 7 Dec in a test browser, phone and desktop sizes)
- [ ] Live site tested on a real phone
- [x] README in the organisers' template, with the live address; details moved to `docs/GUIDE.md`
- [ ] Demo video link added to the README
- [ ] WCAG 2.2 AA check of the review screen (contrast, keyboard, screen reader), or leave it stated as not done
- [ ] Pidgin screen strings (`eri/web/i18n/pcm.json`) and landing page (`eri/web/i18n/landing/pcm.json`) reviewed by a native speaker
- [x] Landing photos openly licensed and credited (`eri/web/landing.py`, page's Questions section)
- [ ] Take photo tested with a real laptop and phone camera
- [ ] Review screen screenshots approved by the team
- [x] Caption and claim matching, per language (`feat/claim-matching`: API `POST /claims/match`, bot text
      messages and photo captions; Pidgin test texts reviewed 4 Dec 2026; recall@1 94% (87–98%) vs 83%
      wording-only baseline, see `EVALUATION_REPORT.md`)
- [ ] Video keyframe matching
- [ ] EC8A on synthetic sheets (stretch)

## Track 1 success criteria

- [x] Precision and recall per language: en, pcm and mixed en–pcm, claim matching (others not tested)
- [ ] Calibration and abstention rate (abstention measured for claim matching; calibration not measured)
- [ ] Time-to-triage saved for a reviewer (simulated is acceptable)
- [x] Robustness to paraphrase, typos and code-switching (captions, synthetic) and to re-share edits (images)

## Known mismatches between docs and code (fix or reword before submission)

- [x] The archive is described as storing "small thumbnails"; no thumbnails are stored yet. Needed for the
      side-by-side view. (Built; run `python -m eri.cli thumbs` once on the existing archive.)
- [ ] Hashed credentials, encrypted storage and second review are marked planned, not built.
- [ ] `docs/model_card_v0.1.docx` is the earlier draft; the Markdown files in `docs/` now govern.
