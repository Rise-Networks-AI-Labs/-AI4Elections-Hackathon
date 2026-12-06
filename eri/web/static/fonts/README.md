# Fonts

**Be Vietnam Pro** (SIL Open Font License 1.1, `OFL.txt`), used by the landing page and the review screen. It is
self-hosted because the Content-Security-Policy allows no font CDN.

Source: [google/fonts, ofl/bevietnampro](https://github.com/google/fonts/tree/main/ofl/bevietnampro). Each TTF was
trimmed and converted with fonttools, keeping Latin, the combining marks Yoruba needs, ₦, arrows and punctuation:

```
pyftsubset BeVietnamPro-Bold.ttf --flavor=woff2 --layout-features='*' \
  --unicodes="U+0020-024F,U+0300-0304,U+0323,U+1E00-1EFF,U+2010-2026,U+2039-203A,U+20A6,U+2190-2193,U+2212,U+2713"
```

Without the files, pages fall back to the system font: the app only links `fonts.css` when they exist.
