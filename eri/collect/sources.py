"""Outlet adapters for archive collection.

Every adapter has the same interface:
    find_articles(terms, since, limit) -> list[ArticleRef]
    extract(article_html, ref=None)    -> (ArticleMeta, list[image_url])

Site structure was checked by hand on 2026-11-27:
- Dubawa, CDD Fact Check, FactCheckHub (ICIR) and RoundCheck expose the public WordPress REST API
  (/wp-json/wp/v2/posts?search=...). Its `content.rendered` is the article body only, so no article
  page has to be fetched.
- FactCheckHub is collected from factcheckhub.com, ICIR's fact-checking site. On it (and on
  icirnigeria.org) the server redirects some API queries that add `_fields`/`orderby`/`order` to the
  homepage, while plain queries return JSON. The adapter sends plain queries only; anything still
  redirected is reported, not worked around.
- TheCable Fact Check answers every public route (REST API, RSS feed, search) with a Cloudflare
  challenge (HTTP 403). It is skipped. Blocks are not worked around (AGENTS.md rule 11).
"""
from __future__ import annotations

import html as htmllib
import re
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlencode, urljoin, urlsplit

from bs4 import BeautifulSoup, Tag

from ..wording import strip_verdict
from .http import Disallowed, FetchError, PoliteClient

DEFAULT_TERMS = (
    "election", "INEC", "EC8A", "polling unit", "Osun", "Ekiti", "Anambra", "Edo", "Ondo",
    "governorship", "vote buying", "BVAS", "IReV",
)

# Model card C3: keep only articles whose URL or title contains an election word.
_ELECTION_RE = re.compile(
    r"\belect(?:ion|ions|oral)\b|\binec\b|\bec8a\b|\bpolling units?\b|\bgovernorship\b|\bvote buying\b"
    r"|\bbvas\b|\birev\b|\bballots?\b|\bcollation\b|\bosun\b|\bekiti\b|\banambra\b|\bedo\b|\bondo\b"
)

STATES = (
    "abia", "adamawa", "akwa ibom", "anambra", "bauchi", "bayelsa", "benue", "borno", "cross river",
    "delta", "ebonyi", "edo", "ekiti", "enugu", "gombe", "imo", "jigawa", "kaduna", "kano", "katsina",
    "kebbi", "kogi", "kwara", "lagos", "nasarawa", "niger", "ogun", "ondo", "osun", "oyo", "plateau",
    "rivers", "sokoto", "taraba", "yobe", "zamfara", "fct",
)

MIN_SIDE = 200
DESCRIPTION_MAX = 199

# Containers that hold the article body on a full page. A REST API body has no container.
BODY_SELECTORS = (".entry-content", ".td-post-content", ".post-content", ".single-post-content",
                  ".article-content", "article .content", "article", "main")
# Blocks inside the body that are not the article: sharing, related posts, ads, author boxes.
_JUNK_TOKEN = re.compile(
    r"^(?:share[\w-]*|sharing[\w-]*|sharedaddy|social[\w-]*|jp-relatedposts|related[\w-]*|yarpp[\w-]*"
    r"|crp_related[\w-]*|ad|ads|adsbygoogle|advert[\w-]*|ad-[\w-]+|[\w-]+-ad|[\w-]+-ads|td-a-rec[\w-]*"
    r"|sponsor[\w-]*|promo[\w-]*|newsletter[\w-]*|author[\w-]*|avatar[\w-]*|byline|comments?"
    r"|widget[\w-]*|sidebar[\w-]*|subscribe[\w-]*)$"
)
# Image hints (URL, class, id, alt) that mark site furniture rather than evidence.
_JUNK_IMG = re.compile(r"logo|\bicons?\b|avatar|gravatar|emoji|\bshare\b|share-?(?:button|icon)|\bsocial\b"
                       r"|sprite|spinner|placeholder|\bpixel\b|advert|banner-ad|\bbadge\b|\bbutton\b", re.I)
_IMG_EXT = re.compile(r"\.(?:jpe?g|png|webp)(?:$|\?)", re.I)


