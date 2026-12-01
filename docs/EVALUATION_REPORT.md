# Evaluation report: Ẹ̀rí

> Organisers' template: `docs/05_templates/EVALUATION_REPORT_TEMPLATE.md`. This file is the "Evidence" item of
> the submission package (metrics with test-set description, screenshots or recording, failure cases).
> Numbers below are from the first run; replace them with the final run before 13 December 2026.

## 1. Objective and success criteria

Track 1 brief, problem statement 1B extended to images. Success: the original of a re-shared copy is ranked first
(recall@1) and in the top 5 (recall@5); unseen images are not matched (false match rate, false strong rate);
reviewer time is saved. Track 1 also asks for precision and recall per language, calibration and abstention,
time-to-triage saved, and robustness to paraphrase, typos and code-switching.

## 2. Test data

- Archive: 736 images from 636 articles, 4 outlets, published 1 Jan 2023 to 27 Nov 2026.
- Queries: a seeded random sample of 30 archive images × 8 degradations = 240 queries, stamped TEST SAMPLE.
- Negatives: 181 images from fact-checks published 2019–2022.
- Held-out guarantee and leakage checks: negatives come from an earlier window; near-copies of archive items
  (hash distance ≤ 4) removed automatically. Seed: `[fill in]`.

## 3. Baselines

Baseline: rank archive items by the smaller of the pHash and dHash distances and count a match at distance
≤ 8 (the pipeline's own hash rule); no ORB, no mirror search. `eval/run_eval.py` runs it on the same
queries and negatives and reports it under `baseline`.

| System | Recall@1 | Recall@5 | False strong rate on negatives |
|---|---|---|---|
| pHash/dHash only | `[fill in]` | `[fill in]` | `[fill in]` |
| Full pipeline | 95% | 96% | up to 4.4% (8 of 181, pending human review) |

## 4. Results

Per degradation, recall@1: JPEG 100%, half size 97%, 70% crop 87%, caption 97%, screenshot 93%, rotation 100%,
mirror 100%, WhatsApp-style 90%. Wrong match 1%. Average query 1.5 s (about 20 s before the LSH shortlist).

Confidence intervals: Wilson 95% intervals, computed by `eval/run_eval.py` for every rate (`*_ci`):
`[fill in: 95% intervals per slice]`. Ablations: `[fill in: without boilerplate suppression,
without the spread check, without mirror search]`.

Language slices (caption and claim matching on the organisers' synthetic claims): `[fill in: precision, recall,
F1 and abstention rate for en and pcm, then others]`.

## 5. Human-in-the-loop impact

`[fill in: time to trace N cases with and without Ẹ̀rí; agreement of reviewer decisions with Ẹ̀rí's top candidate;
matches per 1,000 queries that needed review]`

## 6. Robustness

Covered: the 8 degradations above. Not yet covered: heavy edits, collages, large overlays, AI-regenerated images,
real WhatsApp re-shares (`[fill in: real pairs test, 5–10 viral copies against their originals]`), low bandwidth
(`[fill in: Telegram on a slow connection]`).

## 7. Usability and accessibility testing

`[fill in: participants (consented), tasks, findings; WCAG check of the review screen]`

## 8. Failure cases

`[fill in: 3–5 real failures with screenshots (TEST SAMPLE copies only), why they failed, what was tried]`

## 9. Reproducibility

```bash
python -m eri.cli build --manifest data/manifest.csv --images data/images --archive data/archive
python -m eval.run_eval --archive data/archive --images data/images \
    --negatives data/negatives_src/images --sample 30
```

Environment: `[fill in: OS, Python version, CPU]`. Runtime: `[fill in]`.

## 10. Conclusion and next steps

`[fill in]`. Real-world validation needs a partner fact-checking organisation, outlet permissions and a larger
set of real viral copies paired with their originals.
