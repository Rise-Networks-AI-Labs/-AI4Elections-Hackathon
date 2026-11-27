# Ẹ̀rí

Ẹ̀rí ("evidence" in Yoruba) helps Nigerian fact-checkers find where a viral election image came from.
You give it an image, and it searches an archive of media from published fact-checks. It reports what
it found: the closest candidates, their source and date, and each matching signal separately.

**This tool reports evidence. A person decides.** It never says an item is true, false, fake or genuine.
"Not found" means "not found in archive of N items". It does not mean the item is new or authentic.

Built for the Rise Networks #AI4Elections Hackathon 2026, Track 1. The governing document is
`docs/model_card_v0.1.docx` (model card, safety and limitations, datasheet). Rules for contributors and
AI agents are in `AGENTS.md`.

## Status

Prototype. Image matching, the evaluation tools, the 24-hour upload deletion job, a review API and the
archive collector are in the repository. Video, the EC8A comparator, the Telegram bot and the review
screen are not built yet. Accuracy on the real archive has not been measured yet: [fill in].

## Setup

```bash
python3.11 -m venv .venv && source .venv/bin/activate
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

# 3. Build the archive from the manifest.
python -m eri.cli build --manifest data/manifest.csv --images data/images --archive data/archive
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

Manifest columns: `file, source_url, outlet, published, title, description` (required by `build`),
plus `image_url` and `election` (e.g. `osun-2026`, or empty when unknown).

## Running

```bash
python -m eri.cli query path/to/item.jpg --archive data/archive
python -m eval.run_eval --archive data/archive --images data/images --negatives data/negatives
uvicorn eri.api.main:app --reload       # needs ERI_REVIEWER_KEYS in .env; docs at /docs
python -m eri.retention                 # deletes uploads older than 24 h; schedule hourly
```

## Licence

MIT. See [LICENSE](LICENSE).

