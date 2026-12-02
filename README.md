# Ẹ̀rí

Ẹ̀rí ("evidence" in Yoruba) helps Nigerian fact-checkers find where a viral election image came from.
You give it an image, and it searches an archive of media from published fact-checks. It reports what
it found: the closest candidates, their source and date, and each matching signal separately.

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

Prototype. Image matching, the evaluation tools, the 24-hour upload deletion job, a review API, the
archive collector and a Telegram bot for photos (private chats, allow-listed reviewers, English replies)
are in the repository. Video, caption and claim matching, the EC8A comparator and the web review screen
are not built yet.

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

## Setup

```bash
python3.14 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then set real reviewer keys; never commit .env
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
python -m eri.retention                 # deletes uploads older than 24 h; schedule hourly
```

The eval prints recall@1 and recall@5 per degradation with a Wilson 95% confidence interval, next to a
pHash/dHash-only baseline run on the same queries, and writes everything to `data/eval_results.json`.

**Review and learn (API).** Each report candidate carries its matched point pairs (`points`: query x, y and
archive x, y as fractions of each image), and `GET /items/{id}/thumbnail` returns the archive item's
thumbnail, so a review screen can show both pictures side by side. A reviewer then calls
`POST /reports/{id}/decision` once per report:

- `confirm` adds the submitted image to the archive under the reviewer's name, with the confirmed
  candidate's source details, so the next copy is found directly. Both the decision and the addition
  are written to `audit_log`.
- `reject` adds nothing and is logged.
- A second decision on the same report is refused (409). If the upload was already deleted by the
  24-hour job, nothing is recorded (410).

## Telegram bot

A registered fact-checker sends a photo to the bot in a private chat and gets the report back: the
summary, up to 5 candidates with outlet, date, link and each signal, the archive size and date, and
the note "This tool reports evidence. A person decides." The bot never confirms or rejects anything.

1. In Telegram, message @BotFather, send `/newbot`, and copy the token into `.env` as `TELEGRAM_BOT_TOKEN`.
2. Start the API: `uvicorn eri.api.main:app`.
3. Start the bot: `python -m eri.bot`.
4. Message your bot. It replies with your Telegram user id. Add it to `.env` as
   `ERI_BOT_USERS=<id>:<reviewer name>` (the name must also be in `ERI_REVIEWER_KEYS`), then restart the bot.

The bot answers only users in `ERI_BOT_USERS`, and only in private chats; group messages are ignored.
It stores nothing about users, and the token is redacted from its logs. Photos only for now.

## Accessibility and languages

Image matching has no language. Fact-checkers can use Ẹ̀rí from a Telegram chat (plain-text replies, no web page to load); replies are in English. Planned for
submission: bot replies in Nigerian Pidgin, caption and claim matching reported per language, and a review screen
that works on a slow connection.
`[fill in: what is built and measured at submission, and WCAG status]`

## Team and contributions

| Name | Role | GitHub |
|---|---|---|
| Mustopha Hammed | Team lead | `[fill in]` |
| Ogundokun EL Mustapha Abimbola | Backend and AI engineering | [Jacobi100](https://github.com/Jacobi100) |

## Licence and acknowledgements

Code: MIT, see [LICENSE](LICENSE). Documentation: CC BY 4.0. Archive images belong to their publishers and are
never redistributed. The organisers' synthetic data is CC BY 4.0.

AI assistance: parts of the code, research and documentation were produced with the help of Claude, an AI
assistant made by Anthropic, under the team's direction. The team reviewed and tested all of it and takes
responsibility for the submitted work.

