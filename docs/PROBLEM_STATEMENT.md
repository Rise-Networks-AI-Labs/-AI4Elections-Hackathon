# Problem Statement: Ẹ̀rí

**Track:** 1, AI and Trustworthy Electoral Information.

**Brief:** example problem 1B (claim matching), extended from text claims to election images. It follows 1D's principle: the tool guides verification and does not issue a real/fake verdict.

**Team:** Mustopha Hammed (lead) and EL Mustapha Abimbola ([fill in: organiser confirmation of team membership]).

## Who
The users are fact-checkers and verification editors at Nigerian fact-checking organisations, such as Dubawa, CDD Fact Check, FactCheckHub (ICIR) and the Nigerian Fact-Checkers' Coalition. Most of all, they are the people staffing election-day situation rooms. The public is not a direct user.

## Pain
On election days, photos that were already debunked come back with new captions: old violence, crowds from another state, earlier result sheets. Each one is checked again from scratch. Fact-checkers run reverse image searches through general-purpose engines. Those engines index the whole web, not the Nigerian fact-check record, and give no structured evidence the team can log. That costs minutes per item, at the time when minutes matter most.

## What Ẹ̀rí does
A fact-checker submits an image through the API or a private Telegram bot. Within about two seconds, Ẹ̀rí searches an archive of images from published Nigerian fact-checks. The report contains:
- up to 5 candidates, each with outlet, date, title and link;
- each matching signal shown separately (geometric inliers, spread, hash distance, mirrored);
- one of three labels: `strong`, `possible` or `not_found`;
- the archive size and the date it was last updated;
- the note "This tool reports evidence. A person decides."

A named reviewer confirms or rejects each candidate, and every decision goes to an audit log. "Not found" is reported as "not found in archive of N items". It never implies an item is new or authentic.

## What it does not do
- It does not judge whether an item or its claim is true.
- It makes no fraud findings.
- It takes no automatic action.
- It does no face recognition.
- It never accesses INEC or IReV systems.
- It does not handle video, EC8A result sheets or multilingual claim matching. These are not built in this version; see `SAFETY_AND_LIMITATIONS.md` §4.

## Success looks like
- The right archive item is in the top 5 for common re-share edits: compression, crop, caption, screenshot, mirror and WhatsApp-style copies.
- Unseen images get zero confident (`strong`) matches.
- An answer arrives fast enough for a situation room.

Current measurements are in `EVALUATION_REPORT.md`.
