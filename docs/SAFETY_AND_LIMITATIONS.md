# Safety, Privacy and Limitations Statement: Ẹ̀rí

## 1. Compliance with hackathon rules
- [x] **No live or institutional system accessed or tested.**
  - IReV and other INEC systems are never called.
  - `inec.gov.ng` and `inecelectionresults.ng`, with their subdomains, are blocked in code before every request and on redirects (`eri/collect/http.py`). Tests cover this.
  - The EC8A comparator is not built. When it is, it will use only the organisers' synthetic pack, through a mock reference service.
- [x] **Only synthetic, public or authorised data.**
  - The archive comes from public fact-check pages.
  - Test media are synthetic degradations stamped `TEST SAMPLE`.
  - There is no voter register and no biometrics.
- [x] **Nonpartisan.** There are no persuasion, microtargeting or profiling features.
- [x] **Human oversight for consequential decisions.**
  - Every report is tied to a named reviewer.
  - Confirm and reject decisions are written to `audit_log`.
  - The tool takes no automatic action.

## 2. Risk register
| Risk | Who could be harmed | Likelihood | Impact | Mitigation | Residual |
|---|---|---|---|---|---|
| False positive: genuine new footage matched to an old item | Witnesses, communities, honest reporters | Medium | High | Each signal shown separately; the `possible` band sits below `strong`; side-by-side links; human confirmation; no verdict wording; outlet verdicts stripped | Medium; depends on reviewer care |
| False negative: a missed match read as proof of newness | Public, fact-checkers | Medium | Medium | The report says "not found in archive of N items" and that this does not mean the item is new or authentic | Medium |
| Bias against language/group/region: thin archive coverage for some regions and languages | Communities that are less covered | High | Medium | Coverage gaps stated in `DATASHEET.md`; not-found wording; no claim of language coverage | Medium |
| Privacy breach / re-identification: faces of private people in uploads | People in election photos | Low | High | No face recognition; uploads deleted after 24 h; the bot stores no user data; the archive is not distributed | Low |
| Misuse by bad actors to discredit real incidents or attack opponents | Public, institutions, candidates | Medium | High | API needs a reviewer key; the bot answers only allow-listed users in private chats; no verdict output; nonpartisan design | Medium (no rate limits yet) |
| Adversarial manipulation: heavy edits, collages or AI regeneration to evade matching | Public | Medium | Medium | Mirror search; robust local features; residual gap stated in §4 | Medium–High |
| Over-reliance by users (automation bias) | Public, fact-checkers | Medium | Medium | Every report carries "This tool reports evidence. A person decides."; no combined score | Medium |
| Archive poisoning through wrong confirmations | Fact-checkers, public | Low today | Medium | Decisions logged with the reviewer's name. Confirmed items do not enter the archive yet | Low today |
| Copyright objection from outlets | Outlets | Medium | Medium | Images kept on team machines, never published or committed; removal on request; permission requests [fill in: status] | Low–Medium |
| Results sheets read as fraud (once EC8A exists) | Voters, INEC, candidates | n/a now | High | Not built. When built: synthetic sheets only, and output says "differences for human review" | n/a |

## 3. Privacy and data protection
- **Personal data collected:**
  - The API stores each upload under a random id for at most 24 hours. It also stores the report and the reviewer's name.
  - The Telegram bot stores nothing about the people who use it: no phone numbers, profiles or chat history.
  - The bot's allow-list is a set of Telegram user ids set by the operator in `.env`.
  - The bot token is redacted from logs.
- **Lawful basis:** [fill in after the legal/data-protection mentor clinic]. The intended basis is legitimate interest for verified fact-checkers, with data minimisation.
- **Minimisation:**
  - The archive stores fingerprints (pHash, dHash, ORB features), links, dates, titles and descriptions (with verdict labels removed), and review decisions.
  - Original archive images stay on team machines for fingerprinting and testing only.
  - Thumbnails are not stored yet.
- **Retention and deletion:** `python -m eri.retention`, scheduled hourly, deletes uploads older than 24 hours. Files a reviewer moves into `data/uploads/saved/` are kept.
- **Access controls:**
  - The API requires `X-API-Key`, mapped to a reviewer name.
  - The bot works only in private chats and only for allow-listed users.
  - Keys are held in plain text in `.env`. Hashed credentials, rate limits and encrypted storage are required before any pilot and are not built.
- **Anonymisation:** no identification is attempted, and no face data is extracted or stored.
- **Secrets:** read from `.env`, which is gitignored. Everything under `data/` is gitignored.

## 4. Known limitations
- **Images only.**
  - Video is not supported. The bot replies that video is not built yet.
  - The EC8A result-sheet comparator is not built.
  - Multilingual caption/claim matching is not built. No language accuracy is claimed.
  - There is no web review screen; review happens through the API or the bot's text report.
- **Archive coverage.**
  - It can only find what fact-checkers have already published: 4 outlets, mostly English, mostly recent state elections.
  - TheCable Fact Check is missing.
  - Content that spread only on closed platforms is found only if a fact-checker archived it.
- **Hard cases.** Heavy edits, collages, large overlays and AI-regenerated images can defeat matching. Flat graphics match less reliably.
- **Look-alike scenes** (crowds, queues, polling units) reach the `possible` band. They have not reached `strong` in tests.
- **Small evaluation sample.**
  - Thresholds were tuned on small tests and checked unchanged on a sample of 30 real images.
  - The 8 strong negatives still need human review.
  - Synthetic degradations do not fully reproduce real WhatsApp copies.
- **No knowledge of events.** The tool knows nothing about what happened at a polling unit. A match shows only what was published.
- **Learning is not wired up.** Confirmed matches are logged but do not yet add the query to the archive.

## 5. Conditions for further testing
- A written agreement with a fact-checking organisation, using its own reviewers.
- Written permission from outlets whose media is indexed.
- Written INEC authorisation before any access to IReV or any production system.
- Before a pilot:
  - an independent security and privacy review;
  - hashed credentials, rate limits and encrypted storage;
  - a named complaints process.
- A legal review of copyright and of the NDPA lawful basis.
- User research: timed checks with fact-checkers on their own past cases [fill in: done or not done before submission].
- A validation sample larger than 30 images per degradation, plus human review of the strong negatives and a real-pairs test.

## 6. Statement
"This prototype is not approved for operational electoral deployment."

Signed: [fill in: team rep], [fill in: date]
