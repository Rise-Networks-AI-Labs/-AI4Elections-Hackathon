"""A polite HTTP client for archive collection (AGENTS.md rules 5 and 11).

- One request at a time, with a random 2-3 s pause between any two requests, and never sooner than a
  host's robots.txt `Crawl-delay`.
- robots.txt is checked before every request; disallowed URLs are not fetched.
- A User-Agent that identifies a research prototype.
- Timeout 20 s; at most 2 retries with backoff.
- INEC and IReV domains are hard-blocked. The check runs on every outgoing request, redirects included.
"""
from __future__ import annotations

import random
import time
from collections.abc import Callable
from urllib import robotparser
from urllib.parse import urlsplit

import httpx

USER_AGENT = "EriResearchPrototype/0.1 (+https://github.com/Jacobi100/Eri-AI4Elections; #AI4Elections hackathon)"
TIMEOUT_S = 20.0
MAX_RETRIES = 2
BACKOFF_S = (5.0, 15.0)
PAUSE_S = (2.0, 3.0)
RETRY_STATUS = {429, 500, 502, 503, 504}

# Rule 5: never call, scrape or test INEC IReV or any INEC production system.
BLOCKED_DOMAINS = ("inec.gov.ng", "inecelectionresults.ng")


class BlockedHost(Exception):
    """The URL is on an INEC/IReV domain. It is never requested."""


class Disallowed(Exception):
    """robots.txt disallows the URL for our user agent."""


class FetchError(Exception):
    """The request failed after retries, or returned something unusable."""


def is_blocked(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower().rstrip(".")
    return any(host == d or host.endswith("." + d) for d in BLOCKED_DOMAINS)


def _guard(request: httpx.Request) -> None:
    if is_blocked(str(request.url)):
        raise BlockedHost(f"refusing to contact INEC/IReV domain: {request.url.host}")


class PoliteClient:
    def __init__(self, transport: httpx.BaseTransport | None = None,
                 sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic,
                 rng: random.Random | None = None):
        self._http = httpx.Client(
            transport=transport, timeout=TIMEOUT_S, follow_redirects=True,
            headers={"User-Agent": USER_AGENT}, event_hooks={"request": [_guard]},
        )
        self._sleep, self._clock = sleep, clock
        self._rng = rng or random.Random()
        self._last_any: float | None = None
        self._last_host: dict[str, float] = {}
        self._robots: dict[str, robotparser.RobotFileParser | None] = {}
        self.requests = 0

    def close(self) -> None:
        self._http.close()

    # ---------- robots.txt ----------
    def _robots_for(self, url: str) -> robotparser.RobotFileParser | None:
        """None means 'allow all' (robots.txt missing). Raises Disallowed if robots.txt can't be read."""
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            try:
                r = self._send(origin + "/robots.txt")
            except FetchError as e:
                # Can't tell what the site allows: be conservative and fetch nothing from it.
                raise Disallowed(f"robots.txt unreadable for {origin}: {e}") from e
            if r.status_code >= 400:
                self._robots[origin] = None
            else:
                rp = robotparser.RobotFileParser()
                rp.parse(r.text.splitlines())
                self._robots[origin] = rp
        return self._robots[origin]

    def crawl_delay(self, url: str) -> float:
        rp = self._robots.get(_origin(url))
        delay = rp.crawl_delay(USER_AGENT) if rp else None
        return float(delay or 0)

    # ---------- requests ----------
    def _wait(self, url: str) -> None:
        now = self._clock()
        wait = 0.0
        if self._last_any is not None:
            wait = self._rng.uniform(*PAUSE_S) - (now - self._last_any)
        host = _origin(url)
        if host in self._last_host:
            wait = max(wait, self.crawl_delay(url) - (now - self._last_host[host]))
        if wait > 0:
            self._sleep(wait)
        t = self._clock()
        self._last_any = t
        self._last_host[host] = t

    def _send(self, url: str) -> httpx.Response:
        if is_blocked(url):
            raise BlockedHost(f"refusing to contact INEC/IReV domain: {urlsplit(url).hostname}")
        last: Exception | None = None
        for attempt in range(MAX_RETRIES + 1):
            if attempt:
                self._sleep(BACKOFF_S[min(attempt - 1, len(BACKOFF_S) - 1)])
            self._wait(url)
            self.requests += 1
            try:
                r = self._http.get(url)
            except BlockedHost:
                raise
            except httpx.HTTPError as e:
                last = e
                continue
            if r.status_code in RETRY_STATUS:
                last = FetchError(f"HTTP {r.status_code}")
                continue
            return r
        raise FetchError(f"{url}: {last}")

    def get(self, url: str) -> httpx.Response:
        """GET a URL after the INEC block and robots.txt checks. Returns any non-retryable response."""
        if is_blocked(url):
            raise BlockedHost(f"refusing to contact INEC/IReV domain: {urlsplit(url).hostname}")
        rp = self._robots_for(url)
        if rp is not None and not rp.can_fetch(USER_AGENT, url):
            raise Disallowed(f"robots.txt disallows {url}")
        return self._send(url)

    def get_json(self, url: str):
        """GET JSON. A non-JSON answer (e.g. a redirect to the homepage or a bot challenge) is retried,
        then reported as a FetchError. Challenges are never worked around."""
        last = ""
        for attempt in range(MAX_RETRIES + 1):
            if attempt:
                self._sleep(BACKOFF_S[min(attempt - 1, len(BACKOFF_S) - 1)])
            r = self.get(url)
            ctype = r.headers.get("content-type", "")
            if r.status_code == 200 and "json" in ctype:
                return r.json(), r
            last = f"HTTP {r.status_code} {ctype.split(';')[0]}"
            if r.status_code in (401, 403, 404):
                break
        raise FetchError(f"{url}: expected JSON, got {last}")


def _origin(url: str) -> str:
    p = urlsplit(url)
    return f"{p.scheme}://{p.netloc}"