@dataclass
class ArticleRef:
    outlet: str
    url: str
    slug: str
    title: str
    published: str          # YYYY-MM-DD
    html: str | None = None  # article body, when the listing already provides it
    featured_url: str | None = None  # the post's featured image, when the listing names it
    featured_id: int = 0             # WordPress media id, to look the URL up when the listing doesn't


@dataclass
class ArticleMeta:
    source_url: str
    outlet: str
    published: str
    title: str
    description: str
    election: str


# ---------- text helpers ----------
def clean_text(s: str) -> str:
    s = BeautifulSoup(htmllib.unescape(s or ""), "html.parser").get_text(" ")
    return re.sub(r"\s+", " ", s).strip()


def _norm(s: str) -> str:
    return re.sub(r"[\W_]+", " ", (s or "").lower())


def is_election(url: str, title: str) -> bool:
    return bool(_ELECTION_RE.search(_norm(urlsplit(url).path) + " " + _norm(title)))


def guess_election(url: str, title: str, published: str) -> str:
    """e.g. 'osun-2026'. Uses a state named in the title or URL and a year named there, else the
    publication year. Empty when no state (or 'presidential') is named."""
    text = " " + _norm(urlsplit(url).path) + " " + _norm(title) + " "
    years = re.findall(r"\b(20[12]\d)\b", text)
    year = years[0] if years else published[:4]
    for st in STATES:
        if f" {st} " in text:
            return f"{st.replace(' ', '-')}-{year}" if year else ""
    if " presidential " in text:
        return f"presidential-{year}" if year else ""
    return ""


def describe(title: str, body: BeautifulSoup | None) -> str:
    """The claim or headline, under 200 characters. Prefers an explicit 'Claim:' line in the body.
    Outlet labels such as 'FACT CHECK:', 'False!' or '... is misleading' are removed (rule 1)."""
    text = ""
    if body is not None:
        for el in body.find_all(["p", "li", "h2", "h3", "strong"]):
            t = clean_text(el.get_text(" "))
            m = re.match(r"^claim\s*[:\-\u2013]\s*(.+)", t, re.I)
            if m:
                text = m.group(1)
                break
    if not text:
        text = title
    text = strip_verdict(text)
    if len(text) > DESCRIPTION_MAX:
        text = text[:DESCRIPTION_MAX - 1].rsplit(" ", 1)[0] + "…"
    return text


# ---------- body images ----------
def _is_junk_block(el: Tag) -> bool:
    if el.name in ("aside", "nav", "footer", "header", "form", "script", "style", "noscript", "iframe"):
        return True
    tokens = [*el.get("class", []), *(el.get("id") or "").split()]
    return any(_JUNK_TOKEN.match(t.lower()) for t in tokens)


def _size_hint(img: Tag) -> tuple[int, int] | None:
    orig = img.get("data-orig-size")
    if orig and re.fullmatch(r"\d+,\d+", orig):
        w, h = orig.split(",")
        return int(w), int(h)
    w, h = img.get("width"), img.get("height")
    if w and h and str(w).isdigit() and str(h).isdigit():
        return int(w), int(h)
    return None


def _best_src(img: Tag) -> str | None:
    for attr in ("data-orig-file", "data-large-file", "data-src", "data-lazy-src", "src"):
        v = img.get(attr)
        if v and not v.startswith("data:"):
            return v
    srcset = img.get("srcset") or img.get("data-srcset")
    if srcset:
        best = max((p.strip().split() for p in srcset.split(",") if p.strip()),
                   key=lambda p: int(p[1][:-1]) if len(p) > 1 and p[1][:-1].isdigit() else 0)
        return best[0]
    return None


def usable_image_url(url: str, *hints: str) -> bool:
    """A JPEG/PNG/WebP URL that does not look like site furniture (logo, icon, share button, ad)."""
    return bool(url) and not _JUNK_IMG.search(" ".join([url, *hints])) \
        and bool(_IMG_EXT.search(urlsplit(url).path + "?"))


