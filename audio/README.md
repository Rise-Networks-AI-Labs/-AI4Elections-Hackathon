# Card audio

Muiz owns this folder. Each usable card entry can have a recorded clip:

    audio/<card_id>.<lang>.ogg     e.g. audio/C-105.pcm.ogg

- Format: Ogg Opus, mono (WhatsApp plays it as a voice note).
- Read the card's answer text exactly as written.
- A card can point at another file with the `audio_file` column.
- `GET /v1/health` reports `audio_missing`: usable entries with no clip.

`audio/prompts/` is for the phone line's fixed prompts (later).
