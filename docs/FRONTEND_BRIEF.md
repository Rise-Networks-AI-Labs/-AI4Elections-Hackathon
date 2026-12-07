# Ẹ̀rí review screen: frontend brief

Save as `docs/FRONTEND_BRIEF.md`. AGENTS.md rules always win over this brief.

## Goal

A web review screen that a fact-checker can use one-handed on a phone in a busy election-day situation
room, and that looks sharp on a laptop at Demo Day. It's calm, fast and obvious. It is **not** a
marketing site, a dashboard or a single-page app.

Success test: a first-time reviewer submits an image, understands the report and confirms a match in
under 60 seconds, on a 360 px phone and on a 1440 px laptop, without being told how.

## Stack (keep it boring)

- Served by the existing FastAPI app under `/app`. Jinja2 templates in `eri/web/templates/`, static files in
  `eri/web/static/`. No separate frontend project, no Node, no build step.
- HTMX for the few dynamic bits (submit, decide), **vendored** (no CDN). Every page must still work with
  JavaScript off (forms post normally), with HTMX as progressive enhancement.
- One hand-written CSS file with design tokens as CSS custom properties. No Tailwind, no CSS framework,
  no icon font. Inline SVG icons, at most about 8 of them.
- One small vanilla JS file (under 3 KB) for the overlay toggle, drag and drop, paste and image preview.
- **Budget per page:** CSS under 20 KB, own JS under 3 KB, HTMX about 16 KB gzipped, no web fonts.

## Part 1: backend pieces the UI needs

Check `main` first. If `feat/evidence-and-learn` has already merged, skip whatever exists.

1. **Thumbnails:** one JPEG per archive item, longest side at most 320 px, stored under the archive
   directory, plus a backfill command for existing items. Never serve original archive images.
2. **Matched points:** for each candidate, return the inlier pairs as normalised coordinates (0–1) in
   query space and archive space. Cap at 60 pairs, chosen spread across the image.
3. **Learn loop:** a `confirm` decision adds the query to the archive under the reviewer's name, logged in
   `audit_log`. A `reject` adds nothing. Once a report has a decision, it cannot be decided again.
4. **Image routes (signed-in only):**
   - `/app/media/upload/{report_id}`: the uploaded image, only for the reviewer who submitted it, only
     until the 24-hour deletion. Afterwards return 410, and the page shows "Upload deleted after 24 hours".
   - `/app/media/thumb/{item_id}`: an archive thumbnail.
   - Both send `Cache-Control: private` and `X-Content-Type-Options: nosniff`.

## Information architecture

```
/app/login            sign in with a reviewer API key
/app                  -> redirects to /app/submit
/app/submit           check an image (the home screen)
/app/reports          recent reports (20 per page)
/app/reports/{id}     one report: the evidence and the decision
```

Top bar on every signed-in page: the wordmark "Ẹ̀rí" (it links to Submit), then "Check an image",
"Reports", the reviewer's name and "Sign out". On screens under 640 px, the navigation becomes a bottom
tab bar (Check, Reports, Account) that the thumb can reach. No hamburger menu.

## Screens

### 1. Sign in

A centred card at most 400 px wide: the wordmark, one line ("Evidence for fact-checkers. A person decides."),
an "API key" password field with a show/hide toggle, a "Sign in" button and the error "That key isn't
recognised." The key goes into a signed, HttpOnly, Secure, SameSite=Strict session cookie (secret from
`ERI_SESSION_SECRET`). The key never appears in a URL or in the HTML. Sessions expire after 12 hours.

### 2. Check an image (home)

```
┌───────────────────────────────────────────────┐
│  Check an image                               │
│  ┌─────────────────────────────────────────┐  │
│  │   Drop an image here, paste it, or      │  │
│  │   [ Choose image ]   [ Take photo ]     │  │  <- "Take photo" on mobile only
│  └─────────────────────────────────────────┘  │
│  JPEG, PNG or WebP, up to 15 MB. Deleted      │
│  after 24 hours.                              │
│                                               │
│  Recent: [thumb] strong · 2 min ago  …        │  <- the reviewer's last 3 reports
└───────────────────────────────────────────────┘
```

