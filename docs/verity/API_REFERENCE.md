# API Reference: Verity v0.1.0

Base URL: `http://localhost:8000` (local demo). Interactive docs: `/docs`.
Format: JSON, UTF-8. Versioning: `/v1`. Timestamps: ISO 8601 (UTC).
Auth: none for `/v1/ask`, `/v1/ask/audio`, `/v1/audio`, `/v1/health`; a secret token for
`/v1/reload`; signatures for the WhatsApp and phone webhooks.

## Conventions

Errors are always:

```json
{"error": {"code": "invalid_input", "message": "Please send a shorter question."}}
```

`message` is the user-facing line for that code, safe to show as-is.

| Code | Status | Meaning |
|---|---|---|
| `invalid_input` | 400 | Empty, over 500 characters, or a bad field |
| `invalid_cards` | 400 | `/v1/reload` found a bad cards file (old cards stay live) |
| `unauthorized` | 401 | Missing or wrong `X-Reload-Token` |
| `not_found` | 404 | No audio for that card and language |
| `audio_too_long` | 413 | Audio over 5 MB or over 60 seconds |
| `unsupported_audio` | 415 | Audio ffmpeg can't decode |
| `rate_limited` | 429 | Reserved |
| `internal` | 500 | Unexpected error |
| `speech_failed` | 502 | Speech-to-text failed or heard nothing |

## The reply object

Every answer endpoint returns a reply:

```json
{
  "type": "answer",
  "card_id": "C-901",
  "lang": "pcm",
  "text": "TEST ANSWER for development only. Not real election information. Source: TEST SOURCE (dev only).",
  "source": {"title": "TEST SOURCE (dev only)", "url": "", "section": "n/a"},
  "audio_url": null,
  "score": 1.0,
  "refused": false
}
```

| Field | Type | Description |
|---|---|---|
| `type` | string | `answer`, `rumour` (forwarded message), `cant_confirm` (C-000), `not_our_area` (C-001, partisan), `language_check`, `info` (greeting, language not live), `error` |
| `card_id` | string or null | The card used; null for system lines |
| `lang` | string | Language of the reply: `en`, `pcm`, `yo`, `ha`, `ig` |
| `text` | string | Exactly what to show or say. For answers it ends with `Source: <title>, <section>.` |
| `source` | object or null | The card's source (answers and rumours only) |
| `audio_url` | string or null | `/v1/audio/{card_id}/{lang}` when a recorded clip exists |
| `score` | number or null | Match score (0–1) |
| `refused` | boolean | True for C-000, C-001 and system lines that don't answer |

## Endpoints

### `POST /v1/ask`

Answer a typed question.

```json
{"text": "I fit vote if I no get PVC?", "lang": "pcm", "channel": "web", "forwarded": false}
```

| Field | Type | Required | Description |
|---|---|---|---|
| text | string | yes | 1–500 characters |
| lang | string | no | `en`, `pcm`, `yo`, `ha`, `ig`; omit to let Verity choose |
| channel | string | no | `whatsapp`, `phone`, `instagram`, `web` (default), `eval` |
| forwarded | boolean | no | True for a forwarded message: the reply starts "Here is what INEC's official guidance says:" |

Response `200`: a reply object. Errors: 400.

### `POST /v1/ask/audio`

Answer a spoken question. `multipart/form-data`: `file` (any audio ffmpeg reads, up to
5 MB and 60 s), optional `channel`, `lang`, `forwarded`.

Response `200`: a reply object plus `"transcript"` (returned to the caller, never logged).
If the language is unclear, `type` is `language_check` ("English or Pidgin?…"); send the
question again with `lang`. Errors: 400, 413, 415, 502.

### `GET /v1/audio/{card_id}/{lang}`

The card's recorded clip (`audio/ogg`). Only known card IDs and languages are served.
Error: 404.

### `POST /v1/reload`

Reload `cards.json` without restarting. Header `X-Reload-Token: <RELOAD_TOKEN>`.
Response `200`: `{"cards_live": 6}`. Errors: 401; 400 `invalid_cards` (previous cards stay live).

### `GET /v1/health`

```json
{"status": "ok", "version": "0.1.0", "cards_live": 6, "audio_missing": 12, "languages": ["en", "pcm"], "include_drafts": true}
```

`audio_missing` counts usable card entries with no clip.

### Webhooks (only present when configured)

| Route | Used by | Notes |
|---|---|---|
| `GET /webhooks/whatsapp` | Meta | Subscription handshake: echoes `hub.challenge` when `hub.verify_token` matches |
| `POST /webhooks/whatsapp` | Meta | Checks `X-Hub-Signature-256`; queues messages and returns `{"status":"ok"}` at once |
| `POST /webhooks/phone/voice` | Twilio | Incoming call; checks `X-Twilio-Signature`; returns TwiML |
| `POST /webhooks/phone/answer` | Twilio | The caller's transcribed question; returns TwiML |
| `GET /webhooks/phone/audio/{card_id}/{lang}.mp3` | Twilio `<Play>` | Card clip as MP3 |
| `GET /webhooks/phone/tts/{key}.mp3` | Twilio `<Play>` | YarnGPT-voiced line, cached in memory |

### Web page

`GET /web/` serves the demo page from `WEB_DIR`, if that folder exists.

## Rate limits

WhatsApp: 10 messages per sender per minute; extra messages are dropped silently.
The HTTP API has no rate limit yet (add one at the proxy before public use).

## Privacy notes

Logged per request: time (UTC), channel, language, card ID, score, refused, latency in ms,
error code. **Not logged:** question text, transcripts, audio, phone numbers, WhatsApp IDs.
There is nothing personal to delete. Log retention: **[TO FILL]**.

## Changelog

| Version | Date | Change |
|---|---|---|
| 0.1.0 | 2026-12-02 | Engine, card export, API, WhatsApp |
| 0.1.0 | 2026-12-08 | Twilio phone line; YarnGPT speech-to-text and voices |
