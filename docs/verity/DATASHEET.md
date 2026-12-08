# Datasheet: Verity answer cards

Covers `data/cards/cards.csv` (the real cards), `data/cards/dev_cards.csv` (dummy cards),
`tests/dev_offtopic.csv` (off-topic questions) and `data/spelling_variants.csv`.

1. **Motivation.** Created by Team Verity for the #AI4Elections Hackathon (Track 3) so that
   every answer Verity gives is a fixed, human-checked text from an official source.
   Not separately funded.

2. **Composition.**
   - **Each record** is one card in one language. Columns:
     `card_id, faq_id, topic, lang, question, paraphrases, answer, source_title, source_url, source_section, checked_on, status, reviewer, audio_file`.
     | Field | Meaning |
     | --- | --- |
     | `card_id` | `C-000` can't confirm; `C-001` partisan refusal; `C-1NN` the organisers' FAQ-0NN; `C-121+` new questions; `C-9xx` dummy development cards |
     | `faq_id` | The organisers' FAQ ID, if any |
     | `topic` | registration, pvc, voting_day, accessibility, results, security, misinformation, observers, system |
     | `lang` | en, pcm (Nigerian Pidgin), yo, ha, ig |
     | `question`, `paraphrases` | How voters might ask (paraphrases separated by `\|`); these are what the matcher compares against |
     | `answer` | The reply text, 60 words maximum |
     | `source_*` | Title, URL and section of the official source |
     | `checked_on` | Date the answer was last checked against the source |
     | `status` | draft, checked, reviewed, live; only live entries are served |
     | `reviewer` | Native-speaker reviewer (required for reviewed or live non-English entries) |
     | `audio_file` | Optional clip path (default `audio/<card_id>.<lang>.ogg`) |
   - **Counts:** the skeleton has 44 rows (C-000, C-001 and C-101 to C-120, each in English
     and Pidgin), all `draft`. **[TO FILL: final counts of live entries per language.]**
     The development set has 6 cards × 2 languages, all marked live for testing.
     The off-topic set has 20 questions (10 English, 10 Pidgin).
   - **Missing data:** Yoruba, Hausa and Igbo entries do not exist yet; the organisers'
     FAQ has translations of the questions in those languages but no answers.
   - **Synthetic, public or authorised?** The question list comes from the organisers'
     synthetic FAQ; paraphrases are written by the team; answers are paraphrased from
     public official documents. **No personal or sensitive data.**

3. **Collection process.** Questions: the organisers' FAQ (`data/synthetic/voter_info_faq_multilingual.csv`,
   `en` and `pcm_draft` columns), plus questions the team expects voters to ask.
   Answers: written by the team from official INEC publications and the Electoral Act 2026,
   each recorded in `sources/README.md` with its URL, download date and who downloaded it.
   No scraping, and no use of live INEC systems. Time frame: **[TO FILL: dates the cards were written and checked]**.
   **[TO FILL: list the source documents used.]**

4. **Preprocessing.** `scripts/export_cards.py` validates every row and writes
   `cards.json`. At start-up, card texts are normalised exactly like user questions:
   lowercase, tone marks removed, punctuation removed, spelling variants mapped. No
   anonymisation is needed because there is no personal data.

5. **Uses.**
   - Intended: answering voters' process questions in Verity; evaluating the matcher.
   - Must not be used for: legal advice on individual cases; anything partisan; presenting
     answers without their source; training a generative model to produce new electoral
     guidance.

6. **Distribution.** In this repository, licensed CC BY 4.0 (see `LICENSE-DOCS.md`).
   Official source documents remain their publishers' property. Versioned with git; each
   exported `cards.json` corresponds to a commit of `cards.csv`.

7. **Maintenance.** Owner: Yusuf Abdulwahab (card content), with Fakorode Henry (export and
   engine). Recheck every card against its source before each election cycle and whenever
   INEC publishes new guidance; update `checked_on`. Report errors via **[TO FILL: GitHub
   issues or team email]**. No retention issue, since the cards hold no personal data.

8. **Known limitations and biases.**
   - English and Pidgin only so far; no reviewed Yoruba, Hausa or Igbo answers.
   - Paraphrases are written by a small team and may not reflect how different regions,
     age groups or less-educated voters phrase questions.
   - Pidgin spelling varies a lot; `spelling_variants.csv` only covers what the team has added.
   - The off-topic set is small (20 questions), so the threshold may let through
     off-topic questions that share words with a card.
   - Disability-related questions (FAQ-009, FAQ-010) need review by people with lived
     experience. **[TO FILL: who reviewed them.]**