- The drop zone takes drag and drop, paste with Ctrl/Cmd+V, file pick and the camera
  (`accept="image/*" capture="environment"`).
- After an image is picked, show a preview with "Search archive" and "Choose another".
- While searching, show a progress state with "Searching the archive…" and a skeleton of the report.
  Never a blank spinner. Then redirect to the report.
- Errors in plain words: "That file isn't an image we can read.", "That file is over 15 MB.",
  "The search didn't finish. Try again in a minute."

### 3. Report (the screen that matters most)

```
DESKTOP (≥ 1024 px)
┌───────────────────────────────────────────────────────────────┐
│ [label pill: Strong match]                                    │
│ Seen before: Premium Times, 17 Jul 2022.            (summary) │
│ Archive: 736 items, updated 27 Nov 2026 · 1.5 s · #a91f       │
│ This tool reports evidence. A person decides.                 │
├───────────────────────────────────────────────────────────────┤
│ Candidate 1 of 5                       [Show matched points ◉]│
│ ┌──────────────────────┐  ┌──────────────────────┐            │
│ │  Submitted copy      │  │  Archive image       │            │
│ │  (points overlay)    │  │  (points overlay)    │            │
│ └──────────────────────┘  └──────────────────────┘            │
│ Matched points 142 · Spread 41% · Hash distance 19 · Mirrored │
│ CDD Fact Check · 17 Jul 2022 · "Video of governor…"  ↗ Source │
│ [ Confirm match ]  [ Reject ]                                 │
├───────────────────────────────────────────────────────────────┤
│ Other candidates                                              │
│ 2  possible  Dubawa · 3 Mar 2024     38 · 12% · 7   [View]    │
│ 3  not_found …                                                │
└───────────────────────────────────────────────────────────────┘

MOBILE (< 640 px): same order, stacked. The two images become a segmented
control [Submitted | Archive | Both]; "Both" shows them stacked. The signals
wrap as chips. Confirm and Reject sit in a sticky bottom bar on the open candidate.
```

- The **header** always carries everything rule 3 requires: label, summary, archive size and updated date,
  the note. Repeat the note in the page footer.
- **Candidates:** the best strong or possible candidate opens by default. Others are compact rows; "View"
  opens a row in place (HTMX swap, no page load). `not_found` rows show only the outlet, date and signals.
- **Side by side:** both images sit in boxes of the same height, `object-fit: contain`, on a neutral
  checkerboard background so crops and padding are visible.
- **Matched points:** an SVG overlay on both images, small circles at each point in the same colour,
  numbered on hover/focus, so point 7 on the left is point 7 on the right. Toggle it with "Show matched
  points" (on by default; the choice is remembered in localStorage). Don't draw lines across the gap
  between the images; they turn into noise on mobile.
- **Signals:** always three separate values with plain labels and a tooltip or footnote saying what each
  one means. Never combine them into one score, a bar or a percentage "confidence".
- **Decision:** "Confirm match" (primary) and "Reject" (secondary). After a click, the area changes to
  "Confirmed by Mustapha · 21:45" or "Rejected by …", and the buttons are gone. Undo is out of scope; say
  so in a small note: "Decisions are logged. Ask an admin to reverse one."
- **Not found:** one calm panel: "Not found in archive of 736 items." plus "This doesn't mean the image
  is new or authentic." and a "Check another image" button.

### 4. Reports

A table on desktop and cards on mobile, showing the time, a thumbnail of the upload (if it still exists),
the label pill, the best candidate's outlet and date, the status (Unconfirmed, Confirmed by X, Rejected by
X) and who submitted it. Filter chips: All, Needs decision, Confirmed, Rejected. 20 per page with
"Load more" (HTMX). Empty state: "No reports yet. Check an image to start."

## Visual design

