# Evaluation

Muiz owns this folder. Placeholder until the evaluation lands.

- **Held-out test set:** voter questions that are *not* in any card's question or
  paraphrases, each labelled with the expected card ID (or C-000 / C-001).
  Whoever writes paraphrases should not see it.
- **`eval/run_eval.py`** (to do): calls `POST /v1/ask` (or `/v1/ask/audio`) with
  `channel: "eval"` and reports, per language: right card, wrong card, refused,
  and unsupported answers (target: zero).
- **Speech-to-text bake-off:** compares providers on recorded en and pcm
  questions and sets `STT_PROVIDER` and `STT_MODEL`. `LANG_MIN` (the
  language-confidence cut-off below which Verity asks "English or Pidgin?") is
  needed only if the chosen provider reports a language confidence; YarnGPT doesn't.
- Results go in `eval/results/`, named with the date, and noting the cards
  version and the THRESHOLD used.
