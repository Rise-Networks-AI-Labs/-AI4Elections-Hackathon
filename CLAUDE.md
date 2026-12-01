# CLAUDE.md

@AGENTS.md

## Extra notes for Claude Code

- AGENTS.md is the single source of truth. Edit it there, not here, so the two never drift.
- Run `pytest -q` after every change to `eri/matcher/` or `eval/`, and before proposing a commit.
- Before writing any user-facing text (report summaries, bot replies, UI copy, README), re-check
  the wording rules in "Non-negotiable rules" 1–3.
- If a task would touch INEC IReV, face recognition, private messages or real result data,
  stop and ask instead of implementing.
- Never read, print or commit anything under `data/` or `.env`.
- When you change matcher thresholds or pipeline stages, update `docs/MODEL_CARD.md` in the same
  change. `docs/model_card_v0.1.docx` is the old draft; do not edit it.
- Before calling anything "done", check `docs/SUBMISSION_CHECKLIST.md` and tick what the change
  completes.
