# Architecture and Technical Design: Verity

## 1. Overview

Verity answers voters' "how do I vote?" questions on the phone, WhatsApp and the web by
selecting a human-checked answer card. Every channel calls the same pipeline
(`engine/service.py`).

```mermaid
flowchart LR
  P[Caller on any phone] --> TW[Twilio Voice<br/>speech recognition] --> PH[channels/phone.py]
  W[WhatsApp user] --> META[Meta Cloud API] --> WA[channels/whatsapp.py]
  B[Web page] --> API[engine/api.py]
  PH --> S[Verity service]
  WA --> S
  API --> S
  WA -. voice note .-> STT[Speech-to-text<br/>Deepgram or YarnGPT]
  API -. audio .-> STT
  STT --> S
  S --> M[Matcher<br/>TF-IDF]
  M --> C[(cards.json<br/>human-checked)]
  S --> R[Reply: card text + source,<br/>or refusal]
  S --> L[(Request log<br/>no personal data)]
  PH -. card text .-> TTS[YarnGPT voice]
  CSV[cards.csv<br/>shared spreadsheet] -- export + validate --> C
```

## 2. Components

| Component | Responsibility | Tech | Owner |
|---|---|---|---|
| `data/cards/cards.csv` | The answer cards (shared spreadsheet) | CSV | Yusuf |
| `scripts/export_cards.py` | Validate the sheet and write `cards.json` | Python | Henry |
| `engine/normalize.py` | Same text normalisation for cards and questions | Python, unicodedata | Henry |
| `engine/cards.py` | Load cards; decide which entries are usable (live) | Python | Henry |
| `engine/match.py` | Per-language TF-IDF index; best card and score | scikit-learn | Henry |
| `engine/reply.py` | Threshold, refusal cards, source line, rumour prefix, audio | Python | Henry |
| `engine/system_lines.py` | Every non-card line, in English and Pidgin | Python | Henry (Pidgin review: [TO FILL]) |
| `engine/service.py` | The pipeline every channel calls | Python | Henry |
| `engine/speech.py` | ffmpeg conversion, limits, speech provider registry | ffmpeg, httpx | Henry; provider choice Muiz |
| `engine/yarngpt.py` | YarnGPT transcription and voices | httpx | Henry |
| `engine/log.py` | Request log without personal data | SQLite | Henry |
| `engine/api.py` | HTTP API, webhooks, static web page | FastAPI | Henry |
| `channels/whatsapp.py`, `channels/meta.py` | WhatsApp webhook, dedup, rate limit, replies | FastAPI, httpx | Henry |
| `channels/phone.py` | Twilio call flow (TwiML), signature check, audio | FastAPI | Henry |
| `channels/web/` | Web demo | HTML/JS | Yusuf |
| `eval/` | Held-out test set and evaluation script | Python | Muiz |
| `audio/` | Card clips | Ogg Opus | Muiz |

## 3. Data flow

1. **Input:** typed text (web, WhatsApp), a voice note (WhatsApp, web) or speech on a call.
2. **Speech:** voice notes are converted in memory to 16 kHz mono WAV (0.3–60 s, 5 MB max)
   and sent to the speech provider. Calls are transcribed by Twilio.
