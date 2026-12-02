# Evaluation report: Ẹ̀rí

> Organisers' template: `docs/05_templates/EVALUATION_REPORT_TEMPLATE.md`. This file is the "Evidence" item of
> the submission package (metrics with test-set description, screenshots or recording, failure cases).
> Numbers below are from the seed-0 run, negatives reviewed by the team on 2 Dec 2026; replace them with the final run before 13 December 2026.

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
  (hash distance ≤ 4) removed automatically. Seed: 0.

## 3. Baselines

Baseline: rank archive items by the smaller of the pHash and dHash distances and count a match at distance
≤ 8 (the pipeline's own hash rule); no ORB, no mirror search. `eval/run_eval.py` runs it on the same
queries and negatives and reports it under `baseline`.

| System | Recall@1 | Recall@5 | False match rate on negatives |
|---|---|---|---|
| pHash/dHash only | 33% (27–39%) | 33% | 1.1% (0–4%), on all 181 before review |
| Full pipeline | 95% (92–97%) | 96% | 2.3% (0.9–5.8%), of which strong 0.6% (0.1–3.2%), on 174 after review |

Negatives: 181 fact-check images from 2019–2022 (7 near-copies of archive items left out automatically).
Before review the pipeline reported 8 `strong` and 3 `possible`. Human review (team, 2 Dec 2026): 7 of
the 8 `strong` were the same photo reused in a later fact-check, years apart and often by another
outlet (e.g. a 2020 photo of an Ondo candidate reused in 2024; PVC photos from 2021–2022 reused in 2026),
so they are correct matches and were removed from the negatives. 1 `strong` was wrong: 168 matched points
concentrated in 8% of the image, consistent with a shared element such as a logo or header. All 3
`possible` were wrong: 0 matched points, flagged on hash distance 6–8 alone. On the remaining 174
negatives: false strong rate 0.6% (1 of 174, 95% CI 0.1–3.2%); false match rate 2.3% (4 of 174,
0.9–5.8%). The baseline's 1.1% (0–4%) was measured on all 181 before review.

## 4. Results

30 queries per degradation, 240 in all. Recall@1 with Wilson 95% interval; baseline = pHash/dHash only.

| Degradation | Recall@1 (95% CI) | Recall@5 | Found | Wrong match | Baseline recall@1 (95% CI) | Baseline recall@5 |
|---|---|---|---|---|---|---|
| JPEG quality 35 | 100% (89–100%) | 100% | 100% | 0% | 100% (89–100%) | 100% |
| Half size | 97% (83–99%) | 100% | 97% | 3% | 100% (89–100%) | 100% |
| 70% centre crop | 87% (70–95%) | 87% | 87% | 3% | 0% (0–11%) | 0% |
| Caption bar | 97% (83–99%) | 97% | 97% | 0% | 23% (12–41%) | 23% |
| Phone screenshot frame | 93% (79–98%) | 93% | 93% | 3% | 0% (0–11%) | 0% |
| 5° rotation | 100% (89–100%) | 100% | 100% | 0% | 30% (17–48%) | 30% |
| Mirror | 100% (89–100%) | 100% | 100% | 0% | 10% (3–26%) | 10% |
| WhatsApp-style | 90% (74–97%) | 90% | 90% | 0% | 0% (0–11%) | 0% |
| **All** | 95% (92–97%) | 96% | 95% | 1% | 33% (27–39%) | 33% |

Average query 0.73 s, max 7.71 s over 421 queries (the first query builds the descriptor index); about 20 s
before the LSH shortlist.

Confidence intervals: Wilson 95% intervals, computed by `eval/run_eval.py` for every rate (`*_ci`), shown in
the table above. Ablations: `[fill in: without boilerplate suppression,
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

- Shared element, not the same photo: 168 matched points packed into 8% of the archive image (the
  spread minimum) produced a wrong `strong`. Likely an INEC logo or website header appearing in too few
  archive images to be removed as boilerplate.
- Hash-only `possible`: three unrelated images flagged on hash distance 6–8 with 0 matched points, one
  only after mirroring. Likely flat graphics or plain backgrounds.
- Thresholds were not changed on these cases, to avoid tuning on the test set. Candidate fixes for
  after submission: a higher spread minimum for `strong`, and a stricter hash-only rule.

No screenshots of these cases: they are real published images, and test copies are never published
(AGENTS.md rule 10). The failures are described in text; screenshots and the demo use synthetic scenes only.

## 9. Reproducibility

```bash
python -m eri.cli build --manifest data/manifest.csv --images data/images --archive data/archive
python -m eval.run_eval --archive data/archive --images data/images \
    --negatives data/negatives_src/images --sample 30 --seed 0
```

Environment: Linux 6.18 under WSL2 (Windows), Python 3.14.4, Intel Core i5-7300U @ 2.60 GHz. Runtime: 0.73 s mean per query, 7.71 s max (421 queries);
total wall time `[fill in]`.

## 10. Conclusion and next steps

`[fill in]`. Real-world validation needs a partner fact-checking organisation, outlet permissions and a larger
set of real viral copies paired with their originals.