Direction: **an evidence desk.** Calm and exact, like a good newsroom tool or a forensic viewer. The
images are the hero; the interface stays quiet around them.

- **Colour:** a near-white paper surface and near-black ink, with one accent, deep indigo (#3B3F9E or
  similar), for primary actions, focus and links. Dark mode follows `prefers-color-scheme`.
- **Label colours must not mean true or false.** No red/green verdict semantics anywhere.
  - `strong`: solid ink pill, white text.
  - `possible`: outlined pill in amber ink.
  - `not_found`: neutral grey outline.
  - Each pill also carries its word, so colour is never the only cue.
- **Nonpartisan:** avoid colour schemes tied to Nigerian parties. No green and white, no flags, no
  party-like palettes, no political imagery anywhere in the interface.
- **Type:** the system font stack (no download). Sizes on a modular scale: 14, 16, 20, 24, 32.
  Tabular numerals (`font-variant-numeric: tabular-nums`) for signals, dates and counts. Body line height
  1.5; line length at most 70 characters.
- **Space and shape:** a 4 px spacing grid, 8 px radius for controls, 12 px for cards, hairline 1 px
  borders, no shadows except one subtle shadow on the sticky mobile action bar. No gradients.
- **Motion:** 150 ms fades and slides only, and none when `prefers-reduced-motion` is set.
- **Wordmark:** the text "Ẹ̀rí" in the system font at weight 700, with correct diacritics. No logo
  illustration.

## Responsiveness

Mobile first. Breakpoints at 640 px and 1024 px; the content's maximum width is 1200 px. Test at 360,
390, 768, 1024, 1280 and 1440 px, in portrait and landscape:
- no horizontal scrolling;
- touch targets at least 44 × 44 px;
- the action bar never covers content;
- images never overflow.

## Accessibility (WCAG 2.2 AA)

- Semantic landmarks (header, nav, main, footer), one h1 per page, a "skip to content" link.
- Every control labelled; visible focus ring (2 px accent outline, 2 px offset); keyboard order matches
  the visual order; the overlay toggle is a real button with `aria-pressed`.
- Contrast at least 4.5:1 for text and 3:1 for UI parts, in both themes.
- Alt text: "Submitted copy", "Archive image from CDD Fact Check, 17 Jul 2022". The SVG points are
  `aria-hidden`, and a visible sentence states the matched-point count.
- Status updates (searching, decided) are announced through an `aria-live="polite"` region.

## Language

- All interface strings live in one file per language: `eri/web/i18n/en.json` and `pcm.json`.
- A language switch (English | Pidgin) sits in the account menu and is remembered in the session.
- Pidgin strings are marked "needs native-speaker review" in the pull request.
- In both languages, the labels `strong`, `possible` and `not_found`, the signal names, and the note
  "This tool reports evidence. A person decides." stay identical, and the wording rules apply.

## Security

- CSRF token on every POST form (HTMX sends it as a header).
- A strict Content-Security-Policy: `default-src 'self'; img-src 'self' data:; script-src 'self';
  style-src 'self'; frame-ancestors 'none'`. No inline scripts and no inline styles; the SVG overlay uses
  attributes, not style strings.
