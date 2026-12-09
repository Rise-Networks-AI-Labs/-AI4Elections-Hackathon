# Problem Statement: Verity

**Track:** 3, Inclusive and Multilingual Electoral/Civic Technology
**Problem statement:** 3A, voter-information assistant (answers only from approved, cited sources, in English, Pidgin, Hausa, Yoruba and Igbo, by text and voice)
**Team:** Verity (Fakorode Henry, Muiz Adeyemi, Yusuf Abdulwahab)

## Who

Nigerian voters who have a practical question about how to take part in an election:
how to register, how to collect or replace a PVC, where and when to vote, what help
exists for voters with disabilities, and how to report problems. In particular:

- voters who are more comfortable in Nigerian Pidgin or a Nigerian language than in formal English;
- voters with low literacy or a visual impairment, for whom speaking and listening is easier than reading;
- voters with a basic feature phone and little or no data, who can make a call but not browse.

## The pain

Official answers exist, in INEC publications and the Electoral Act, but they are long,
written in formal English, and spread across documents and web pages. When people
can't find a clear answer quickly, they ask friends or forward messages on WhatsApp.
Wrong information spreads the same way: a viral message about a changed date, a
required document or a "new rule" can stop someone from voting.

General-purpose chatbots don't solve this. They can produce fluent, confident answers
that are not in any official source, which is exactly the harm this track's brief warns
about ("no invented electoral rules or dates").

## What Verity does about it

Verity answers voters' "how do I vote?" questions on the channels they already use
(a phone call, WhatsApp, the web, and later Instagram), by text or voice, in English and
Pidgin first.

Every answer is a short, pre-written **answer card**, taken from an official INEC source,
checked by a person, and quoted with its source. Verity's software only matches the
question to the best card. If no card matches well enough, it says it can't confirm and
points to the official INEC route. It refuses partisan questions. There is no language
model writing answers at any point, so Verity cannot invent a rule.

## What success looks like

- Zero unsupported answers: every reply is a reviewed card or a fixed refusal.
- Correct card for most real questions, measured per language on a held-out test set.
- Off-topic and partisan questions refused.
- Usable by voice on any phone, and in Pidgin, with native-speaker sign-off.

**This prototype is not approved for operational electoral deployment.**
