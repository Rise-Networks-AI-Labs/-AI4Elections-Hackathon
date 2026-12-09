# Safety, Privacy and Limitations Statement: Verity

## 1. Compliance with hackathon rules

- [x] **No live or institutional system accessed or tested.** Verity never calls or scrapes INEC
  portals (voter verification, polling unit locator, IReV). Card answers come from
  published documents, downloaded and listed in `sources/`.
- [x] **Only synthetic, public or authorised data.** Cards are written by the team from public
  official documents; the organisers' synthetic FAQ provides the question list; test
  questions are written by the team. No real voters' messages are collected.
- [x] **Nonpartisan.** No candidate or party names in any card; partisan questions get card
  C-001 ("Verity only explains how voting works"). No persuasion, targeting or profiling.
- [x] **Human oversight.** Every answer is written and checked by people before it can be
  served; Verity decides nothing about any person.

## 2. Risk register

| Risk | Who could be harmed | Likelihood | Impact | Mitigation | Residual |
|---|---|---|---|---|---|
| **Wrong card** (answer to a different question) | A voter acting on an answer that doesn't fit their situation | Medium | Medium–High | Conservative refusal threshold set from data; distinct paraphrases; held-out evaluation; every answer shows its source | Low–Medium |
| **Outdated card** (rule or date changed) | Voters relying on old guidance | Medium | High | `checked_on` per card; recheck against sources before each cycle; reload without restart | Medium |
| **Over-refusal** (valid question refused) | Voters who then have to look elsewhere | Medium | Low | Refusal points to the official INEC route; refusal rate monitored | Low |
| **Bias against a language or accent** | Pidgin speakers, Yoruba/Hausa/Igbo speakers, strong accents | High (speech) | Medium | Separate Pidgin index; "English or Pidgin?" check; voice and text both available; per-language evaluation | Medium: no reviewed Yoruba, Hausa or Igbo cards yet |
| **Privacy breach** | Voters whose number or voice is exposed | Low (our side) | High | Verity stores no text, transcripts, audio, phone numbers or IDs; log has no such columns; secrets only in `.env` | Third-party retention (see §3) |
| **Misuse by bad actors** (screenshot out of context, fake "Verity" accounts) | The public | Medium | Medium | Every answer includes its source; official channels to be listed publicly | Medium |
| **Adversarial manipulation** (spam, forged webhooks, prompt-style tricks) | Service availability, costs | Medium | Low–Medium | Webhook signatures checked (Meta HMAC, Twilio signature); 10 messages/minute per WhatsApp sender; duplicate messages dropped; no language model to manipulate | Low |
| **Over-reliance** (treating Verity as INEC) | Voters | Medium | Medium | Footer and replies say answers come from INEC sources; refusals point to INEC; "not approved for operational use" | Medium |
| **Wrong pronunciation in generated audio** | Listeners, especially in Pidgin | Medium | Medium | Clips are listened to before use; text is always sent alongside on WhatsApp | Low–Medium |

## 3. Privacy and data protection

Assessed against Nigeria's Data Protection Act 2023 (NDPA).

**What Verity itself stores:** a request log with time (UTC), channel, language, card ID,
match score, whether it refused, latency and an error code. `RequestLog.log_request` has
no parameter for text, transcripts, audio or sender IDs, so personal data can't be logged
by mistake. Audio is processed in memory and dropped after transcription. A sender's ID
is held in memory only, for at most 30 minutes (the 10-per-minute rate limit, a pending
voice question for 10 minutes, and an "English or Pidgin" choice for 30 minutes), and
never written anywhere. WhatsApp message IDs are kept in memory for 1 hour to drop
duplicates. Phone callers' numbers are never read.

**What third parties process** (under their own terms, not controlled by us):

| Service | What it receives | Notes |
|---|---|---|
| Meta (WhatsApp Cloud API) | Messages, voice notes, phone numbers | Inherent to using WhatsApp |
| Twilio (phone line) | The call audio and caller's number; Twilio's speech recognition produces the transcript | No recording is requested by Verity. **[TO FILL: check Twilio's retention of call logs and speech results.]** |
| Speech-to-text provider | The voice note audio | **YarnGPT's documentation says uploaded transcription audio is kept for 12 months and the transcript after that.** **[TO FILL: the chosen provider and its retention.]** |
| YarnGPT text-to-speech | Card text only (no personal data) | |

**Lawful basis and consent:** **[TO FILL with a legal reviewer.]** Likely basis: the user
starts the conversation to get public information. Before real use, a short notice at
first contact should say that messages pass through Meta/Twilio and the speech provider,
and that Verity stores nothing about the user.

**Minimisation:** no accounts, no profiles, no personal data fields. **Retention:** request
log only, kept for **[TO FILL: e.g. 90 days]** then deleted. **Access control:** the
`/v1/reload` endpoint needs a secret token; API keys live only in `.env` (never in the
repository).

## 4. Known limitations

- Only answers questions that have a card. Anything else gets "we can't confirm that".
- No personal lookups: Verity can't check registration status or find someone's polling unit.
- Live in English and Pidgin only; Yoruba, Hausa and Igbo speakers are asked to use
  English or Pidgin.
- Matching is lexical (TF-IDF): a question worded very differently from every paraphrase
  may be refused, and two cards with similar wording can be confused.
- Speech recognition for Pidgin and Nigerian languages is weaker than for standard English.
  **[TO FILL: measured word error rates.]**
- The phone line responds turn by turn (a short pause after the caller stops speaking);
  it does not stream.
- WhatsApp test numbers and tokens expire; the prototype runs on test credentials.
- The system lines in Pidgin were drafted by the team and need native-speaker review.
- **[TO FILL: evaluation results and their limits, e.g. size of the test set.]**

## 5. Conditions for further testing

Before any use with real voters:

1. **INEC review and sign-off** of every card and of the "official INEC route" in C-000.
2. **Native-speaker review** of every Pidgin (and later Yoruba, Hausa, Igbo) card, system line and audio clip.
3. **Legal review** of data protection (NDPA 2023), the privacy notice, and third-party processing agreements.
4. **Independent security review** of the deployment (webhook endpoints, secrets, rate limits).
5. **Evaluation at scale:** a held-out test set large enough for per-language results with
   confidence intervals (**[TO FILL: target size, e.g. at least 100 questions per language]**),
   including real phrasing gathered with consent.
6. **Usability testing** with consenting voters from target groups (low literacy, visual
   impairment, feature-phone users, Pidgin speakers).
7. A plan for keeping cards current, with named owners.

## 6. Statement

"This prototype is not approved for operational electoral deployment."

Signed: **[TO FILL: team representative]**, **[TO FILL: date]**
