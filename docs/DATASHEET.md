# Datasheet: Ẹ̀rí fact-check image archive

1. **Motivation**

   The archive gives fact-checkers a shared memory of Nigerian election media that has already been fact-checked, so recycled content can be recognised faster. It was created by Team Ẹ̀rí for the #AI4Elections Hackathon 2026. It has no other funder.

2. **Composition**
   - **Records.** Each record is one image from a published fact-check article. The archive (`eri/matcher/archive.py`, table `items`) stores:
     - `source_url`, `outlet`, `published`, `title`, `description`. Titles and descriptions have outlet verdict labels removed by `strip_verdict`; descriptions are capped at 199 characters and prefer a "Claim:" line.
     - pHash and dHash (64-bit hex), plus width and height.
     - `status`, `reviewer`, `verdict`, `added_at`.
     - ORB features in a per-item `.npz` file.
   - **Collector manifest.** `data/manifest.csv` has the columns `file, source_url, outlet, published, title, description, image_url, election`. `election` is a guessed tag such as `osun-2026`.
   - **Counts.** 736 images from 636 articles:
     - Dubawa: [fill in]
     - CDD Fact Check: [fill in]
     - FactCheckHub (ICIR): [fill in]
     - RoundCheck: [fill in]
   - **Labels.** There are no training labels. `status` and `verdict` are review fields set by people; they are not model outputs.
   - **Missing data.** Some articles have no description or a blank date.
   - **Data type.** The images are public, published by the outlets.
   - **Personal or sensitive data.** Faces of private people may appear. No identification is done and no face data is stored. Some images show violence, disorder or alleged vote buying.
   - **Evaluation negatives.** Separate from the archive: 188 images from the same outlets' fact-checks published 2019–2022. Near-copies of archive items are removed, leaving 181.

3. **Collection process**
   - **Sources.** The public WordPress REST API of each outlet (`eri/collect/sources.py`): dubawa.org, cddfactcheck.org, factcheckhub.com and roundcheck.com.ng.
   - **TheCable Fact Check** answers with a Cloudflare 403. It was skipped, not worked around.
   - **Sampling.**
     - Search by election terms, then keep only articles whose link or title contains an election word.
     - Take images from the article body and the featured image only.
     - Skip logos, icons, share buttons, adverts and related-post blocks.
     - Skip images under 200 px on a side.
     - Skip near-duplicates (pHash distance ≤4).
   - **Politeness** (`eri/collect/http.py`):
     - one request at a time, with a random 2–3 s pause;
     - never faster than robots.txt `Crawl-delay`, and nothing is fetched if robots.txt can't be read;
     - user agent `EriResearchPrototype/0.1 (+https://github.com/Jacobi100/Eri; #AI4Elections hackathon)`;
     - INEC/IReV domains blocked in code.
   - **Time frame.** Articles published 2023-01-01 to 2026-11-27. Negatives are from 2019–2022.
   - **Permissions.** These are public pages. Outlet permission requests: [fill in: status]. The images are copyrighted by their publishers or photographers.

4. **Preprocessing**
   - Images are converted to RGB, normalised so the longest side is at most 800 px for features, then fingerprinted (pHash, dHash, ORB).
   - Boilerplate descriptors (seen in ≥5%, and at least 3, of a sample of up to 150 images) are removed at build time.
   - Verdict labels are stripped from text by `eri/wording.py`.
   - No anonymisation is needed for metadata, which holds no personal data about users.

5. **Uses**
   - **Intended:** provenance search for fact-checkers, and evaluation of the matcher.
   - **Must not be used for:**
     - training face or person recognition;
     - profiling people;
     - publishing or redistributing the original images;
     - claiming that any item is true or false.

6. **Distribution**
   - The archive is **not distributed**. Images, the database and features live under `data/`, which is gitignored, on team machines only.
   - The code is MIT licensed. Anyone can rebuild the archive with `python -m eri.collect` followed by `python -m eri.cli build`.
   - Versioning: the archive's `meta` table records the last-updated date, and every report shows it.
   - Checksums: [fill in, or "not provided"].

7. **Maintenance**
   - **Owner:** Team Ẹ̀rí during the hackathon. Afterwards, possibly a fact-checking partner under a written agreement.
   - **Updates:** re-run the collector, which is resumable, then rebuild.
   - **Error reports and removal requests:** to the team lead [fill in: contact].
   - **Retention:** uploads are deleted after 24 h (`eri/retention.py`). Synthetic test copies are stamped `TEST SAMPLE`, kept local and never committed (gitignored).

8. **Known limitations and biases**
   - Only content that fact-checkers chose to cover is present.
   - It comes from 4 outlets and is mostly in English.
   - It is concentrated on a few recent state elections, such as Ekiti and Osun 2026 [fill in: full list].
   - Screenshots of social posts are over-represented compared with original photographs.
   - Outlet logos, banners and verdict stamps recur and had to be filtered out.
   - There is no coverage data by gender, disability or region.
   - Synthetic degradations are not the same as real WhatsApp copies.
