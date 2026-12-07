# Ẹ̀rí

> Shows Nigerian fact-checkers where a viral election photo was published before, even after it has been cropped,
> captioned or flipped. **Track:** 1 | **Team:** Ẹ̀rí | **Status:** Prototype

### **[Try it live: eri-topx.onrender.com](https://eri-topx.onrender.com)**

No account needed: press **Continue as guest**. The site sleeps when nobody is using it, so the first visit may take
about a minute to load.

![A flipped copy of a photo beside the archive image, with numbered matched points](docs/images/result-desktop.jpg)

*Result for a flipped test photo. Photo: Asokeretope, Wikimedia Commons, CC BY 4.0; resized, and the copy flipped and
stamped TEST SAMPLE.*

**Contents:** [Problem](#problem) · [What it does](#what-it-does-and-does-not-do) · [Demo](#demo) ·
[Quick start](#quick-start) · [Commands](#commands) · [Data](#data) · [How it works](#how-it-works) ·
[Results](#results) · [Safety](#safety-privacy-and-limitations) · [Languages](#accessibility-and-languages) ·
[Put it online](#put-it-online) · [Documentation](#documentation) · [Team](#team-and-contributions) ·
[Licence](#licence-and-acknowledgements)

## Problem

Old photos come back at every Nigerian election with new captions. Photos shared as thugs disrupting the 2024 Edo
election were [from the 2019 and 2023 elections](https://factcheck.thecable.ng/fact-check-images-alleging-disruption-of-edo-election-are-from-2019-2023-polls).
Such posts can keep voters at home or provoke clashes while the source is still being traced.

Fact-checkers trace these photos by hand, election after election. The copies are usually cropped, captioned or
compressed, and there is no shared, searchable memory of what has already been traced.

Ẹ̀rí ("evidence" in Yoruba) is built for fact-checkers in election-day situation rooms. It answers problem statement
**1B (claim matching)**, extended to images, and follows **1D**'s principle of giving no fake/real verdict. See the
[Track 1 brief](https://github.com/Rise-Networks-AI-Labs/-AI4Elections-Hackathon/blob/main/docs/01_technical_briefs/track1_information_integrity.md)
and our [problem statement](docs/PROBLEM_STATEMENT.md).

## What it does (and does not do)

**Core features**

- **Finds the earlier photo** after cropping, captions, screenshots, compression, small rotations or flipping.
- **Shows the evidence side by side:** numbered matched points, the source, the date and a link to the original page.
- **Keeps each signal separate:** matched points, spread, hash distance and mirroring. There is no combined score.
- **Matches captions and claims** in English, Nigerian Pidgin or a mix of both, against a set of known claims.
- **Leaves the decision to a person.** A reviewer confirms or rejects. Confirmed photos join the archive under the
  reviewer's name, so the next copy is found directly, and every decision is logged.
- **Works on phones and computers**, in English or Pidgin, light or dark, on the web or through a Telegram bot.
- **Can be tried by anyone** as a guest, on a sample archive of openly licensed photos.

**It does NOT**

- say that an item is true, false, fake or genuine, or allege fraud. The labels are only Strong match, Possible match
  and Not found;
- treat "Not found in archive of N items" as a sign that an item is new or authentic;
- recognise faces, monitor private groups, or post, report or remove anything;
- connect to INEC, IReV or any live electoral system;
- handle video or result sheets. Neither is built.

Every report carries this note: **This tool reports evidence. A person decides.**

## Demo

- **Live site:** <https://eri-topx.onrender.com>
- **Video (3 minutes or less):** `[fill in: link]`

**Try this in two minutes**

1. Open the site, press **Try it as a guest**, then **Continue as guest**.
2. Under "No photo? Try one of these", choose **Flipped**. Compare the numbered points on the two pictures.
3. Press **Confirm candidate 1** or **None of these match**. On the sample archive this is practice.
4. Go back to **Check** and choose **Not in the archive** to see how Ẹ̀rí reports finding nothing.
5. Open **A caption or claim** and enter: `Dem don move voting go next week for Kano LGA-2`
6. Switch to Pidgin with the globe at the top right.

<img src="docs/images/result-phone.jpg" width="280" alt="The same result on a phone, with the decision buttons at the bottom">

The live site searches 24 sample photos, not the team's fact-check archive, and compares captions by wording only. The
[results](#results) below were measured on the full setup. In one test on 7 December 2026, the sample photos took about
1 second each and an uploaded photo took 4 seconds.

## Quick start

You need Git and Python 3.11 or later. No keys or accounts are needed.

```bash
git clone https://github.com/Jacobi100/Eri-AI4Elections.git && cd Eri-AI4Elections
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m eri.demo serve
```

**Expected result:** it builds the sample archive in `data/demo` and prints an address. Open it and press **Continue as
guest**. It also prints a one-time reviewer key and the folder holding the four test photos.

**Tested on:** Ubuntu 26.04 (WSL2) with Python 3.14.4. CI runs the tests on Ubuntu with Python 3.11.

For caption matching by meaning as well as wording, download the language model once (about 470 MB):

```bash
python -m eri.claims download
```

## Commands

**Run the full app with your own archive**

```bash
cp .env.example .env                    # set reviewer keys and a session secret; never commit .env
uvicorn eri.api.main:app --reload       # landing page at /, review screen at /app, API docs at /docs
python -m eri.bot                       # Telegram bot; needs the API running and a bot token
python -m eri.retention                 # deletes uploads older than 24 hours; schedule it hourly
```

**Build and search an archive**

```bash
python -m eri.collect --since 2023-01-01 --max-articles 300 --out data --dry-run   # list only; then without --dry-run
python -m eri.cli build --manifest data/manifest.csv --images data/images --archive data/archive
python -m eri.cli query path/to/photo.jpg --archive data/archive
python -m eri.claims query "Dem don move voting go next week"
```

**Test and evaluate**

```bash
pytest -q                               # offline; uses only synthetic and openly licensed images
ruff check .
python -m eval.run_claims_eval          # caption matching per language
python -m eval.run_eval --archive data/archive --images data/images \
    --negatives data/negatives_src/images --sample 30      # needs a collected archive
```

| Setting in `.env` | What it is for |
|---|---|
| `ERI_REVIEWER_KEYS` | `name:key` pairs for reviewers. Use long random keys |
| `ERI_SESSION_SECRET` | Signs the sign-in cookie |
| `ERI_ARCHIVE`, `ERI_UPLOADS`, `ERI_MODELS` | Where the archive, uploads and language model are kept |
| `TELEGRAM_BOT_TOKEN`, `ERI_BOT_USERS` | The Telegram bot and who may use it |
| `ERI_PUBLIC_URL` | Lets bot replies link to the report on the web |
| `ERI_GUESTS` | `1` allows guests, on the sample archive only |

The [guide](docs/GUIDE.md) covers collecting, the API, the Telegram bot and the review screen in detail.

## Data

| Dataset | Source and licence | Type | In this repository? |
|---|---|---|---|
| Fact-check archive: 736 images from 636 articles | Public pages of 4 Nigerian fact-checking outlets; images belong to the outlets | Public | No. Private to the team |
| Sample archive: 24 photos, plus 4 test photos | Wikimedia Commons, open licences, credited in `eri/demo/*.csv` | Public | Yes |
| Known claims: 207 texts in 16 families | Organisers' synthetic pack, CC BY 4.0; true/false labels removed | Synthetic | Yes |
| Caption test texts | Written by the team with AI help | Synthetic | Yes, `eval/claims/` |

**No voter data, no biometrics and no live-system data.** Published photos can show people; Ẹ̀rí does not identify them.
The archive keeps image fingerprints, small thumbnails, links and dates, not the original images. See the
[datasheet](docs/DATASHEET.md).

## How it works

```mermaid
flowchart LR
  U[Fact-checker] --> W[Web app or Telegram bot]
  W --> A[API]
  A --> P[Photo matcher]
  A --> C[Caption matcher]
  P --> D[(Archive)]
  C --> K[(Known claims)]
  P --> R[Report: evidence only]
  C --> R
  R --> H{Reviewer decides}
  H -->|confirms a photo| D
  H --> L[(Audit log)]
```

**Photos**

1. **Shortlist.** In archives of more than 100 items, distinctive points (ORB features) and image fingerprints
   (pHash, dHash) pick the likely candidates.
2. **Compare.** Points on the two pictures are paired, then checked to see whether one picture could really be a crop,
   resize or rotation of the other. A flipped copy is tried too.
3. **Guard against lookalikes.** Logos and banners shared by many archive images are ignored, and the matched points
   must cover at least 8% of the archive image.

| Label | Rule |
|---|---|
| Strong match | At least 25 matched points and 8% spread |
| Possible match | At least 12 matched points and 8% spread, or hash distance of 8 or less |
| Not found | Everything else |

**Captions.** Wording similarity (character TF-IDF) is combined with meaning similarity from
`paraphrase-multilingual-MiniLM-L12-v2`, which runs on the same machine. Both are shown. When the match is weak, Ẹ̀rí
says it found no close match.

**Built with** Python, FastAPI, OpenCV, SQLite, scikit-learn and ONNX Runtime. The pages are plain HTML, CSS and a
little JavaScript, and the app pages work without JavaScript. No photo or text is sent to an outside AI service.

| Folder | What is in it |
|---|---|
| `eri/matcher/` | Photo matching and the archive |
| `eri/claims/` | Caption and claim matching |
| `eri/api/`, `eri/web/`, `eri/bot/` | API, web app and Telegram bot |
| `eri/collect/`, `eri/demo/` | Archive collector and sample archive |
| `eval/`, `tests/` | Evaluation and tests |

The [model card](docs/MODEL_CARD.md) has the full method.

## Results

| Metric | Value (95% interval) | Test set | Notes |
|---|---|---|---|
| Photos: right original ranked first | **95%** (92–97%) | 240 altered copies of 30 archive images | Fingerprints alone: 33% (27–39%) |
| Photos: WhatsApp-style copies | 90% (74–97%) | 30 of those copies | Cropped, captioned, shrunk and compressed |
| Photos: wrong Strong match | 0.6% (0.1–3.2%) | 174 images not in the archive | 1 of 174 |
| Photos: any wrong match | 2.3% (0.9–5.8%) | Same 174 images | 4 of 174 |
| Photos: search time | 0.73 s on average | 421 searches of 736 images, on a laptop | Slowest 7.71 s, the first search |
| Captions: right claim found, all | **94%** (87–98%) | 72 synthetic rewordings of 8 held-out families | Wording alone: 83% (73–90%) |
| Captions: English | 96% (86–99%) | 48 of those | |
| Captions: Nigerian Pidgin | 88% (64–96%) | 16 of those | |
| Captions: mixed English and Pidgin | 100% (68–100%) | 8 of those | Very small test |
| Captions: unseen claims wrongly matched | 7% (1–30%) | 15 synthetic claims | 1 Possible match, no Strong match |

These tests are small, and the altered copies were made by software, not collected from WhatsApp. Real results could
differ. The weakest photo case is a 70% centre crop, at 87%. Before the false-match rates were calculated, the team
reviewed the 8 Strong matches among 181 candidate images and removed 7 that were the same photo reused later. The
[evaluation report](docs/EVALUATION_REPORT.md) has every slice, the failure cases and how to repeat the tests.

## Safety, privacy and limitations

- **People decide.** Only the person who submitted an item can confirm or reject it, once. Nothing joins the
  fact-check archive without a named reviewer.
- **Short storage.** Uploads are deleted after 24 hours by a scheduled job. A confirmed photo leaves only its
  fingerprint, thumbnail and source details in the archive.
- **Guests stay separate.** They use only the sample archive and see only their own checks, which are deleted after
  24 hours or when they sign out.
- **Protected for public use.** There are limits on checks and sign-in attempts, size checks on uploads, signed
  cookies and strict browser security rules.
- **INEC and IReV addresses are blocked** in the collector's code.

**Main limits:** it can only find what is in its archive; a shared logo or a plain background can cause a wrong match;
and no outside fact-checker has tested it yet. Hashed credentials, encrypted storage and a second review are needed
before any real-world pilot. See [safety and limitations](docs/SAFETY_AND_LIMITATIONS.md).

## Accessibility and languages

| | Status |
|---|---|
| English | Web app, bot and caption matching |
| Nigerian Pidgin | Web app, bot and caption matching. Bot replies were reviewed by a team member on 5 December 2026; the web pages are a draft awaiting native-speaker review |
| Hausa, Igbo, Yoruba | Not supported or tested yet |
| Screens | Every page checked from 320 to 1600 px wide, light and dark, in a test browser |
| WCAG 2.2 AA | Not formally checked yet. The app is designed for keyboard use and follows the device's reduced-motion setting |
| Slow connections | App pages load about 30 KB of CSS, 10 KB of scripts and up to four fonts of about 36 KB, before any photos. The Telegram bot replies in plain text |

## Put it online

`render.yaml` sets up a public site on [Render](https://render.com) with the sample archive and guest access only. The
fact-check archive, reviewer keys and the Telegram bot stay off it.

1. Merge to `main` and wait for CI to pass.
2. In Render, choose **New > Blueprint**, select this repository, then **Deploy Blueprint**. No secrets need typing in.
3. When it is live, open the address and press **Continue as guest**.

Later merges go live once CI passes. The free plan sleeps after 15 minutes without visitors, so open the site a few
minutes before a demo. Limits and other details are in the [guide](docs/GUIDE.md#public-site-limits).

## Documentation

| Document | What it covers |
|---|---|
| [Problem statement](docs/PROBLEM_STATEMENT.md) | The brief, the user and the need |
| [Model card](docs/MODEL_CARD.md) | Method, evaluation, limits and oversight |
| [Safety and limitations](docs/SAFETY_AND_LIMITATIONS.md) | Rules, risks and privacy |
| [Datasheet](docs/DATASHEET.md) | The archive and other data |
| [Evaluation report](docs/EVALUATION_REPORT.md) | Tests, results and failure cases |
| [Guide](docs/GUIDE.md) | Collector, API, Telegram bot and review screen |
| [Submission checklist](docs/SUBMISSION_CHECKLIST.md) | What is done and what is left |
| [AGENTS.md](AGENTS.md) | Rules for contributors and AI agents |

## Team and contributions

| Name | Role | GitHub |
|---|---|---|
| Mustopha Hammed | Team lead | [Alimusy](https://github.com/Alimusy) |
| EL Mustapha Abimbola | Team member | [Jacobi100](https://github.com/Jacobi100) |

Built for the Rise Networks [#AI4Elections Hackathon 2026](https://github.com/Rise-Networks-AI-Labs/-AI4Elections-Hackathon).
It is a prototype and is not approved for operational electoral use.

## Licence and acknowledgements

Code: MIT, see [LICENSE](LICENSE). Documentation: CC BY 4.0. Images in the fact-check
archive belong to their publishers and are never redistributed. The organisers' synthetic data is CC BY 4.0 (AI4Elections Hackathon 2026, Rise Networks);
its claims are in `eri/claims/known_claims.csv` without their labels. The claim-matching embedding model,
`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, is Apache-2.0 and is downloaded, not
redistributed.

The landing page photos in `eri/web/static/img/` and the sample archive's in `eri/demo/photos/` are not covered by the MIT licence. Each keeps its own licence, listed with
its author and source in `eri/web/landing.py` (and the page's Questions section) or `eri/demo/*.csv`. All were resized and some cropped.

AI assistance: parts of the code, research and documentation were produced with the help of Claude, an AI
assistant made by Anthropic, under the team's direction. The team reviewed and tested all of it and takes
responsibility for the submitted work. The claim evaluation texts in `eval/claims/` (including the Nigerian
Pidgin drafts) were drafted with Claude and are corrected by a native speaker before any result is reported.
