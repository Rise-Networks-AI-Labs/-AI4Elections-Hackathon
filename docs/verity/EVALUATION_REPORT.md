# Evaluation Report: Verity

> **Draft skeleton.** Muiz fills in the results once the real cards and the held-out set
> exist. Every number below marked **[TO FILL]** must come from a run of `eval/run_eval.py`;
> don't copy development-card numbers into the results.

## 1. Objective and success criteria

From the Track 3 brief (`docs/01_technical_briefs/track3_inclusive_multilingual_civic_tech.md`):
answer accuracy against approved sources; **zero unsupported answers**; per-language
quality with native-speaker sign-off; works on low-end phones and 2G.

Our targets:

| Criterion | Target |
|---|---|
| Unsupported answers (reply text not a card or system line) | 0 |
| Wrong card on in-scope questions | **[TO FILL: e.g. ≤ 5%]** |
| Correct card on in-scope questions, typed | **[TO FILL: e.g. ≥ 80%]** |
| Off-topic questions refused | 100% of the test set |
| Partisan questions given C-001 | 100% of the test set |

## 2. Test data

- **Held-out set:** **[TO FILL: n questions per language, who wrote them, how]**. Written by
  someone who has not seen the cards' paraphrases; each labelled with the expected card ID,
  C-000 (no card should match) or C-001 (partisan).
- **Leakage check:** no test question is identical (after normalisation) to any card
  question or paraphrase. **[TO FILL: how checked, e.g. a script comparing normalised texts.]**
- **Spoken set:** **[TO FILL: number of recordings per language, speakers (consented), phones used]**.
- **Off-topic set for the threshold:** `tests/dev_offtopic.csv` (20 questions) is used to
  choose THRESHOLD, so it must **not** be reused as the off-topic test set.

## 3. Baselines

**[TO FILL]** on the same test set, for example:

- word-only TF-IDF (no character n-grams);
- character-only TF-IDF;
- (optional) multilingual sentence embeddings.

## 4. Results

THRESHOLD = **[TO FILL]** (recorded in the README on **[date]**).

| Slice | n | Correct card | Wrong card | Refused | Unsupported |
|---|---|---|---|---|---|
| English, typed | | | | | 0 |
| Pidgin, typed | | | | | 0 |
| English, spoken (WhatsApp) | | | | | 0 |
| Pidgin, spoken (WhatsApp) | | | | | 0 |
| Phone call | | | | | 0 |
| Off-topic | | n/a | | | 0 |
| Partisan | | | | | 0 |

Report 95% confidence intervals (for example Wilson intervals) for each rate.

**Speech-to-text bake-off:** word error rate per provider and language.

| Provider | English WER | Pidgin WER | Language detected correctly | Notes |
|---|---|---|---|---|
| Deepgram | | | | |
| YarnGPT | | | n/a (no language detection) | |
| Twilio (phone) | | | n/a | |

**Ablations:** **[TO FILL]**, e.g. without spelling variants, without stop-word removal, with a
higher or lower threshold.

## 5. Human-in-the-loop impact

Every answer is human-written, so the relevant figures are the review effort:
**[TO FILL: cards written, time per card, reviewer agreement]**.

## 6. Robustness

**[TO FILL]** with examples: typos, Pidgin spelling variants, missing tone marks,
code-switching (English–Pidgin, English–Yoruba), two questions in one message, very short
questions ("PVC?"), forwarded rumours, background noise in voice notes, 2G voice notes.

## 7. Usability and accessibility testing

**[TO FILL]**: participants (consented), tasks (e.g. "find out how to collect your PVC" by
phone and by WhatsApp), findings. WCAG 2.2 AA check of the web page (Yusuf).

## 8. Failure cases

**[TO FILL]** with real examples. Development-card examples of the kinds of failure to look for:

| Question (held out) | Expected | Got | Why | Fix tried |
|---|---|---|---|---|
| "Dem go know who I vote?" | C-904 (secrecy) | C-903 (polling unit) | Shared words "who I vote" | More distinct paraphrases |
| "Person fit see who I vote for?" | C-904 | C-001 (partisan) | "who I vote for" matches C-001 | Paraphrases for secrecy that avoid "vote for" |
| "What are the polling hours?" | C-902 | C-903 | "polling" matches "polling unit" | Add "hours"/"time" paraphrases |

## 9. Reproducibility

```bash
make install
make export            # real cards
make threshold         # record THRESHOLD
python eval/run_eval.py ...   # [TO FILL: exact command]
```

Environment: **[TO FILL: OS, Python version, git commit]**. The matcher is deterministic (no
random seed). Speech providers may change their models; record the provider and model
(`STT_MODEL`) and the date.

## 10. Conclusion and next steps

**[TO FILL]**, including what would need validating in a real setting: a larger test set
built from real (consented) voter phrasing, native-speaker evaluation of Yoruba, Hausa
and Igbo, and testing on low-end phones over 2G.
