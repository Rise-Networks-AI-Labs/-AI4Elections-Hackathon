# Submission Checklist: #AI4Elections 2026 (due 13 December 2026)

This checklist follows the "Minimum submission package" in the organisers' `00_general_challenge_rules.md`.

| Item | Requirement | Status | Where |
|---|---|---|---|
| Working prototype | Runs from the repo following the README; a demo link or reproducible setup | Image matching, API, Telegram bot and collector work | `README.md` |
| Repository | Public repo **forked from the hackathon template**, with an open licence | Open: `Jacobi100/Eri` is standalone, not a fork. MIT licence present | ask organisers |
| Problem statement | Which brief, which user, which pain (≤1 page) | Draft | `docs/PROBLEM_STATEMENT.md` |
| Methodology | Approach, data used, evaluation method | Covered across the model card, datasheet and evaluation report | `docs/MODEL_CARD.md`, `docs/DATASHEET.md`, `docs/EVALUATION_REPORT.md` |
| Evidence | Metrics with test-set description, screenshots/recording, failure cases | Metrics drafted; numbers to confirm; screenshots [fill in] | `docs/EVALUATION_REPORT.md` |
| Model/System Card | `MODEL_CARD.md` template | Draft | `docs/MODEL_CARD.md` |
| Safety and Limitations | `SAFETY_AND_LIMITATIONS.md` template | Draft; statement needs a signature | `docs/SAFETY_AND_LIMITATIONS.md` |
| Data Sheet | `DATASHEET.md` template | Draft; per-outlet counts [fill in] | `docs/DATASHEET.md` |
| Demo video | 3 minutes max | Not started | [fill in] |

## Before submission
- [ ] Confirm every figure in `EVALUATION_REPORT.md` against `data/eval_results.json`.
- [ ] Fill every `[fill in]`, or replace it with a plain "not done".
- [ ] Get written team-membership confirmation from the organisers.
- [ ] Resolve the "forked from the hackathon template" requirement with the organisers.
- [ ] Get the outcome of the legal/data-protection clinic on the archive of copyrighted images, and record the lawful basis.
- [ ] Add the AI-assistance disclosure (model card B9) to the README.
- [ ] Sign the statement in `SAFETY_AND_LIMITATIONS.md` §6.

## Doc vs code mismatches (flagged, not fixed)
These were found while writing these docs. Each needs a decision: change the code, or change the text.

1. **Thumbnails.**
   - `AGENTS.md` rule 8 says "the archive stores fingerprints, small thumbnails...".
   - The `.docx` (B1, B4, B5, C2, C7) says the same.
   - The code stores no thumbnails (`eri/matcher/archive.py:8-9`).
2. **The "Learn" step and archive additions.**
   - `AGENTS.md` user flow step 6 says confirmed items join the archive.
   - Rule 4 says every archive addition is written to `audit_log`.
   - `.docx` B2 says every archive addition carries the approver's name.
   - In the code, `Archive.add_item` exists but nothing calls it. The decision route only logs the decision.
3. **Type recognition.** `AGENTS.md` user flow step 2 ("Recognise type") is not implemented. Only images are accepted.
4. **README status line.** `README.md:16-18` says the Telegram bot is not built. It is built (`eri/bot/`, commit ae96731) and documented further down the same README.
5. **Security controls.** `.docx` B5 lists "login for verified fact checkers, rate limiting, hashed credentials, encrypted storage". The code has plain-text API keys from `.env` and no rate limits or encryption. `AGENTS.md` roadmap item 8 correctly lists these as pre-pilot work.
6. **Misuse mitigations.**
   - `.docx` B1 lists "Rate limits. Terms of use" against misuse, and "Second review for contested items. Items can be reversed" against archive poisoning.
   - None of these is built.
7. **IReV wording.** `.docx` B4 says any later IReV use "will be gentle, approved, and documented". `AGENTS.md` rule 5 is stricter: written INEC authorisation first, and the mock reference service only.
8. **Team member name.** The `.docx` A1 lists "Ogundokun EL Mustapha Abimbola, subject to organiser approval". `AGENTS.md` lists "EL Mustapha Abimbola". Confirm which form to use.
