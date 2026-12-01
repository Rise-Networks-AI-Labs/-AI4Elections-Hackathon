# Evaluation Report: Ẹ̀rí

> The figures below come from the team's run, as reported in `README.md` and `docs/model_card_v0.1.docx` A6. **Confirm each one against `data/eval_results.json` before submission.**

1. **Objective and success criteria**

   Find the original archive item for a re-shared election image. The targets are:
   - high recall@5 across common re-share edits;
   - zero `strong` matches on images that are not in the archive;
   - an answer in seconds.

   Track 1 criteria are in `track1_information_integrity.md`. Per-language precision and recall do not apply to image matching. Caption/claim matching is not built.

2. **Test data**
   - **Archive:** 736 images from 636 articles, from 4 outlets, 2023-01-01 to 2026-11-27.
   - **Positive queries:** a seeded random sample of 30 archive images × 8 synthetic degradations (`eval/degrade.py`), giving 240 queries. Every query is stamped `TEST SAMPLE`. The degradations are:
     - `jpeg35`: JPEG quality 35;
     - `half`: half size;
     - `crop70`: 70% centre crop;
     - `caption`: a caption bar added;
     - `screenshot`: a phone screenshot frame;
     - `rotate5`: a 5° rotation;
     - `mirror`: flipped;
     - `whatsapp`: 80% crop, then caption, then 0.6× scale, then JPEG quality 25.
   - **Negatives:** 188 images from the same outlets' fact-checks published 2019–2022, before the archive window.
   - **Leakage checks:** near-copies of archive items (hash distance ≤4) are excluded automatically. 7 were removed, leaving 181.
   - **Held-out status:** the archive is not held out, because positives are degraded copies of archive items by design.

3. **Baselines**

   pHash/dHash-only nearest neighbour: [fill in]. Not yet run.

4. **Results**

   | Metric | Value | Test set | Notes |
   |---|---|---|---|
   | recall@1 (all) | 95% | 240 queries | Per degradation: jpeg35 100%, half 97%, crop70 87%, caption 97%, screenshot 93%, rotate5 100%, mirror 100%, whatsapp 90% |
   | recall@5 (all) | 96% | 240 queries | |
   | Wrong match first | 1% | 240 queries | A different archive item ranked first |
   | Negatives `possible` | 3 / 181 | negatives | Hash distance 6–8 only, no geometric inliers |
   | Negatives `strong` | 8 / 181 (up to 4.4%) | negatives | 47–358 inliers and 8–46% spread. These look like the same photo reused in a later fact-check; each pair still needs human review |
   | Mean seconds per query | 1.5 s | 240 queries | About 20 s before the descriptor shortlist |

   **Confidence intervals (Wilson 95%):** [fill in].

   **Ablation:** without boilerplate suppression and the spread check, every negative matched some archive image, because outlets repeat logos and banners. Both were added in v0.3.

5. **Human-in-the-loop impact**
   - Reviewer time saved: [fill in; no timed user test yet].
   - Alerts per 1,000 records: not applicable.
   - Agreement with human labels: [fill in after review of the 8 strong negatives].

6. **Robustness**
   - **Tested:** compression, resizing, cropping, captions, screenshots, rotation, mirroring, and WhatsApp-style combinations.
   - **Not tested:** heavy edits, collages, large overlays, AI-regenerated images, real (non-synthetic) WhatsApp copies, and low-bandwidth use.
   - Typos, paraphrase and code-switching do not apply to image matching.

7. **Usability/accessibility testing**

   [fill in, or state plainly that no fact-checker was able to test before submission.] The bot reply is plain text. No WCAG audit has been done because there is no web UI.

8. **Failure cases**
   - Heavy crops (crop70 recall@1 87%) and WhatsApp-style copies (90%) lose the most features.
   - Look-alike synthetic scenes reach 12–14 inliers. That is `possible`, never `strong`, which the test suite enforces.
   - Fixed: logo and banner matches on every negative, by boilerplate suppression plus the spread check.

9. **Reproducibility**

   ```bash
   python -m eri.collect --since 2023-01-01 --max-articles 300 --out data
   python -m eri.collect --outlets cdd,icir,roundcheck,dubawa --since 2019-01-01 --until 2022-12-31 \
       --max-articles 150 --out data/negatives_src
   python -m eri.cli build --manifest data/manifest.csv --images data/images --archive data/archive
   python -m eval.run_eval --archive data/archive --images data/images \
       --negatives data/negatives_src/images --sample 30
   ```

   - Results are written to `data/eval_results.json`.
   - Seed: the `run_eval` default `--seed` [fill in: value used].
   - Environment: Python 3.11; see `requirements.txt`.
   - Runtime: [fill in].
   - The synthetic test suite runs with `pytest -q`. CI runs ruff and pytest.

10. **Conclusion and next steps**

    Image provenance matching works on common re-share edits in a 736-item archive, with no confirmed false `strong` matches so far. Before a real setting, the following need validating:
    - human review of the 8 strong negatives;
    - a larger sample, with confidence intervals and the hash-only baseline;
    - a real-pairs test: viral copy versus original, for 5–10 real fact-checks;
    - timed checks with fact-checkers;
    - look-alike scene tests on real images.