- `Referrer-Policy: no-referrer` (so source links don't leak report URLs) and `X-Frame-Options: DENY`.
- Outbound source links open with `rel="noopener noreferrer"`.
- Titles and descriptions from the archive are escaped (Jinja autoescape) and passed through
  `strip_verdict` again before display.

## Telegram link

In the bot's reply, add "View in browser: <ERI_PUBLIC_URL>/app/reports/{id}". Add `ERI_PUBLIC_URL` and
`ERI_SESSION_SECRET` to `.env.example`.

## Tests (synthetic data only)

- Every `/app` page except login redirects when signed out; the API key never appears in rendered HTML.
- The report page contains every rule-3 element; `not_found` wording is exact; no verdict words in any
  rendered page in either language (reuse the `eri/wording.py` checks).
- Confirm writes `audit_log` once, adds exactly one archive item under the reviewer's name, and a second
  confirm is refused; reject adds nothing.
- A reviewer can't load another reviewer's upload (403); an expired upload returns 410.
- CSRF is enforced; the CSP header is present; pages render and forms work without JavaScript.
- Pidgin and English JSON files have the same keys.

## Definition of done

- `ruff check .` and `pytest -q` pass; CI is green.
- Screenshots at 390 px and 1440 px, light and dark, of Submit, Report (strong), Report (not found) and
  Reports are in the PR description. Use synthetic scenes or TEST SAMPLE copies only, never real archive
  images.
- A manual keyboard-only run-through works.
- README section "Review screen" (how to run it and sign in); `docs/SUBMISSION_CHECKLIST.md` ticked;
  `docs/MODEL_CARD.md` "Interfaces" updated.
- Never read or commit `data/` or `.env`.

## Decisions taken when building (feat/web-review, 6 Dec 2026)

Where the build differs from this brief, on purpose:

- **Look:** follows the team's landing page instead of the "evidence desk" palette above: Be Vietnam Pro,
  paper white, ink, indigo `#4B4FF0` for actions and `strong`, highlighter yellow `#FFD84D` for evidence
  (matched points) and the `possible` label, lavender `#EEF0FF` for the evidence stage. Still no red/green
  verdict colours and no party-like palettes; every label also shows its word.
- **No HTMX.** Plain forms with redirects do everything; one small script (about 5 KB, over the 3 KB
  budget) adds drag and drop, paste, previews, the searching state and the matched-points overlay. This
  removes a vendored dependency and keeps every page working without JavaScript.
- **Matched points** are drawn as numbered highlighter dots placed by the script (CSP forbids inline
  styles), not SVG, so they stay round on any image shape. Up to 12 are drawn, chosen spread out.
- **Fonts** (Be Vietnam Pro, SIL Open Font License) are self-hosted in `eri/web/static/fonts/`, trimmed to Latin
  characters with Yoruba marks. No font CDN, because of the Content-Security-Policy.
- **Take photo** opens a live camera view (`getUserMedia`, video only) on phones and laptops, instead of the
  brief's mobile-only file field. That field remains as the fallback for phones on plain `http://`.
- **Language menu** (globe, top right) on every page, instead of on Account. It is a `<details>` with a form, so
  it works without JavaScript. The session cookie's path is `/` so the landing page follows the account's language.
- **Landing photos** (`eri/web/static/img/`, listed in `eri/web/landing.py`): never from the archive; only our own, by
  written permission, or CC BY / CC BY-SA. Altered copies carry "TEST SAMPLE · NOT REAL NEWS".
- **Landing page** at `/`, public, in English or Pidgin (`eri/web/i18n/landing/`), adapted from the team's page. The brief says the review
  screen is not a marketing site; `/app` still isn't. The copy was changed to follow AGENTS.md rules 1, 2, 9
  and 10 and to claim only what is built (no video, no EC8A, no embeddings for images). Its demo is browser only.
- **Candidates:** "View" reloads the report with `?c=N`, so it works without JavaScript. Only strong and possible
  candidates open. A not_found report has nothing to decide and is left out of "Needs a decision".
- **Sign-in** has a photo and, when guest access is on, Guest and Reviewer tabs (links, so they work without
  JavaScript). On the sample archive the Check page offers four ready-made photos.
- **Layout (7 Dec):** cards on a soft two-colour background, like the landing page. Every candidate has its archive
  thumbnail. Sign-in is photo beside form from 860 px; Reports are cards on phones and tablets and a table from 860 px.
  Every page is checked from 320 to 1600 px, in both languages, light and dark.
- **Light/dark button** on the Check page only; the choice (`eri_theme` cookie) applies to every `/app` page.
- **Account** is its own page (name, sign out) instead of a menu, so it works without JavaScript and is
  the third tab on phones.
- **Claim reports** were added (text check), since claim matching (B1) was merged first.
