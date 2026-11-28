"""Polite HTTP client for the Caixa portal: robots.txt, one request every 2 s, disk cache.

Rules (see docs/research/CAIXA_DATA_EVALUATION.md, "Guardrails"):
- every URL is checked against the cached robots.txt before it is fetched;
- at most one request every ``MIN_INTERVAL_S`` seconds, across processes (a timestamp file in
  the cache directory), never in parallel (an exclusive lock on the same file);
- every response is cached on disk by URL; a cached URL is never fetched again unless the caller
  passes a new ``cache_key`` (used for the daily list downloads, keyed by date);
- a block (403, 429, captcha / bot-manager page) raises ``Blocked``: callers stop, never retry.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import time
import urllib.parse
import urllib.robotparser
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx

BASE = "https://venda-imoveis.caixa.gov.br"
USER_AGENT = (
    "CasvittaResearchBot/0.1 (+https://casvitta.com.br; research on public Caixa sale lists; "
    "contact: dados@casvitta.com.br [placeholder])"
)
MIN_INTERVAL_S = 2.0
TIMEOUT_S = 60.0
MAX_REDIRECTS = 5
HERE = Path(__file__).resolve().parent
CACHE_DIR = HERE / "cache"
BLOCK_MARKERS = (
    "captcha",
    "radware",
    "perfdrive",
    "bot manager",
    "access denied",
    "request unsuccessful",
)


class Blocked(RuntimeError):
    """The portal refused automated access. Stop; do not work around it."""


class Disallowed(RuntimeError):
    """robots.txt disallows this URL for our user agent."""


@dataclass(frozen=True, slots=True)
class Response:
    url: str
    status: int
    headers: dict[str, str]
    body: bytes
    fetched_at: str
    from_cache: bool

    @property
    def last_modified(self) -> str | None:
        return self.headers.get("last-modified")


def _key(url: str, cache_key: str | None) -> str:
    return hashlib.sha256(f"{url}|{cache_key or ''}".encode()).hexdigest()[:32]


@contextmanager
def _turn() -> Iterator[None]:
    """Hold an exclusive lock for the whole request (no parallel requests, even across
    processes) and keep MIN_INTERVAL_S between the end of one request and the next."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    stamp = CACHE_DIR / ".last_request"
    with stamp.open("a+") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        handle.seek(0)
        text = handle.read().strip()
        delay = MIN_INTERVAL_S - (time.time() - (float(text) if text else 0.0))
        if delay > 0:
            time.sleep(delay)
        try:
            yield
        finally:
            handle.seek(0)
            handle.truncate()
            handle.write(str(time.time()))
            handle.flush()


def _looks_blocked(status: int, body: bytes, content_type: str) -> bool:
    if status in (403, 429):
        return True
    if "html" in content_type:
        head = body[:20000].decode("latin-1", errors="replace").lower()
        return any(marker in head for marker in BLOCK_MARKERS)
    return False


class PoliteClient:
    def __init__(self) -> None:
        self._http = httpx.Client(
            headers={"User-Agent": USER_AGENT, "Accept-Language": "pt-BR,pt;q=0.9"},
            timeout=TIMEOUT_S,
            follow_redirects=False,  # redirects are followed by hand, robots checked per hop
        )
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}

    def close(self) -> None:
        self._http.close()

    # -- robots (one parser per host) -------------------------------------------------------
    def robots(self, url: str) -> urllib.robotparser.RobotFileParser:
        parts = urllib.parse.urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            resp = self._fetch_one(f"{origin}/robots.txt", cache_key=None)
            for hop in range(1, MAX_REDIRECTS + 1):  # cookie check: same-URL 302s
                if resp.status not in (301, 302, 303, 307, 308):
                    break
                resp = self._fetch_one(f"{origin}/robots.txt", cache_key=f"|hop{hop}")
            parser = urllib.robotparser.RobotFileParser()
            ctype = resp.headers.get("content-type", "")
            if resp.status == 200 and "html" not in ctype:
                # Blank lines are dropped: Caixa's file has one right after "User-agent: *",
                # which Python's parser reads as the end of the group (Google's parser, and
                # the stricter reading, keep the Disallow lines in the group).
                lines = [ln for ln in resp.body.decode("latin-1").splitlines() if ln.strip()]
                parser.parse(lines)
            else:  # 4xx / no robots.txt: no restrictions (RFC 9309 §2.3.1.3)
                parser.parse([])
            self._robots[origin] = parser
        return self._robots[origin]

    def allowed(self, url: str) -> bool:
        return self.robots(url).can_fetch(USER_AGENT, url)

    # -- fetch ----------------------------------------------------------------------------
    def get(self, url: str, *, cache_key: str | None = None) -> Response:
        """GET with robots check on every hop; redirects followed by hand."""
        for hop in range(MAX_REDIRECTS + 1):
            if not self.allowed(url):
                raise Disallowed(url)
            # A hop gets its own cache entry: www.caixa.gov.br answers the first request with a
            # 302 to the same URL plus a "security=true" cookie, and the second one with content.
            hop_key = cache_key if hop == 0 else f"{cache_key or ''}|hop{hop}"
            resp = self._fetch_one(url, cache_key=hop_key)
            location = resp.headers.get("location")
            if resp.status in (301, 302, 303, 307, 308) and location:
                url = urllib.parse.urljoin(url, location)
                continue
            if _looks_blocked(resp.status, resp.body, resp.headers.get("content-type", "")):
                raise Blocked(f"{url} -> HTTP {resp.status}; see cache/{_key(url, hop_key)}.body")
            return resp
        raise RuntimeError(f"too many redirects: {url}")

    def cached(self, url: str, *, cache_key: str | None = None) -> Response | None:
        key = _key(url, cache_key)
        meta_path = CACHE_DIR / f"{key}.json"
        if not meta_path.exists():
            return None
        meta = json.loads(meta_path.read_text())
        body = (CACHE_DIR / f"{key}.body").read_bytes()
        return Response(url, meta["status"], meta["headers"], body, meta["fetched_at"], True)

    def _fetch_one(self, url: str, *, cache_key: str | None) -> Response:
        hit = self.cached(url, cache_key=cache_key)
        if hit is not None:
            return hit
        with _turn():
            resp = self._http.get(url)
        headers = {k.lower(): v for k, v in resp.headers.items()}
        out = Response(
            url=url,
            status=resp.status_code,
            headers=headers,
            body=resp.content,
            fetched_at=datetime.now(UTC).isoformat(timespec="seconds"),
            from_cache=False,
        )
        key = _key(url, cache_key)
        (CACHE_DIR / f"{key}.body").write_bytes(out.body)
        (CACHE_DIR / f"{key}.json").write_text(
            json.dumps(
                {
                    "url": url,
                    "status": out.status,
                    "headers": headers,
                    "fetched_at": out.fetched_at,
                    "cache_key": cache_key,
                },
                indent=2,
            )
        )
        return out
