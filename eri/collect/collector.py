"""Collect article-body and featured images from public election fact-checks into <out>/manifest.csv and <out>/images/.

Resumable: <out>/collect_state.json remembers article URLs, image URLs and image fingerprints already
handled, so a rerun skips them. The manifest is appended to, never rewritten.
Nothing here is committed: <out> is data/ by default, which is gitignored (AGENTS.md rules 8, 10).
"""
from __future__ import annotations

import csv
import json
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import cv2
import numpy as np

from ..matcher.hashing import hamming, phash
from ..wording import has_verdict_word
from .http import BlockedHost, Disallowed, FetchError, PoliteClient
from .sources import MIN_SIDE, ArticleRef, Source

MANIFEST_COLUMNS = ["file", "source_url", "outlet", "published", "title", "description", "image_url", "election"]
DUP_DIST = 4  # pHash distance counted as the same picture
_EXT = {"image/jpeg": "jpg", "image/jpg": "jpg", "image/png": "png", "image/webp": "webp"}


@dataclass
class OutletStats:
    found: int = 0
    new: int = 0
    images_saved: int = 0
    skipped_small: int = 0
    skipped_duplicate: int = 0
    skipped_other: int = 0
    titles_to_check: int = 0   # saved rows whose title/description still has a verdict word (rule 1)
    errors: list[str] = field(default_factory=list)


class State:
    def __init__(self, path: Path):
        self.path = path
        data = json.loads(path.read_text()) if path.exists() else {}
        self.articles: set[str] = set(data.get("articles", []))
        self.images: set[str] = set(data.get("images", []))
        self.hashes: list[str] = list(data.get("hashes", []))

    def is_duplicate(self, h: str) -> bool:
        return any(hamming(h, k) <= DUP_DIST for k in self.hashes)

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"articles": sorted(self.articles), "images": sorted(self.images),
                                   "hashes": self.hashes}, indent=0))
        os.replace(tmp, self.path)


def _safe_slug(slug: str) -> str:
    s = re.sub(r"[^a-z0-9-]+", "-", slug.lower()).strip("-")
    return (s or "article")[:80]


def _one_line(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _append_rows(manifest: Path, rows: list[dict]) -> None:
    new = not manifest.exists() or manifest.stat().st_size == 0
    with open(manifest, "a", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=MANIFEST_COLUMNS)
        if new:
            wr.writeheader()
        wr.writerows(rows)


def _download_image(client: PoliteClient, url: str) -> tuple[bytes, str, np.ndarray] | str:
    """Returns (bytes, ext, decoded image) or a skip reason."""
    r = client.get(url)
    if r.status_code != 200:
        return f"HTTP {r.status_code}"
    ctype = r.headers.get("content-type", "").split(";")[0].strip().lower()
    ext = _EXT.get(ctype) or (m.group(1).lower().replace("jpeg", "jpg")
                              if (m := re.search(r"\.(jpe?g|png|webp)$", url.split("?")[0], re.I)) else None)
    if ext is None:
        return f"not an image ({ctype or 'no type'})"
    img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return "undecodable"
    return r.content, ext, img


def collect_article(client: PoliteClient, source: Source, ref: ArticleRef, out: Path, state: State,
                    stats: OutletStats) -> list[dict]:
    html = ref.html
    if html is None:
        html = client.get(ref.url).text
    if hasattr(source, "resolve_featured"):
        source.resolve_featured(ref)
    meta, image_urls = source.extract(html, ref)
    folder = out / "images" / source.name
    folder.mkdir(parents=True, exist_ok=True)
    slug, n, rows = _safe_slug(ref.slug), 0, []
    for url in image_urls:
        if url in state.images:
            stats.skipped_duplicate += 1
            continue
        try:
            got = _download_image(client, url)
        except (BlockedHost, Disallowed, FetchError) as e:
            stats.skipped_other += 1
            stats.errors.append(f"{url}: {e}")
            continue
        state.images.add(url)
        if isinstance(got, str):
            stats.skipped_other += 1
            continue
        data, ext, img = got
        if min(img.shape[:2]) < MIN_SIDE:
            stats.skipped_small += 1
            continue
        h = phash(img)
        if state.is_duplicate(h):
            stats.skipped_duplicate += 1
            continue
        n += 1
        while (folder / f"{slug}_{n}.{ext}").exists():
            n += 1
        name = f"{slug}_{n}.{ext}"
        (folder / name).write_bytes(data)
        state.hashes.append(h)
        rows.append({"file": f"{source.name}/{name}", "source_url": meta.source_url, "outlet": meta.outlet,
                     "published": meta.published, "title": _one_line(meta.title),
                     "description": _one_line(meta.description), "image_url": url, "election": meta.election})
        stats.images_saved += 1
    if rows and has_verdict_word(rows[0]["title"] + " " + rows[0]["description"]):
        stats.titles_to_check += len(rows)
    return rows


def run(sources: dict[str, Source], outlets: Iterable[str], terms: Iterable[str], since: date,
        max_articles: int, out: Path, client: PoliteClient, dry_run: bool = False, log=print,
        until: date | None = None) -> dict[str, OutletStats | str]:
    """Collect from each outlet in turn. Returns stats per outlet, or a skip reason string."""
    out = Path(out)
    state = State(out / "collect_state.json")
    results: dict[str, OutletStats | str] = {}
    terms = list(terms)
    if not dry_run:
        out.mkdir(parents=True, exist_ok=True)
    for name in outlets:
        source = sources[name]
        if source.skip_reason:
            results[name] = source.skip_reason
            log(f"[{name}] skipped: {source.skip_reason}")
            continue
        stats = results.setdefault(name, OutletStats())
        try:
            refs = source.find_articles(terms, since, max_articles, with_content=not dry_run, until=until)
        except (BlockedHost, Disallowed, FetchError) as e:
            stats.errors.append(str(e))
            log(f"[{name}] listing failed: {e}")
            continue
        stats.found = len(refs)
        fresh = [r for r in refs if r.url not in state.articles]
        stats.new = len(fresh)
        if dry_run:
            for r in refs:
                mark = "" if r in fresh else "  (already collected)"
                log(f"[{name}] {r.published}  {r.title[:90]}  {r.url}{mark}")
            continue
        for i, ref in enumerate(fresh, 1):
            try:
                rows = collect_article(client, source, ref, out, state, stats)
            except (BlockedHost, Disallowed, FetchError) as e:
                stats.errors.append(f"{ref.url}: {e}")
                log(f"[{name}] {ref.url}: {e}")
                continue
            if rows:
                _append_rows(out / "manifest.csv", rows)
            state.articles.add(ref.url)
            state.save()
            log(f"[{name}] {i}/{len(fresh)} {ref.slug[:60]}: {len(rows)} image(s)")
    return results
