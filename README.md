# Verity

> Verity answers Nigerian voters' "how do I vote?" questions by phone, WhatsApp, Instagram and the web, in English and Pidgin first, using only human-checked answer cards taken from official INEC sources.
> **Track:** 3 (Inclusive and Multilingual Civic Tech) | **Team:** Verity | **Status:** Prototype

**This prototype is not approved for operational electoral deployment.**

## Problem

Many voters can't easily find clear, correct answers to practical voting questions (registration, PVCs, voting day, accessibility) in the language they speak, on the channel they already use. Viral messages fill the gap. Verity gives the official answer, with its source, or says it can't confirm. See the Track 3 brief, problem statement 3A: `docs/01_technical_briefs/track3_inclusive_multilingual_civic_tech.md`.

## What it does (and does not do)

Every answer is a pre-written, human-checked **answer card** taken from official INEC sources. The software only:

1. works out the language,
2. turns speech into text,
3. picks the best-matching card,
4. replies with that card's exact text and its source, or refuses.

**Verity does not:**

- generate answers: there is no language model anywhere in the pipeline;
- call or scrape live INEC systems (voter verification, polling unit locator, IReV);
- store message text, transcripts, audio, phone numbers, WhatsApp IDs or usernames (the log holds only time, channel, language, card ID, score, refused, latency and error code);
- talk about candidates or parties: partisan questions get card C-001;
- tell people a rumour is "false": forwarded messages get the official guidance, prefixed "Here is what INEC's official guidance says:".

## Submission documents

