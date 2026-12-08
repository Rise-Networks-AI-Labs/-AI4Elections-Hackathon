# Methodology: Verity

## 1. Approach: retrieval only, no generation

The Track 3 brief allows "retrieval-augmented generation restricted to an approved
corpus (or pure retrieval)". Verity uses **pure retrieval**. We chose it because the
brief's success criterion is a hallucination rate of zero, and the only way to guarantee
that is to never generate answer text.

Every reply is one of:

1. a human-checked **answer card**, quoted word for word, followed by its source;
2. card **C-000**: "We can't confirm that", plus the official INEC route;
3. card **C-001**: "Verity only explains how voting works" (partisan questions);
4. a fixed **system line** (greeting, "please ask one question at a time", errors).

## 2. Data

- **Answer cards** (`data/cards/cards.csv`, see [DATASHEET.md](DATASHEET.md)): one row
  per card and language, with the question, paraphrases, answer, source title, section
  and URL, review status and reviewer. Card IDs C-101 to C-120 correspond to the
  organisers' synthetic FAQ (`data/synthetic/voter_info_faq_multilingual.csv`).
- **Sources** (`sources/`): official, published INEC documents and the Electoral Act 2026.
  Verity never calls or scrapes live INEC systems.
- **Development cards** (`data/cards/dev_cards.csv`): dummy cards whose answers say
  "TEST ANSWER for development only", used for testing before the real cards exist.
- **Off-topic questions** (`tests/dev_offtopic.csv`): 20 questions that Verity must refuse
  (10 English, 10 Pidgin), used to choose the refusal threshold.

## 3. Card workflow (human review)

1. A team member writes the answer from an official source and records the exact section.
2. A second person checks it against the source (status `checked`).
3. For Pidgin and other languages, a native speaker reviews it (`reviewed`, with their name).
4. Only `live` cards are served. `scripts/export_cards.py` validates every row (source
   present, answer under 60 words, dates valid, reviewer present for non-English) and
   refuses to export if anything is wrong.

## 4. Matching

Questions and card texts go through the same normalisation: lowercase, tone marks
removed (Yoruba is often typed without them), punctuation removed, and known spelling
variants mapped (`data/spelling_variants.csv`).

For each language, a TF-IDF index covers every card's question and paraphrases, with two
views of the same text:

- character 2–4-grams (robust to misspellings and Pidgin spellings);
- word 1–2-grams, with common English and Pidgin filler words removed, but "no" and
  "not" kept ("I no get PVC" depends on them).

A card's score is 0.5 × character cosine + 0.5 × word cosine, using its best-matching text.
When the language is unknown, every language competes and the winner sets the reply
language.

## 5. Abstention (the threshold)

If the best score is below `THRESHOLD`, Verity replies with C-000. `scripts/choose_threshold.py`
sets it from data: it takes the highest score that any off-topic question reaches against
a real answer card and adds 0.01, so none of the known off-topic questions is answered.
It then holds out each paraphrase in turn and reports how many are still answered
correctly, answered with the wrong card, or refused. The chosen value and date are
recorded in the README.

## 6. Voice

- **WhatsApp voice notes and web audio:** converted with ffmpeg to 16 kHz mono, limited to
  0.3–60 seconds, then transcribed by the speech-to-text provider in `STT_PROVIDER`.
  Candidates: Deepgram and YarnGPT. **[TO FILL: the provider chosen and the bake-off result.]**
  If the provider reports the language with low confidence (below `LANG_MIN`), Verity asks
  "English or Pidgin?". Providers usually hear Pidgin as English, so a detected English
  lets the matcher choose between English and Pidgin cards.
- **Phone line (Twilio):** Twilio's own speech recognition (Nigerian English), then the same
  matcher. Replies are the card's recorded clip, or the card text read aloud by YarnGPT's
  Nigerian voices (or Twilio's voice if YarnGPT fails).
- **Card audio:** generated with YarnGPT text-to-speech from the card's exact text
  (`make audio`), then listened to by a speaker of the language before use.

## 7. Evaluation method

See [EVALUATION_REPORT.md](EVALUATION_REPORT.md). In short:

- a **held-out test set** of voter questions written by someone who has not seen the
  cards' paraphrases, each labelled with the expected card (or C-000 / C-001);
- metrics per language: correct card, wrong card (the costly error), refused;
- **unsupported answers:** by design always zero; checked by confirming every reply's text
  equals a card or a system line;
- off-topic and partisan questions must be refused;
- speech: word error rate per provider and language, and end-to-end correct-card rate for
  spoken questions.

## 8. Tools

Python 3.11+, FastAPI, scikit-learn (TF-IDF), SQLite (request log), ffmpeg; Meta WhatsApp
Cloud API, Twilio Voice, YarnGPT and Deepgram APIs. No large language model is used to
answer questions. Parts of the code were drafted with an AI coding assistant and reviewed,
run and tested by the team (see the README's "AI assistance" section).
