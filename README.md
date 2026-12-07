# Ẹ̀rí

Ẹ̀rí ("evidence" in Yoruba) helps Nigerian fact-checkers find where a viral election image came from.
You give it an image, and it searches an archive of media from published fact-checks. It reports what
it found: the closest candidates, their source and date, and each matching signal separately. You can also
give it a text (a caption, a forwarded message, a claim, in English or Nigerian Pidgin) and it shows which
known claims the text most resembles.

**This tool reports evidence. A person decides.** It never says an item is true, false, fake or genuine.
"Not found" means "not found in archive of N items". It does not mean the item is new or authentic.

**Track:** 1, AI and Trustworthy Electoral Information (problem statement 1B, claim matching, extended to
images; no fake/real verdicts, as in 1D) | **Team:** Ẹ̀rí | **Status:** Prototype

Built for the Rise Networks #AI4Elections Hackathon 2026. Rules for contributors and AI agents are in
`AGENTS.md`.

## Documentation

| Document | What it covers |
|---|---|
| [Problem statement](docs/PROBLEM_STATEMENT.md) | Which brief, which user, which pain |
| [Model card](docs/MODEL_CARD.md) | What the matcher does, evaluation, limits, oversight |
| [Safety and limitations](docs/SAFETY_AND_LIMITATIONS.md) | Rule compliance, risk register, privacy |
| [Datasheet](docs/DATASHEET.md) | The fact-check image archive and other data used |
| [Evaluation report](docs/EVALUATION_REPORT.md) | Test sets, baselines, results, failure cases |
| [Submission checklist](docs/SUBMISSION_CHECKLIST.md) | What is left before 13 December 2026 |