Drafts in `docs/verity/` (items marked **[TO FILL]** need the team's input):

| Document | File |
| --- | --- |
| Problem statement | [docs/verity/PROBLEM_STATEMENT.md](docs/verity/PROBLEM_STATEMENT.md) |
| Methodology | [docs/verity/METHODOLOGY.md](docs/verity/METHODOLOGY.md) |
| Model/System card | [docs/verity/MODEL_CARD.md](docs/verity/MODEL_CARD.md) |
| Safety and limitations | [docs/verity/SAFETY_AND_LIMITATIONS.md](docs/verity/SAFETY_AND_LIMITATIONS.md) |
| Datasheet (answer cards) | [docs/verity/DATASHEET.md](docs/verity/DATASHEET.md) |
| Architecture | [docs/verity/ARCHITECTURE.md](docs/verity/ARCHITECTURE.md) |
| API reference | [docs/verity/API_REFERENCE.md](docs/verity/API_REFERENCE.md) |
| Evaluation report | [docs/verity/EVALUATION_REPORT.md](docs/verity/EVALUATION_REPORT.md) |

## Status

| Step | What | Owner | Status |
| --- | --- | --- | --- |
| H1 | Repo scaffold, settings | Henry | Done |
| H2 | Card spreadsheet skeleton (`data/cards/cards.csv`) | Henry | Done (answers to be written by Yusuf) |
| H3 | Card export and validation (`scripts/export_cards.py`) | Henry | Done |
| H4 | Engine: normalise, cards, matcher, replies, threshold script | Henry | Done |
| H5 | Request log, service pipeline, HTTP API | Henry | Done |
| H6 | Speech-to-text interface (ffmpeg, limits, providers) | Henry (provider choice: Muiz) | Interface done; provider not chosen |
| H7 | WhatsApp channel | Henry | Done, not yet connected to a Meta app |
| H8 | Phone line (Twilio Voice) | Henry | Built and tested with a fake Twilio; not yet connected to a Twilio number |

## Quick start (dummy development cards)

Needs Python 3.11+ and ffmpeg (for voice notes).

```bash
git clone <repo> && cd <repo>
make install            # creates .venv and installs requirements.txt
cp .env.example .env    # optional for the dev run
make test
make run-dev            # exports the dev cards and serves on http://localhost:8000
```

`make run-dev` uses the dummy cards in `data/cards/dev_cards.csv` with `THRESHOLD=0.36` and `LANG_MIN=0.6`. Their answers all say "TEST ANSWER for development only. Not real election information."

```bash
curl localhost:8000/v1/health
curl -X POST localhost:8000/v1/ask -H 'Content-Type: application/json' \
     -d '{"text":"I fit vote if I no get PVC?"}'
curl -X POST localhost:8000/v1/ask -H 'Content-Type: application/json' \
     -d '{"text":"Who should I vote for?"}'
curl -X POST localhost:8000/v1/ask -H 'Content-Type: application/json' \
     -d '{"text":"Can I vote without a PVC?","forwarded":true}'
curl -X POST localhost:8000/v1/ask/audio -F file=@question.ogg -F channel=web
```

API docs: http://localhost:8000/docs. Placeholder web page: http://localhost:8000/web/.

Tested on Linux, Python 3.13, ffmpeg 6.1.

## Running on the real cards

1. Fill in `data/cards/cards.csv` (the shared spreadsheet; keep the header exactly). Only rows with status `live` are served unless `INCLUDE_DRAFTS=true`.
2. `make export`: validates the sheet and writes `data/cards/cards.json`. On any error it prints `row N (C-xxx/lang): problem` and writes nothing.
3. `make threshold`: prints the off-topic scores, held-out paraphrase results and `Suggested: THRESHOLD=...`. Put that value in `.env` and add a row to the table below.
4. If the speech provider reports a language confidence (Deepgram does, YarnGPT doesn't), set `LANG_MIN` in `.env` from Muiz's speech-to-text bake-off.
5. `make run`, or, if the server is already running, reload without a restart:
   `curl -X POST localhost:8000/v1/reload -H "X-Reload-Token: $RELOAD_TOKEN"`

The server refuses to start until `THRESHOLD` is set (and `LANG_MIN`, when the speech provider reports a language confidence), and until C-000 and C-001 have usable English entries.

`MATCHER` is `tfidf` (matcher v0) or `embed` (matcher v1: `EmbeddingMatcher` in `engine/match_embed.py`, same interface as `Matcher`). Scores from the two sit on different scales, so run `make threshold` again after switching; `scripts/choose_threshold.py --matcher embed` tries v1 without changing `.env`.

### Recorded thresholds

| Date | THRESHOLD | Cards | By |
| --- | --- | --- | --- |
| 2026-12-02 | 0.36 | dummy development cards only, not for demo | Henry |

## Card IDs

| ID | Meaning |
| --- | --- |
| C-000 | "We can't confirm that" plus the official INEC route |
| C-001 | Partisan questions: "Verity only explains how voting works" |
| C-1NN | The organisers' FAQ-0NN (FAQ-005 is C-105) |
| C-121 onwards | New questions |
| C-9xx | Dummy development cards only |

Spreadsheet columns, in order:
`card_id,faq_id,topic,lang,question,paraphrases,answer,source_title,source_url,source_section,checked_on,status,reviewer,audio_file`
(paraphrases are separated by `|`; statuses are draft, checked, reviewed, live; non-English reviewed or live rows need a reviewer).

## WhatsApp setup

1. In a Meta developer app with the WhatsApp product, note the test number's **Phone number ID**, a **token**, and the app's **App secret**. Choose any **verify token**.
2. Put them in `.env`:
   ```
   META_APP_SECRET=...
   WEBHOOK_VERIFY_TOKEN=...
   WHATSAPP_TOKEN=...
   WHATSAPP_PHONE_NUMBER_ID=...
   ```
   The WhatsApp routes only exist when all four are set.
3. Start the server (`make run` or `make run-dev`) and open a tunnel to port 8000 (for example `cloudflared tunnel --url http://localhost:8000` or `ngrok http 8000`).
4. In the app's WhatsApp > Configuration, set the callback URL to `https://<tunnel>/webhooks/whatsapp` and the verify token to `WEBHOOK_VERIFY_TOKEN`, then verify.
5. Subscribe the webhook to the **`messages`** field.
6. Add your own phone as a test recipient and send the test number a message.

Voice notes need `STT_PROVIDER` (and its key) set; until Muiz picks a provider they get the "couldn't hear that" line.

## Phone line setup (Twilio)

1. In the Twilio console, buy or choose a voice-capable number, and copy your account's **Auth Token**.
2. Put it in `.env`, with the public address Twilio will call:
   ```
   TWILIO_AUTH_TOKEN=...
   PUBLIC_BASE_URL=https://<tunnel or server>
   ```
   The phone routes only exist when `TWILIO_AUTH_TOKEN` is set. `PUBLIC_BASE_URL` matters: Twilio signs every request with the exact URL it called, and behind a tunnel the server can't see that URL itself.
3. In the number's *Voice configuration*, set "A call comes in" to **Webhook**, `https://<tunnel or server>/webhooks/phone/voice`, **HTTP POST**.
4. Call the number.

The caller hears the intro, asks a question, and hears the card's recorded clip (converted to MP3, because Twilio can't play Ogg) or, if there is no clip, Twilio reads the card text aloud. They can ask up to 5 questions per call. Speech recognition is Twilio's own (`TWILIO_SPEECH_LANGUAGE`, default `en-NG`), so no recording is made; English and Pidgin are told apart by the matcher. The caller's number is never read or stored.

Check before relying on it: that `en-NG` speech recognition and the `TWILIO_SAY_LANGUAGE` voice are available on your account, and whether Twilio offers a Nigerian number (callers dialling a foreign number pay international rates).

## YarnGPT (Nigerian voices)

[YarnGPT](https://yarngpt.ai) is wired in three optional places. It only ever reads out or transcribes; it never writes or rewords anything, and Verity never sends YarnGPT's `target_language` option (that machine-translates the text).

| Use | Settings | What happens |
| --- | --- | --- |
| Card clips | `VOICE_PROVIDER=yarngpt`, `VOICE_API_KEY`, optional `VOICE_NAMES=en=<voice>,pcm=<voice>` | `make audio` (or `--list-voices`) makes `audio/<card>.<lang>.ogg` for every usable entry: the card's answer plus its source line. Existing clips are skipped unless `--force`. **Someone who speaks the language must listen to each clip before it goes live.** |
| Real-time phone voice | same as above | Every line the phone line speaks without a recorded clip (card text and prompts) is voiced by YarnGPT's real-time endpoint, cached in memory, and played with `<Play>`. If YarnGPT fails, Twilio's `<Say>` reads it instead. |
| Speech-to-text | `STT_PROVIDER=yarngpt`, `STT_API_KEY`, `STT_TIMEOUT` (default 20) | Voice notes and web audio are uploaded to YarnGPT's transcription job and polled until done (a few seconds). The whole job, upload and retries included, must finish within `STT_TIMEOUT` seconds; otherwise the user gets "Sorry, I couldn't hear that". YarnGPT doesn't report which language was spoken, so the matcher picks the language and Verity never asks "English or Pidgin?". |

Things to know before using it:

- **Privacy:** YarnGPT's docs say audio uploaded for transcription is kept on their side for 12 months, and the transcript after that. Verity stores neither, but voters' voices would sit with YarnGPT. Mention this in the Safety and Limitations document, or don't use YarnGPT for speech-to-text in a real deployment.
- **Costs:** there's no sandbox; every call spends real credits.
- **Not live-tested:** the client follows YarnGPT's docs and is tested against a fake. Run one real call of each kind before the demo.
- **Streaming transcription** (YarnGPT's WebSocket route) isn't used: voice notes are already complete recordings, and the phone line uses Twilio's own recognition.

## How it works

| Module | Job |
| --- | --- |
| `engine/config.py` | `Settings` from defaults, `.env`, environment and overrides; `require_engine()` checks THRESHOLD, MATCHER, STT_TIMEOUT and, for providers that report a language confidence, LANG_MIN |
| `engine/normalize.py` | lowercase, strip tone marks, drop punctuation, apply `data/spelling_variants.csv`; used on both cards and questions |
| `engine/cards.py` | loads and validates `cards.json`; `CardStore` decides which entries are usable (live, or any draft with `INCLUDE_DRAFTS`) |
| `engine/match.py` | `build_matcher()` picks the matcher named by `MATCHER`. v0: per-language TF-IDF index over each card's question and paraphrases: 0.5 × character 2-4-grams + 0.5 × word 1-2-grams (Pidgin/English stop words removed, but "no" and "not" kept). Never matches C-000 |
| `engine/reply.py` | below THRESHOLD gives C-000; C-001 gives `not_our_area`; otherwise the card's answer plus `Source: title, section.`; forwarded messages get the rumour prefix |
| `engine/system_lines.py` | every non-card line (intro, errors, language check). **The Pidgin lines are drafts that a Pidgin speaker must review.** |
| `engine/service.py` | `Verity.ask()` / `ask_audio()`: the pipeline every channel calls |
| `engine/speech.py` | ffmpeg to 16 kHz mono WAV, 0.3–60 s and 5 MB limits, provider registry; Deepgram and YarnGPT are registered as candidates |
| `engine/yarngpt.py` | YarnGPT client: transcription jobs, TTS jobs for card clips, real-time TTS for the phone |
| `engine/log.py` | SQLite request log with no text, audio or sender columns |
| `engine/api.py` | FastAPI app: `/v1/ask`, `/v1/ask/audio`, `/v1/audio/{card}/{lang}`, `/v1/reload`, `/v1/health`, WhatsApp and phone webhooks, `/web` |
| `channels/phone.py` | Twilio Voice: TwiML call flow, Twilio signature check, card clips as MP3 for `<Play>`, optional YarnGPT voice |
| `channels/meta.py`, `channels/whatsapp.py` | webhook signature check, Graph API client, WhatsApp handler (dedup, 10 messages/minute rate limit, "English or Pidgin?" follow-up, voice-note replies) |

Voice questions: if the speech provider's language confidence is below `LANG_MIN`, Verity asks "English or Pidgin? Reply 1 for English, 2 for Pidgin." and remembers the choice for 30 minutes (in memory only). Providers usually hear Pidgin as English, so a detected `en` lets the matcher choose between English and Pidgin cards.

## Tests

```bash
make test        # or: pytest
```

The tests make no network calls: Meta and the speech provider are faked, and audio is generated with ffmpeg (tests that need ffmpeg are skipped without it).

## Not in the repo yet

- Real answer cards (Yusuf), checked against official INEC sources listed in `sources/`
- The speech-to-text provider choice and `LANG_MIN` (Muiz's bake-off)
- The held-out test set and `eval/run_eval.py` (Muiz), and card audio (Muiz)
- A Twilio number connected to the phone line, and a check of Twilio's speech recognition on Pidgin
- The Instagram channel and the real web demo (Yusuf); `channels/web/index.html` is a placeholder
- Yoruba, Hausa and Igbo cards

## Team and contributions

| Name | Role |
| --- | --- |
| Fakorode Henry | Team lead, backend and AI |
| Muiz Adeyemi | AI/ML |
| Yusuf Abdulwahab | Frontend |

## Licences

- Code: MIT (`LICENSE`)
- Documentation and data: CC BY 4.0 (`LICENSE-DOCS.md`)

The organisers' original README is kept at `docs/ORGANISERS_README.md`, and their notebook requirements at `requirements-notebooks.txt`.

## AI assistance

The backend in this repository (`engine/`, `channels/`, `scripts/`, `tests/`, the Makefile, this README and the drafts in `docs/verity/`) was drafted with Claude (Anthropic's AI assistant, via Claude Code) from a specification written by the team. The team reviews, runs and tests it. Verity itself uses no AI to write answers: every reply is a human-checked card or a fixed line.
