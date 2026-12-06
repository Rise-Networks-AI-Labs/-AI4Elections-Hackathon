# Fonts

The review screen uses **Be Vietnam Pro** (SIL Open Font License 1.1), the same family as the landing page.
It is self-hosted because the Content-Security-Policy allows no font CDN.

To enable it, put these four files in this folder (from Google Fonts or the
[google/fonts repository](https://github.com/google/fonts/tree/main/ofl/bevietnampro), converted to WOFF2),
plus the licence as `OFL.txt`:

- `BeVietnamPro-Regular.woff2`
- `BeVietnamPro-Medium.woff2`
- `BeVietnamPro-SemiBold.woff2`
- `BeVietnamPro-Bold.woff2`

Without them, pages fall back to the system font. The app only links `fonts.css` when the files exist.