3. **Language:** given by the user, detected by the speech provider (with an "English or
   Pidgin?" question when unsure), or chosen by the matcher.
4. **Match:** normalise, score every card, take the best.
5. **Decide:** below THRESHOLD gives C-000; C-001 gives the partisan refusal; otherwise the
   card's answer plus "Source: title, section." (with the rumour prefix for forwarded messages).
6. **Output:** text, plus the card's audio clip for voice questions; on the phone, the clip
   or the text spoken by YarnGPT or Twilio.
7. **Log:** time, channel, language, card ID, score, refused, latency, error code.

**Where personal data appears:** message text, audio, transcripts and sender IDs exist only
in memory during a request (sender IDs up to 30 minutes, for rate limits and the language
question). They are never written to disk or the log. Third parties (Meta, Twilio, the
speech provider) process them under their own terms; see
[SAFETY_AND_LIMITATIONS.md](SAFETY_AND_LIMITATIONS.md).

## 4. Models and logic

- **Matcher:** TF-IDF, 0.5 × character 2–4-gram cosine + 0.5 × word 1–2-gram cosine
  (English/Pidgin filler words removed, "no" and "not" kept). One index per language.
- **No prompts and no LLM:** nothing is generated, so there is nothing to jailbreak.
- **Guardrails:** refusal threshold (C-000); partisan card (C-001); fixed rumour prefix with
  no "false/fake/lie"; 500-character input limit; "one question at a time" hint.
- **Fallbacks:** speech failure gives "Sorry, I couldn't hear that…"; unknown language gives
  "Verity is still learning…"; YarnGPT failure on the phone falls back to Twilio's voice;
  a bad cards file on reload keeps the previous cards live.

## 5. Human oversight points

| Where | Who | What |
|---|---|---|
| Writing each card | Card author | From an official source, with section |
| Checking each card | Second team member | Against the source (`checked`) |
| Non-English cards | Native-speaker reviewer | Named in the sheet (`reviewed`) |
| Card audio | A speaker of the language | Listens before the clip is used |
| Going live | Team lead | Sets `live`, exports, records THRESHOLD, reloads |

If no reviewer is available, the card stays `draft` and is never served; questions about
it get C-000.

## 6. Security and privacy design

- **Authentication:** Meta webhooks are checked with HMAC-SHA256 (`X-Hub-Signature-256`);
  Twilio webhooks with Twilio's HMAC-SHA1 signature (`X-Twilio-Signature`); `/v1/reload`
  needs a secret token. All comparisons are constant-time.
- **Secrets:** only in `.env`, which is gitignored; `.env.example` has blank values.
- **Logging:** no text, audio or sender fields exist in the log table.
- **Encryption in transit:** HTTPS to Meta, Twilio and YarnGPT; the public endpoint must be served over HTTPS (tunnel or host).
- **Dependencies:** pinned minimum versions in `requirements.txt`; no LLM SDKs.

| Threat (STRIDE) | Component | Mitigation | Residual risk |
|---|---|---|---|
| Spoofing: forged webhook | WhatsApp, phone routes | Signature check; 403 otherwise | Low |
| Tampering: edited cards | `cards.csv` | Git history; export validation; review statuses | Low |
| Repudiation | Card changes | Git commits by named authors | Low |
| Information disclosure | Logs, audio | No personal data stored; audio served only for known card IDs | Low |
| Denial of service / cost: message floods | WhatsApp, speech provider | 10 messages/minute per sender; duplicate IDs dropped; 5 MB / 60 s audio limits | Medium: no rate limit on the public `/v1/ask` yet |
| Elevation of privilege | `/v1/reload` | Secret token | Low |

## 7. Deployment and operations

- **Local:** `make install`, `make run-dev` (dummy cards) or `make export && make run`.
- **Needs:** Python 3.11+ and ffmpeg; no database server or GPU. **[TO FILL: memory use measured on the host.]**
- **Public:** one small server or container behind HTTPS, with `PUBLIC_BASE_URL` set.
  **[TO FILL: where the demo is hosted.]**
- **Monitoring:** `GET /v1/health` (cards live, languages, missing audio); refusal rate and
  latency from the request log.
- **Offline:** none; the phone line is the low-bandwidth option (works on any phone, no data).

## 8. Scalability and sustainability

- Matching is in memory and takes milliseconds; one small server can handle many requests.
- **Cost drivers:** speech-to-text and text-to-speech per use; Twilio per minute; WhatsApp
  per conversation. Card audio is generated once and cached; phone voice lines are cached.
- **Scaling limits:** in-memory rate-limit and language state is per process; several
  servers would need a shared store (without persisting personal data).
- **Handover:** all code MIT, cards CC BY 4.0; cards are a plain spreadsheet that INEC or a
  civil-society partner could maintain.

## 9. Decisions log (ADR)

| Date | Decision | Alternatives | Reason |
|---|---|---|---|
| 2026-12-02 | Pure retrieval of human-checked cards | RAG with an LLM | Zero unsupported answers; no invented rules |
| 2026-12-02 | TF-IDF (characters + words) | Multilingual embeddings | Works offline, fast, explainable, handles Pidgin spellings; embeddings can be compared later |
| 2026-12-02 | No storage of text, audio or sender IDs | Store for analytics | Data minimisation (NDPA 2023) |
| 2026-12-02 | Rumours get official guidance, never "false" | Fact-check verdicts | Avoids amplifying the claim and false certainty |
| 2026-12-08 | Twilio built-in speech recognition on the phone | Record + external STT; streaming | Simplest, no recording created; streaming too risky before the deadline |
| 2026-12-08 | YarnGPT for Nigerian voices; never its translation option | Twilio voice only | More natural for Nigerian listeners; translation would create unreviewed text |
| **[TO FILL]** | Speech-to-text provider: **[Deepgram / YarnGPT]** | | **[bake-off result]** |
