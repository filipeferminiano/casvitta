"""Real adapter: httpx, robots.txt, one request per host per second, small HTML pages only."""

from __future__ import annotations

import asyncio
import time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from app.integrations.web_pages.port import WebPage

USER_AGENT = "CasvittaBot/1.0 (+https://casvitta.com.br/robo)"
MAX_BYTES = 1_000_000
TIMEOUT = 10.0
HOST_INTERVAL = 1.0  # seconds between requests to the same host


class _Text(HTMLParser):
    _SKIP = frozenset({"script", "style", "noscript", "svg"})

    def __init__(self, base: str) -> None:
        super().__init__()
        self.base = base
        self.parts: list[str] = []
        self.links: list[str] = []
        self._skipping = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._SKIP:
            self._skipping += 1
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(urljoin(self.base, href))

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP and self._skipping:
            self._skipping -= 1

    def handle_data(self, data: str) -> None:
        if not self._skipping and data.strip():
            self.parts.append(data.strip())


class HttpWebPages:
    calls_internet = True

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client or httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
            timeout=TIMEOUT,
            follow_redirects=True,
        )
        self._robots: dict[str, RobotFileParser | None] = {}
        self._last: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def _wait(self, host: str) -> None:
        wait = self._last.get(host, 0.0) + HOST_INTERVAL - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        self._last[host] = time.monotonic()

    async def _allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            rules = RobotFileParser()
            parser: RobotFileParser | None = rules
            try:
                await self._wait(parts.netloc)
                response = await self._client.get(f"{origin}/robots.txt")
                if response.status_code in {401, 403}:
                    parser = None  # the site refuses robots altogether
                elif response.status_code >= 400:
                    rules.parse([])  # no robots.txt: allowed
                else:
                    rules.parse(response.text.splitlines())
            except httpx.HTTPError:
                parser = None
            self._robots[origin] = parser
        robots = self._robots[origin]
        return robots is not None and robots.can_fetch(USER_AGENT, url)

    async def fetch(self, url: str) -> WebPage | None:
        host = urlsplit(url).netloc
        lock = self._locks.setdefault(host, asyncio.Lock())
        async with lock:
            if not await self._allowed(url):
                return None
            await self._wait(host)
            try:
                async with self._client.stream("GET", url) as response:
                    kind = response.headers.get("content-type", "")
                    if response.status_code != 200 or "html" not in kind:
                        return None
                    body = b""
                    async for chunk in response.aiter_bytes():
                        body += chunk
                        if len(body) > MAX_BYTES:
                            return None
                    final = str(response.url)
                    encoding = response.encoding or "utf-8"
            except httpx.HTTPError:
                return None
        parser = _Text(final)
        try:
            parser.feed(body.decode(encoding, errors="replace"))
        except AssertionError:  # malformed markup
            return None
        same_site = urlsplit(final).netloc.removeprefix("www.")
        links = [
            link
            for link in dict.fromkeys(parser.links)
            if urlsplit(link).netloc.removeprefix("www.") == same_site
        ]
        return WebPage(final, " ".join(parser.parts), links)

    async def aclose(self) -> None:
        await self._client.aclose()