These follow the organisers' templates in
[Rise-Networks-AI-Labs/-AI4Elections-Hackathon](https://github.com/Rise-Networks-AI-Labs/-AI4Elections-Hackathon).
`docs/model_card_v0.1.docx` is the earlier combined draft.

## Status

Prototype. Image matching, caption and claim matching, the evaluation tools, the 24-hour upload deletion
job, a review API, the archive collector and a Telegram bot (photos and text; private chats, allow-listed
reviewers; replies in English or Nigerian Pidgin; Confirm and Reject buttons) and a web review screen
(`/app`: side-by-side evidence with matched points, decisions, reports list, English or Pidgin), with a public
landing page at `/`, are in the repository. Video is not built yet. The
EC8A comparator was dropped for the submission.

Claim matching searches the organisers' 207 synthetic claims (16 claim families). On 72 synthetic test
rewordings of 8 held-out families, the right claim was the top match (as `strong` or `possible`) in 94%
(95% CI 87–98%): English 96% (86–99%, n = 48), Nigerian Pidgin 88% (64–96%, n = 16), mixed English–Pidgin
100% (68–100%, n = 8). Wording similarity alone reached 83% (73–90%). No test query got a wrong `strong`.
Of 15 unseen claims, 14 were `not_found`; one Pidgin claim got `possible`. The test texts are synthetic and
small, so each figure could be well off; see `docs/EVALUATION_REPORT.md`.

First measurement on the real archive (736 images from 636 articles, 4 outlets, since 2023-01-01):
a seeded sample of 30 images, each put through the 8 test degradations (240 queries). The right
original was the top candidate in 95% of queries (87–100% per degradation) and in the top 5 in 96%.
A different archive item came first in 1%. A query takes 0.73 s on average. Recall@1 is 95% (95%
confidence interval 92–97%), against 33% (27–39%) for a pHash/dHash-only baseline on the same queries.

Negatives (181 fact-check images from 2019–2022, not in the archive): before review the pipeline
reported 8 `strong` and 3 `possible` matches. The team reviewed each pair: 7 of the 8 `strong` were the
same photo reused in a later fact-check, so they are correct matches and were removed. On the remaining
174 negatives the false strong rate is 0.6% (1 of 174, 95% CI 0.1–3.2%) and the false match rate is 2.3%
(4 of 174, 0.9–5.8%). The sample is small, so every figure here could be several points off.

## Quick start: try it on a sample archive

The team's fact-check archive is private, because its images belong to the outlets. To try Ẹ̀rí without it
(Python 3.11 or later):

```bash
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m eri.demo serve
```

It builds an archive of 24 openly licensed photos of Nigeria from Wikimedia Commons in `data/demo`, starts the app
and prints an address. Open it and press **Continue as guest**. It also prints a one-time reviewer key and a folder of four photos to check: cropped, flipped, a
screenshot, and one that is not in the archive. Each result shows the photo's real photographer, page and the date
it was uploaded to Commons. The results in this README were measured on the private archive, not on this sample.
Captions are compared by wording only until you run `python -m eri.claims download`.

## Setup

```bash
python3.14 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then set real reviewer keys; never commit .env
python -m eri.claims download   # once: the claim-matching embedding model, about 470 MB, into data/models
pytest -q
ruff check .
```

## Building the archive

The collector reads public election fact-checks through each outlet's public WordPress REST API and
saves the images from the article body. Everything it writes goes under `data/`, which is gitignored.
Downloaded images are never committed or published.

```bash
# 1. See what would be collected. Lists articles and counts per outlet; downloads nothing.
python -m eri.collect --outlets dubawa,cdd,icir,thecable,roundcheck --since 2023-01-01 \
    --max-articles 300 --out data --dry-run

# 2. Collect. Writes data/manifest.csv, data/images/<outlet>/ and data/collect_state.json.
python -m eri.collect --outlets dubawa,cdd,icir,thecable,roundcheck --since 2023-01-01 \
    --max-articles 300 --out data

# 3. Build the archive from the manifest. Each item gets a 320 px JPEG thumbnail.
python -m eri.cli build --manifest data/manifest.csv --images data/images --archive data/archive

# An archive built before thumbnails existed: write the missing ones (nothing else changes).
python -m eri.cli thumbs --images data/images --archive data/archive
```

How the collector behaves:

- **Polite.** One request at a time, a random 2–3 s pause between requests, and never faster than a
  site's robots.txt `Crawl-delay`. Dubawa asks for 60 s, so collecting from Dubawa takes hours. The
  user agent identifies the research prototype. INEC and IReV domains are blocked in code.
- **Resumable.** `data/collect_state.json` records the articles and images already handled, so you can
  stop with Ctrl+C and rerun the same command to continue. To collect more, raise `--max-articles`.
- **Filtered.** It keeps only articles whose URL or title contains an election word. From those it
  keeps body images and the featured image only, dropping logos, icons, share buttons, ads, related-post blocks, images under
  200 px on either side, and near-duplicates.
- **No verdict labels.** Outlet labels such as "False!" or "FACT-CHECK:" are removed from titles and
  descriptions. The summary counts rows that still have a verdict word mid-title, for a person to review.
- **FactCheckHub** is collected from factcheckhub.com, ICIR's fact-checking site (outlet key `icir`).
- **Skipped outlet.** TheCable Fact Check answers automated requests with a Cloudflare challenge, so it is
  skipped and the run says so. The block is not worked around.

**Negatives for the eval.** Collect fact-checks from before the archive window into a separate folder.
They are not in the archive, so any match on them counts as a false match (near-copies of archive items
are left out automatically):

```bash
python -m eri.collect --outlets cdd,icir,roundcheck,dubawa --since 2019-01-01 --until 2022-12-31 \
    --max-articles 150 --out data/negatives_src
```

Manifest columns: `file, source_url, outlet, published, title, description` (required by `build`),
plus `image_url` and `election` (e.g. `osun-2026`, or empty when unknown).

## Running

```bash
python -m eri.cli query path/to/item.jpg --archive data/archive
python -m eval.run_eval --archive data/archive --images data/images \
    --negatives data/negatives_src/images --sample 30
uvicorn eri.api.main:app --reload       # needs ERI_REVIEWER_KEYS in .env; docs at /docs
python -m eri.bot                       # Telegram bot; needs the API running (see below)
python -m eri.retention                 # deletes uploads (images and texts) older than 24 h; schedule hourly
python -m eri.claims query "Dem don move voting go next week"   # claim matching from the command line
python -m eval.run_claims_eval --tune   # choose claim-matching weight and thresholds on the tuning families
python -m eval.run_claims_eval          # claim matching per language, test families only
```

**Caption and claim matching.** `POST /claims/match` with `{"text": "..."}` (and the reviewer's
`X-API-Key`) returns a report: the label (`strong`, `possible` or `not_found`), the top 5 known claim
families with the closest known text, and two signals for each, shown separately: meaning similarity
(a multilingual sentence-embedding model, run locally) and wording similarity (character 3–5-gram
TF-IDF). "Not found" reads "No close match among N known claims", which says nothing about whether the
claim is new or accurate. The known claims are the organisers' synthetic set; their true/false labels are
never loaded or shown. Without the downloaded model, matching runs on wording only and the report says
so. The text is kept for 24 hours like an image upload; the stored report does not repeat it.

The eval prints recall@1 and recall@5 per degradation with a Wilson 95% confidence interval, next to a
pHash/dHash-only baseline run on the same queries, and writes everything to `data/eval_results.json`.

**Review and learn (API).** Each report candidate carries its matched point pairs (`points`: query x, y and
archive x, y as fractions of each image), and `GET /items/{id}/thumbnail` returns the archive item's
thumbnail, so a review screen can show both pictures side by side. The reviewer who submitted the item
then calls `POST /reports/{id}/decision` once per report, naming the candidate by `item_id` (image reports)
or `family_id` (claim reports):

- `confirm` on an image report adds the submitted image to the archive under the reviewer's name, with the
  confirmed candidate's source details, so the next copy is found directly. Both the decision and the
  addition are written to `audit_log`.
- `confirm` on a claim report is logged only; nothing is added to the known claims.
- `reject` adds nothing and is logged.
- Only the reviewer who submitted the item may decide (403 for anyone else). A second decision on the same
  report is refused (409). If the upload was already deleted by the 24-hour job, nothing is recorded (410).

`GET /me/settings` and `PUT /me/settings` (`{"language": "en"}` or `"pcm"`) hold the reviewer's reply
language, stored against the reviewer name.

## Telegram bot

A registered fact-checker sends a photo to the bot in a private chat and gets the report back: the
summary, up to 5 candidates with outlet, date, link and each signal, the archive size and date, and
the note "This tool reports evidence. A person decides." A text message gets a claim report (the known
claims it most resembles, each with meaning and wording similarity). A photo with a caption gets two
replies, IMAGE and CAPTION, one per report.

Under each report with a `strong` or `possible` candidate there are buttons: **Confirm 1**, **Confirm 2**, …
for each such candidate and one **Reject: none match**. A tap records your decision through the API under
your reviewer name (and, for an image, adds it to the archive); the message then reads "Confirmed by <you>"
or "Rejected by <you>" and the buttons disappear. Only the reviewer who sent the item can decide, once. The
bot records a person's decision; it never decides by itself.

`/language` switches replies between English and Nigerian Pidgin. The choice is stored as a setting of your
reviewer name in the API database, not with your Telegram account. The labels (`strong`, `possible`,
`not_found`), the signal names and the note stay the same in both languages. When `ERI_PUBLIC_URL` is set,
each reply also links to the report on the web review screen.

A message that is only a control word (`confirm`, `reject`, `pidgin`, `english`, …) gets a short hint
(use the buttons under a report, or the language buttons) instead of being searched as a claim. Sentences
are always searched.

1. In Telegram, message @BotFather, send `/newbot`, and copy the token into `.env` as `TELEGRAM_BOT_TOKEN`.
2. Start the API: `uvicorn eri.api.main:app`.
3. Start the bot: `python -m eri.bot`.
4. Message your bot. It replies with your Telegram user id. Add it to `.env` as
   `ERI_BOT_USERS=<id>:<reviewer name>` (the name must also be in `ERI_REVIEWER_KEYS`), then restart the bot.

The bot answers only users in `ERI_BOT_USERS`, and only in private chats; group messages are ignored.
It stores nothing about Telegram users, and the token is redacted from its logs. Photos and text only for now.

## Review screen

The web review screen is served by the API at `/app` (spec: `docs/FRONTEND_BRIEF.md`).

1. Set `ERI_SESSION_SECRET` in `.env` to a long random string (`python -c "import secrets; print(secrets.token_urlsafe(32))"`).
2. Start the API: `uvicorn eri.api.main:app`, then open <http://127.0.0.1:8000/app>.
3. Sign in with a reviewer key from `ERI_REVIEWER_KEYS`.

**Guest access** lets anyone try the tool without a key. It needs `ERI_GUESTS=1` *and* the sample archive
(`python -m eri.demo`); on any other archive it stays off. A guest is a random name in the session cookie: no
account, email or profile. Guests see only their own checks and nobody else sees theirs, reviewers included.
Decisions on the sample archive are practice: nothing is added to it. A guest's photos, texts and reports are
deleted after 24 hours, or at once when they sign out. Only a smaller copy of a guest's
photo is kept, without the file's hidden details such as the place it was taken.

| Page | What it does |
|---|---|
| Check | Send a photo (choose, drop, paste or take one) or a caption or claim |
| Report | Label, summary, archive size and date, and the note; your copy and the archive image side by side with numbered matched points (point 2 on one is point 2 on the other); each signal on its own; Confirm or "None of these match" for the reviewer who sent the item; the other candidates, where any strong or possible one can be opened and confirmed instead |
| Reports | Every check by the team, newest first, filtered by decision status |
| Account | Who is signed in, and sign out |

How it is built: Jinja templates in `eri/web/templates`, one CSS file and one small script in
`eri/web/static`; no framework, no build step, no CDN. Pages work without JavaScript; the script adds drag
and drop, paste, previews and the matched-points overlay. The pages call the same functions as the API
(`submit_image`, `submit_claim`, `record_decision`), so the decision rules, the learn step and the audit log
are identical. Sign-in sets a signed, HttpOnly, SameSite=Strict cookie holding only the reviewer name (12-hour
expiry); every form carries a CSRF token; `/app` responses send a strict Content-Security-Policy,
`Referrer-Policy: no-referrer` and `X-Frame-Options: DENY`. A submitted image is served only to the reviewer
who sent it and only until the 24-hour deletion; archive images are shown only as 320 px thumbnails.
The interface shares the landing page's look (Be Vietnam Pro, self-hosted under the SIL Open Font License;
indigo and highlighter yellow).

