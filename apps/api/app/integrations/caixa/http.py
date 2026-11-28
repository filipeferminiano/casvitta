"""Real adapter for Caixa's portal: robots.txt, one request at a time, a fixed pause, no retries.

Behind CAIXA_HTTP_ENABLED. ``www.caixa.gov.br`` answers a first request with a 302 to the same URL
and a ``security=true`` cookie; the cookie jar handles it as any browser would.
"""

from __future__ import annotations

import asyncio
import time
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from app.integrations.caixa.port import LIST_URL, CaixaBlocked, RawList, detail_url
from app.integrations.web_pages.http import USER_AGENT

TIMEOUT = 120.0
MAX_REDIRECTS = 5
BLOCK_MARKERS = ("captcha", "radware", "perfdrive", "bot manager", "access denied")


def parse_robots(text: str) -> RobotFileParser:
    """Blank lines are dropped: www.caixa.gov.br has one right after "User-agent: *", which
    Python's parser reads as the end of the group (Google's parser keeps the group)."""
    parser = RobotFileParser()
    parser.parse([line for line in text.splitlines() if line.strip()])
    return parser


class HttpCaixa:
    calls_internet = True
    is_demo = False

    def __init__(self, interval_seconds: float, client: httpx.AsyncClient | None = None) -> None:
        self.interval = interval_seconds
        self._client = client or httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT, "Accept-Language": "pt-BR,pt;q=0.9"},
            timeout=TIMEOUT,
            follow_redirects=False,
        )
        self._robots: dict[str, RobotFileParser] = {}
        self._lock = asyncio.Lock()
        self._last = 0.0

    async def aclose(self) -> None:
        await self._client.aclose()

    async def sale_list(self) -> RawList:
        response = await self._get(LIST_URL)
        if response.status_code != 200 or "html" in response.headers.get("content-type", ""):
            raise CaixaBlocked(f"list: HTTP {response.status_code}")
        return RawList(response.content, response.headers.get("last-modified"))

    async def detail_page(self, external_id: str) -> str | None:
        response = await self._get(detail_url(external_id))
        if response.status_code == 404:
            return None
        if response.status_code != 200:
            raise CaixaBlocked(f"detail {external_id}: HTTP {response.status_code}")
        return response.content.decode(response.encoding or "utf-8", errors="replace")

    async def _get(self, url: str) -> httpx.Response:
        for _ in range(MAX_REDIRECTS + 1):
            if not await self._allowed(url):
                raise CaixaBlocked(f"robots.txt disallows {url}")
            response = await self._request(url)
            location = response.headers.get("location")
            if response.is_redirect and location:
                url = urljoin(url, location)
                continue
            if _blocked(response):
                raise CaixaBlocked(f"{url}: HTTP {response.status_code}")
            return response
        raise CaixaBlocked(f"too many redirects: {url}")

    async def _request(self, url: str) -> httpx.Response:
        async with self._lock:  # one request at a time, a pause between them
            wait = self.interval - (time.monotonic() - self._last)
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                return await self._client.get(url)
            finally:
                self._last = time.monotonic()

    async def _allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            response = await self._request(f"{origin}/robots.txt")
            for _ in range(MAX_REDIRECTS):  # the cookie check answers robots.txt with a 302 too
                if not response.is_redirect:
                    break
                response = await self._request(f"{origin}/robots.txt")
            ok = response.status_code == 200 and "html" not in response.headers.get(
                "content-type", ""
            )
            # 4xx or no robots.txt: no restrictions (RFC 9309 §2.3.1.3).
            self._robots[origin] = parse_robots(response.text if ok else "")
        return self._robots[origin].can_fetch(USER_AGENT, url)


def _blocked(response: httpx.Response) -> bool:
    if response.status_code in (403, 429):
        return True
    if "html" in response.headers.get("content-type", ""):
        head = response.content[:20_000].decode("latin-1", errors="replace").lower()
        return any(marker in head for marker in BLOCK_MARKERS)
    return False