def featured_from_post(post: dict) -> str | None:
    """Featured image URL from a REST post object: Jetpack's field, else Yoast's og:image (only when the
    post has a featured image, so a site-wide default share image is not taken)."""
    if post.get("jetpack_featured_media_url"):
        return post["jetpack_featured_media_url"]
    if post.get("featured_media"):
        og = (post.get("yoast_head_json") or {}).get("og_image") or []
        if og and og[0].get("url"):
            return og[0]["url"]
    return None


def find_body(soup: BeautifulSoup) -> Tag:
    for sel in BODY_SELECTORS:
        el = soup.select_one(sel)
        if el is not None:
            return el
    return soup.body or soup


def body_images(body: Tag, base_url: str) -> list[str]:
    """Image URLs from the article body, without site furniture or images under 200 px (when the
    markup states the size). Sizes are checked again after download."""
    for el in list(body.find_all(True)):
        if not el.decomposed and _is_junk_block(el):
            el.decompose()
    urls: list[str] = []
    for img in body.find_all("img"):
        src = _best_src(img)
        if not src:
            continue
        url = urljoin(base_url, htmllib.unescape(src))
        if not usable_image_url(url, *img.get("class", []), img.get("id") or "", img.get("alt") or ""):
            continue
        size = _size_hint(img)
        if size and min(size) < MIN_SIDE:
            continue
        if url not in urls:
            urls.append(url)
    return urls


# ---------- adapters ----------
class Source:
    name: str
    label: str
    skip_reason: str | None = None

    def find_articles(self, terms, since: date, limit: int, with_content: bool = True,
                      until: date | None = None) -> list[ArticleRef]:
        raise NotImplementedError

    def extract(self, article_html: str, ref: ArticleRef | None = None) -> tuple[ArticleMeta, list[str]]:
        raise NotImplementedError


class WordPressSource(Source):
    """Any outlet with the public WordPress REST API."""

    def __init__(self, client: PoliteClient | None, name: str, label: str, base: str,
                 categories: tuple[int, ...] = (), categories_exclude: tuple[int, ...] = (),
                 plain_query: bool = False):
        self.client, self.name, self.label, self.base = client, name, label, base.rstrip("/")
        self.categories, self.categories_exclude = categories, categories_exclude
        self.plain_query = plain_query  # only search/after/per_page/page/categories; full post objects

    def _query(self, term: str, since: date, page: int, with_content: bool, until: date | None = None) -> str:
        fields = "id,date,link,slug,title,featured_media,jetpack_featured_media_url" + (
            ",content" if with_content else "")
        q = {"search": term, "after": f"{since.isoformat()}T00:00:00", "per_page": 100, "page": page}
        if until:
            q["before"] = f"{until.isoformat()}T23:59:59"
        if not self.plain_query:
            q.update({"orderby": "date", "order": "desc", "_fields": fields})
        if self.categories:
            q["categories"] = ",".join(map(str, self.categories))
        if self.categories_exclude:
            q["categories_exclude"] = ",".join(map(str, self.categories_exclude))
        return f"{self.base}/wp-json/wp/v2/posts?{urlencode(q)}"

    def find_articles(self, terms, since: date, limit: int, with_content: bool = True,
                      until: date | None = None) -> list[ArticleRef]:
        assert self.client is not None
        found: dict[str, ArticleRef] = {}
        for term in terms:
            page, pages = 1, 1
            while page <= pages and len(found) < limit:
                posts, resp = self.client.get_json(self._query(term, since, page, with_content, until))
                pages = int(resp.headers.get("x-wp-totalpages", "1") or 1)
                for p in posts:
                    url, title = p.get("link", ""), clean_text(p.get("title", {}).get("rendered", ""))
                    if url in found or not is_election(url, title):
                        continue
                    found[url] = ArticleRef(
                        outlet=self.name, url=url, slug=p.get("slug") or _slug_from(url), title=title,
                        published=(p.get("date") or "")[:10],
                        html=(p.get("content") or {}).get("rendered") if with_content else None,
                        featured_url=featured_from_post(p), featured_id=int(p.get("featured_media") or 0),
                    )
                    if len(found) >= limit:
                        break
                page += 1
            if len(found) >= limit:
                break
        return list(found.values())

    def resolve_featured(self, ref: ArticleRef) -> None:
        """Look up the featured image URL by media id when the listing did not include it (RoundCheck).
        One small request per article; skipped quietly if it fails."""
        if ref.featured_url or not ref.featured_id or self.client is None:
            return
        q = "" if self.plain_query else "?_fields=source_url"
        try:
            media, _ = self.client.get_json(f"{self.base}/wp-json/wp/v2/media/{ref.featured_id}{q}")
        except (FetchError, Disallowed):
            return
        if isinstance(media, dict) and media.get("source_url"):
            ref.featured_url = media["source_url"]

    def extract(self, article_html: str, ref: ArticleRef | None = None) -> tuple[ArticleMeta, list[str]]:
        soup = BeautifulSoup(article_html, "html.parser")
        if ref is None:
            ref = _ref_from_page(soup, self.name)
        body = find_body(soup)
        description = describe(ref.title, body)
        images = body_images(body, ref.url or self.base)
        # Featured image first (AGENTS.md rule 11 allows article-body and featured images).
        if ref.featured_url and usable_image_url(ref.featured_url) and ref.featured_url not in images:
            images.insert(0, ref.featured_url)
        meta = ArticleMeta(source_url=ref.url, outlet=self.label, published=ref.published,
                           title=strip_verdict(ref.title), description=description,
                           election=guess_election(ref.url, ref.title, ref.published))
        return meta, images


