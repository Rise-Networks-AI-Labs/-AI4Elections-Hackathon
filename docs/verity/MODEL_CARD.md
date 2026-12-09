# Model / System Card: Verity

## Summary

Verity is a voter-information assistant that answers questions about how to vote by
**selecting** a pre-written, human-checked answer card and replying with its exact text
and source. It is a retrieval system, not a generative one.

| | |
| --- | --- |
| System type | Retrieval: TF-IDF matcher (character 2–4-grams + word 1–2-grams) over card questions and paraphrases, with a refusal threshold |
| Speech | Speech-to-text by an external provider (Deepgram or YarnGPT, **[TO FILL: chosen provider]**); Twilio speech recognition on the phone line; YarnGPT text-to-speech for card audio |
| Version | 0.1.0 (engine), December 2026 |
| Authors | Team Verity: Fakorode Henry (backend), Muiz Adeyemi (AI/ML, evaluation), Yusuf Abdulwahab (cards, frontend) |
| Languages | English and Nigerian Pidgin live; Yoruba, Hausa and Igbo supported by the engine but no reviewed cards yet |
| Channels | Phone call (Twilio), WhatsApp, web; Instagram planned |
| Licence | Code MIT; docs and data CC BY 4.0 |

## Intended use

**Primary users:** Nigerian voters asking practical questions about registration, PVCs,
voting day, accessibility, results announcements, security reporting, observers and
spotting misinformation.

**Intended tasks:** return the official answer to a "how do I…" voting question, with its
source; say "we can't confirm that" and give the official INEC route when no card fits;
refuse partisan questions.

**Out-of-scope uses:**

- declaring or predicting results, or commenting on candidates or parties;
- persuasion, campaigning or microtargeting of any kind;
- checking an individual's registration status or polling unit (Verity never calls live INEC systems);
- deciding anyone's eligibility, or giving legal advice about a specific case;
- fact-checking arbitrary claims: for a forwarded message, Verity gives the official
  guidance on the topic, not a verdict on the message;
- operational deployment in a real election without the approvals in
  [SAFETY_AND_LIMITATIONS.md](SAFETY_AND_LIMITATIONS.md).

## Training and data

There is no trained model in the usual sense. The TF-IDF index is built at start-up from
the answer cards: each card's question plus its paraphrases, per language. See
[DATASHEET.md](DATASHEET.md).

- Card set: 20 questions from the organisers' synthetic FAQ (C-101 to C-120) plus new ones
  (C-121 onwards), each in English and Pidgin. **[TO FILL: number of live cards per language.]**
- Answer text: written from official INEC publications and the Electoral Act 2026, cited per card.
- All card questions and paraphrases are written by the team; no real voters' messages are used.
- The refusal threshold is chosen from 20 synthetic off-topic questions.
- Speech-to-text and text-to-speech are third-party models used as-is; we did not train them.

## Evaluation

**[TO FILL from Muiz's evaluation.]** Planned table, on a held-out set of questions
written without seeing the card paraphrases:

| Slice | n | Correct card | Wrong card | Refused | Unsupported answers | Notes |
|---|---|---|---|---|---|---|
| English, typed | | | | | 0 (by design) | |
| Pidgin, typed | | | | | 0 (by design) | |
| English, spoken | | | | | 0 (by design) | |
| Pidgin, spoken | | | | | 0 (by design) | |
| Off-topic (should refuse) | | n/a | | | 0 | |
| Partisan (should get C-001) | | | | | 0 | |

"Wrong card" is the metric that matters most: it is the only way Verity can give a voter
a misleading answer. Precision/recall/F1 can be added per card topic if the test set is
large enough.

Development check only (dummy cards, **not** a result): on the 6 development cards, holding
out each of 31 paraphrases at THRESHOLD = 0.338 gave 27 correct, 3 wrong card, 1 refused.

**Baseline:** **[TO FILL]**, e.g. word-only TF-IDF or exact keyword match, on the same test set.

## Error analysis

Known and expected failure modes:

| Failure | Example (development cards) | Consequence | Who bears it |
|---|---|---|---|
| Wrong card when two cards share vocabulary | "Dem go know who I vote?" (secrecy) matched the polling-unit card | Voter gets an answer to a different question, with a correct source | The voter, who may be confused or misinformed about their actual question |
| Over-refusal | A valid question phrased unusually scores below the threshold | Voter is told "we can't confirm" and pointed to INEC | The voter, who must look elsewhere (safe failure) |
| Partisan-card over-match | "Person fit see who I vote for?" matched C-001 ("who should I vote for") | Voter is told Verity doesn't discuss candidates | The voter (safe, but unhelpful) |
| Speech recognition error | Pidgin heard as garbled English | Wrong card or refusal | Voters who speak Pidgin or have strong accents |

Mitigations: distinct paraphrases per card, more paraphrases for confusable cards, the
held-out evaluation, and a conservative threshold (refusing is safer than a wrong card).

## Fairness and bias

- Typed English and Pidgin are matched in separate indexes, and the matcher picks the
  language, so Pidgin is not forced through English.
- Speech recognition is likely weaker for Pidgin, Nigerian languages and some accents
  than for standard English. **[TO FILL: word error rate per language from the bake-off.]**
- Yoruba, Hausa and Igbo users currently get "Verity is still learning {language}" and are
  asked to use English or Pidgin: a real gap until reviewed cards exist.
- Voters with a visual impairment or low literacy can use the phone line or voice notes.

## Uncertainty and abstention

- **Matching confidence:** the card score (0 to 1). Below `THRESHOLD`, Verity abstains
  with C-000 and the official INEC route. THRESHOLD is set from data
  (`make threshold`) and recorded in the README with its date.
- **Language confidence (voice):** if the speech provider reports the language with
  confidence below `LANG_MIN`, Verity asks "English or Pidgin?" instead of guessing.
  **[TO FILL: LANG_MIN from the bake-off, if the chosen provider reports confidence.]**
- **Two questions in one message:** Verity answers the best match and adds "Ask one
  question at a time".

## Human oversight

- Every answer is written and checked by people before it can be served; non-English cards
  need a named native-speaker reviewer (enforced by the export script).
- Generated card audio is listened to before use.
- Cards are updated by editing the spreadsheet, re-exporting and calling `/v1/reload`;
  a bad file is rejected and the previous cards stay live.
- The request log (time, channel, language, card ID, score, refused, latency, error code)
  supports auditing which cards are served and how often Verity refuses, without
  recording what anyone said.

## Ethical and legal considerations

- **Nonpartisan:** no candidate or party names in any card; partisan questions are refused
  with C-001; rumour replies give the official guidance without calling anything "false".
- **No invented rules:** answers come only from cited official sources; nothing is generated.
- **No live systems:** Verity never calls INEC portals (voter verification, polling unit
  locator, IReV).
- **Data protection (NDPA 2023):** Verity stores no message text, transcripts, audio, phone
  numbers or account IDs. Third parties (Meta, Twilio, the speech provider) process
  messages and audio under their own terms; see [SAFETY_AND_LIMITATIONS.md](SAFETY_AND_LIMITATIONS.md).
- **Misuse:** someone could screenshot a refusal or an answer out of context; every
  answer carries its source so it can be checked.

## Maintenance

- Owner: Team Verity. **[TO FILL: contact for issues, e.g. a team email or GitHub issues.]**
- Cards are rechecked against sources before each election cycle (`checked_on` per card).
- After any card change: export, rerun `make threshold`, rerun the evaluation, then reload.
- Monitoring: refusal rate and card frequency from the request log; a rising refusal rate
  signals missing cards.
