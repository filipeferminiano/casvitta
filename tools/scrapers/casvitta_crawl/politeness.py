"""HTTP for every crawler: identified, one request at a time per host, robots.txt, caps.

Defaults follow CLAUDE.md §8.3: 1 concurrent request per host, >= 1 s between requests (2 s for
CRECI, set per host), a daily page cap per host and in total, Retry-After honored on 429/503,
and a block or CAPTCHA page stops the run (``RunStopped``). Robots.txt is honored unless a
source opts out (portals, by the owner's decision; recorded in each portal's README).
"""

from __future__ import annotations

import asyncio
import ipaddress
import time
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

USER_AGENT = "CasvittaBot/1.0 (+https://casvitta.com.br/robo)"
ROBOTS_AGENT = "CasvittaBot"
MAX_RETRY_AFTER_SECONDS = 300.0
RETRIES_ON_THROTTLE = 2
CAPTCHA_MARKERS = (
    "g-recaptcha",
    "h-captcha",
    "hcaptcha.com",
    "cf-challenge",
    "challenge-platform",
    "captcha-delivery",
    "/captcha",
)


class RunStopped(Exception):
    """The run must end now: a block or CAPTCHA page, or the total daily budget is spent."""

    def __init__(self, reason: str, url: str) -> None:
        super().__init__(f"{reason}: {url}")
        self.reason = reason  # "captcha", "blocked", "budget"
        self.url = url


class Skipped(Exception):
    """This URL is not fetched (robots.txt, private address, host cap); the run goes on."""

    def __init__(self, reason: str, url: str) -> None:
        super().__init__(f"{reason}: {url}")
        self.reason = reason  # "robots", "private_address", "host_cap"
        self.url = url


@dataclass(frozen=True, slots=True)
class HostRules:
    min_interval_seconds: float = 1.0
    respect_robots: bool = True
    daily_cap: int | None = None  # None = the client's default


@dataclass
class _HostState:
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    last_request_at: float | None = None
    robots: RobotFileParser | None = None
    robots_loaded: bool = False


def _is_private(host: str) -> bool:
    if host in {"localhost", ""} or host.endswith((".localhost", ".local", ".internal")):
        return True
    try:
        address = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return False
    return not address.is_global


def _retry_after_seconds(value: str | None, now: datetime) -> float | None:
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(0.0, (when - now).total_seconds())


def looks_blocked(response: httpx.Response) -> str | None:
    """ "captcha" or "blocked" when the answer is a challenge page rather than content."""
    if response.headers.get("cf-mitigated") == "challenge":
        return "captcha"
    content_type = response.headers.get("content-type", "")
    if "html" in content_type:
        head = response.text[:20_000].lower()
        if any(marker in head for marker in CAPTCHA_MARKERS):
            return "captcha"
    if response.status_code in {401, 403, 451}:
        return "blocked"
    return None


class PoliteClient:
    def __init__(
        self,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        host_daily_cap: int = 300,
        total_daily_cap: int = 5_000,
        rules: dict[str, HostRules] | None = None,
        default_rules: HostRules | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        timeout_seconds: float = 20.0,
    ) -> None:
        self._client = httpx.AsyncClient(
            transport=transport,
            headers={"User-Agent": USER_AGENT, "Accept-Language": "pt-BR,pt;q=0.9"},
            follow_redirects=True,
            timeout=timeout_seconds,
        )
        self.host_daily_cap = host_daily_cap
        self.total_daily_cap = total_daily_cap
        self.rules = rules or {}
        self.default_rules = default_rules or HostRules()
        self._clock = clock
        self._sleep = sleep
        self._hosts: dict[str, _HostState] = {}
        self.pages_by_host: Counter[str] = Counter()
        self.pages_total = 0
        self.skipped_robots = 0

    async def __aenter__(self) -> PoliteClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._client.aclose()

    def _rules(self, host: str) -> HostRules:
        return self.rules.get(host, self.default_rules)

    def _state(self, host: str) -> _HostState:
        return self._hosts.setdefault(host, _HostState())

    def sitemaps(self, host: str) -> list[str]:
        """Sitemap URLs the host's robots.txt lists (after a first request to it)."""
        state = self._hosts.get(host.lower())
        if state is None or state.robots is None:
            return []
        return list(state.robots.site_maps() or [])

    async def get(self, url: str) -> httpx.Response:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        if parts.scheme not in {"http", "https"} or _is_private(host):
            raise Skipped("private_address", url)
        rules = self._rules(host)
        state = self._state(host)
        async with state.lock:
            if rules.respect_robots:
                await self._load_robots(f"{parts.scheme}://{parts.netloc}", host, state, rules)
                if state.robots is not None and not state.robots.can_fetch(ROBOTS_AGENT, url):
                    self.skipped_robots += 1
                    raise Skipped("robots", url)
            return await self._fetch(url, host, state, rules)

    async def _load_robots(
        self, origin: str, host: str, state: _HostState, rules: HostRules
    ) -> None:
        if state.robots_loaded:
            return
        state.robots_loaded = True
        robots_url = f"{origin}/robots.txt"
        response = await self._fetch(robots_url, host, state, rules, check_block=False)
        parser = RobotFileParser(robots_url)
        if response.status_code >= 500:
            parser.parse(["User-agent: *", "Disallow: /"])  # RFC 9309: unreachable = disallow
        elif response.status_code >= 400:
            parser.parse([])  # no robots.txt: everything allowed
        else:
            parser.parse(response.text.splitlines())
        state.robots = parser

    async def _wait_turn(self, state: _HostState, rules: HostRules) -> None:
        if state.last_request_at is not None:
            wait = state.last_request_at + rules.min_interval_seconds - self._clock()
            if wait > 0:
                await self._sleep(wait)

    def _count(self, url: str, host: str, rules: HostRules) -> None:
        cap = rules.daily_cap if rules.daily_cap is not None else self.host_daily_cap
        if self.pages_total >= self.total_daily_cap:
            raise RunStopped("budget", url)
        if self.pages_by_host[host] >= cap:
            raise Skipped("host_cap", url)
        self.pages_total += 1
        self.pages_by_host[host] += 1

    async def _fetch(
        self,
        url: str,
        host: str,
        state: _HostState,
        rules: HostRules,
        *,
        check_block: bool = True,
    ) -> httpx.Response:
        for attempt in range(RETRIES_ON_THROTTLE + 1):
            self._count(url, host, rules)
            await self._wait_turn(state, rules)
            try:
                response = await self._client.get(url)
            finally:
                state.last_request_at = self._clock()
            if response.status_code in {429, 503}:
                wait = _retry_after_seconds(response.headers.get("retry-after"), datetime.now(UTC))
                if attempt == RETRIES_ON_THROTTLE or (wait or 0) > MAX_RETRY_AFTER_SECONDS:
                    raise RunStopped("blocked", url)
                await self._sleep(wait if wait is not None else 30.0 * (attempt + 1))
                continue
            if check_block and (reason := looks_blocked(response)):
                raise RunStopped(reason, url)
            return response
        raise RunStopped("blocked", url)  # pragma: no cover - the loop always returns or raises