The public landing page is at `/` (English or Pidgin). It explains the tool, links to sign-in and has a small demo:
a simplified matcher that runs in the visitor's browser on six photos from Nigeria, with made-up captions, dates and
records. The photos, crops and credits are listed in `eri/web/landing.py`; if one can't load, a drawn scene takes its place.
It is not the matcher in `eri/matcher`, uploads nothing and reads nothing from the archive. Altered demo
pictures are stamped TEST SAMPLE. The published cases on the page come from `docs/PROBLEM_STATEMENT.md`.

**Take photo** asks for the camera and shows a live view; one press turns the frame into the photo to check. No
sound is requested, nothing is sent until "Search the archive", and the camera goes off when the view closes.
Browsers allow this only on `https://` or `localhost`. On a phone over plain `http://`, the button opens the
phone's own camera app instead.

**Language:** the globe at the top right of every page switches between English and Pidgin. For a signed-in
reviewer it is saved to the account (and sets the Telegram bot's replies); for a visitor it is a cookie,
`eri_lang`, holding only `en` or `pcm`.

**Light or dark:** pages follow the device's setting until the reviewer uses the sun/moon button at the top of the
Check page. The choice applies to every `/app` page and is kept in a cookie, `eri_theme`. The landing page is
always light.

Set `ERI_PUBLIC_URL` (for example `http://127.0.0.1:8000`) so Telegram replies link to the report here.

## Put it online

`render.yaml` sets up a public site on [Render](https://render.com) with the sample archive and guest access only. The
fact-check archive, reviewer keys and the Telegram bot stay off it.

1. Merge to `main` and wait for CI to pass.
2. In Render: **New > Blueprint**, choose this repository, then **Deploy Blueprint**. No secrets need typing in.
3. When it is live, open the address on a phone, press **Continue as guest** and try the four photos.

Later merges go live by themselves once CI passes. Good to know:

- **Free plan:** it sleeps after 15 minutes without visitors and takes a minute or more to wake. It has a tenth of a
  processor, so checking your own photo can take 20 seconds or longer. Open the site shortly before showing it, or
  move it to a larger plan for the days that matter.
- **Everything guests send is lost** when the site restarts or sleeps. That is fine here: it is deleted anyway.
- **Limits** (`eri/api/main.py`): 12 checks a minute per guest, 120 a minute per address, 600 an hour in total; 60 new
  guests per address in 10 minutes; 10 wrong keys per address in 10 minutes; 8 photos in line, searched one at a time.
  Photos: 15 MB, and 64 megapixels for JPEG or 25 for PNG and WebP. The counts are in memory, so run one worker.

## Accessibility and languages

Image matching has no language. Fact-checkers can use Ẹ̀rí from a Telegram chat (plain-text replies, no web page to load); replies are in English or Nigerian
Pidgin (`/language`; the Pidgin strings were reviewed by Ogundokun EL Mustapha Abimbola (Team Ẹ̀rí) on 5 Dec 2026). Caption and claim
matching accepts English, Nigerian Pidgin and mixed English–Pidgin text and is measured per language on
synthetic text; Hausa, Yoruba and Igbo are not tested. The web review screen works at 360 px and up, with
the keyboard and without JavaScript, follows the system's light or dark setting (or the reviewer's choice) and reduced-motion setting,
and offers English or Pidgin (the Pidgin on the screens and the landing page is a draft awaiting native-speaker review). Pages
of the review screen load about 22 KB of CSS, about 10 KB of scripts and up to four font files (about 36 KB each, cached).
`[fill in: WCAG 2.2 AA check of the review screen (contrast, keyboard, screen reader) and who did it]`

## Team and contributions

| Name | Role | GitHub |
|---|---|---|
| Mustopha Hammed | Team lead | https://github.com/Alimusy |
|  EL Mustapha Abimbola | | https://github.com/Jacobi100 |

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