class SkippedSource(Source):
    def __init__(self, name: str, label: str, reason: str):
        self.name, self.label, self.skip_reason = name, label, reason

    def find_articles(self, terms, since, limit, with_content=True, until=None):
        return []

    def extract(self, article_html, ref=None):
        raise RuntimeError(f"{self.name} is skipped: {self.skip_reason}")


def _slug_from(url: str) -> str:
    parts = [p for p in urlsplit(url).path.split("/") if p]
    return parts[-1] if parts else "article"


def _ref_from_page(soup: BeautifulSoup, outlet: str) -> ArticleRef:
    """Metadata from a full article page (Open Graph tags), for adapters without a REST listing."""
    def meta(prop):
        el = soup.find("meta", attrs={"property": prop}) or soup.find("meta", attrs={"name": prop})
        return (el.get("content") or "").strip() if el else ""
    canonical = soup.find("link", rel="canonical")
    url = meta("og:url") or (canonical.get("href") if canonical else "")
    title = clean_text(meta("og:title") or (soup.title.string if soup.title else ""))
    return ArticleRef(outlet=outlet, url=url, slug=_slug_from(url), title=title,
                      published=meta("article:published_time")[:10])


# Dubawa covers several West African countries; these categories are not Nigeria. IDs checked 2026-11-27.
DUBAWA_NON_NIGERIA = (4519, 4269, 4270, 1960, 4482, 4044, 1268, 2815)
DUBAWA_FACT_CHECK = 1571

THECABLE_SKIP = ("every public route (REST API, RSS feed, site search) returns a Cloudflare challenge "
                 "(HTTP 403) to automated clients; not worked around (AGENTS.md rule 11). Checked 2026-11-27.")


def make_sources(client: PoliteClient | None) -> dict[str, Source]:
    return {
        "dubawa": WordPressSource(client, "dubawa", "Dubawa", "https://dubawa.org",
                                  categories=(DUBAWA_FACT_CHECK,), categories_exclude=DUBAWA_NON_NIGERIA),
        "cdd": WordPressSource(client, "cdd", "CDD Fact Check", "https://cddfactcheck.org"),
        "icir": WordPressSource(client, "icir", "FactCheckHub (ICIR)", "https://factcheckhub.com",
                                plain_query=True),
        "thecable": SkippedSource("thecable", "TheCable Fact Check", THECABLE_SKIP),
        "roundcheck": WordPressSource(client, "roundcheck", "RoundCheck", "https://roundcheck.com.ng"),
    }
