"""PoliteClient against httpx.MockTransport: nothing here touches the network."""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from casvitta_crawl.politeness import (
    USER_AGENT,
    HostRules,
    PoliteClient,
    RunStopped,
    Skipped,
)

ROBOTS = "User-agent: *\nDisallow: /privado/\n"


class Clock:
    def __init__(self) -> None:
        self.now = 1_000.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def make(
    handler: Callable[[httpx.Request], httpx.Response], clock: Clock, **kwargs: object
) -> PoliteClient:
    return PoliteClient(
        transport=httpx.MockTransport(handler),
        clock=clock,
        sleep=clock.sleep,
        **kwargs,  # type: ignore[arg-type]
    )


def site(pages: dict[str, httpx.Response]) -> Callable[[httpx.Request], httpx.Response]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        return pages.get(request.url.path, httpx.Response(200, html="<p>ok</p>"))

    handler.seen = seen  # type: ignore[attr-defined]
    return handler


async def test_identifies_itself_and_waits_between_requests_to_a_host() -> None:
    clock = Clock()
    handler = site({})
    async with make(handler, clock) as client:
        await client.get("https://imob.example/a")
        await client.get("https://imob.example/b")
    seen = handler.seen  # type: ignore[attr-defined]
    assert [r.url.path for r in seen] == ["/robots.txt", "/a", "/b"]
    assert all(r.headers["user-agent"] == USER_AGENT for r in seen)
    assert clock.slept == [1.0, 1.0]  # robots → /a → /b, 1 s apart


async def test_slower_hosts_get_their_own_interval() -> None:
    clock = Clock()
    rules = {"creci.example": HostRules(min_interval_seconds=2.0)}
    async with make(site({}), clock, rules=rules) as client:
        await client.get("https://creci.example/consulta")
    assert clock.slept == [2.0]


async def test_robots_disallow_skips_the_url() -> None:
    async with make(site({}), Clock()) as client:
        with pytest.raises(Skipped) as exc:
            await client.get("https://imob.example/privado/1")
        assert exc.value.reason == "robots"
        assert client.skipped_robots == 1


async def test_portals_can_opt_out_of_robots() -> None:
    clock = Clock()
    handler = site({})
    rules = {"portal.example": HostRules(respect_robots=False)}
    async with make(handler, clock, rules=rules) as client:
        await client.get("https://portal.example/privado/1")
    assert [r.url.path for r in handler.seen] == ["/privado/1"]  # type: ignore[attr-defined]


async def test_unreachable_robots_means_disallow() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(503, headers={"retry-after": "1"})
        return httpx.Response(200)

    async with make(handler, Clock()) as client:
        with pytest.raises(RunStopped):
            await client.get("https://imob.example/a")


async def test_retry_after_is_honored_then_the_request_goes_through() -> None:
    clock = Clock()
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"retry-after": "7"})
        return httpx.Response(200, html="<p>ok</p>")

    async with make(handler, clock) as client:
        response = await client.get("https://imob.example/a")
    assert response.status_code == 200
    assert 7.0 in clock.slept


async def test_persistent_throttling_stops_the_run() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(503, headers={"retry-after": "5"})

    async with make(handler, Clock()) as client:
        with pytest.raises(RunStopped) as exc:
            await client.get("https://imob.example/a")
    assert exc.value.reason == "blocked"


async def test_a_retry_after_too_long_stops_the_run() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(429, headers={"retry-after": "3600"})

    async with make(handler, Clock()) as client:
        with pytest.raises(RunStopped):
            await client.get("https://imob.example/a")


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, html='<div class="g-recaptcha" data-sitekey="x"></div>'),
        httpx.Response(403, headers={"cf-mitigated": "challenge"}, html="<p>Just a moment</p>"),
    ],
)
async def test_a_captcha_page_stops_the_run(response: httpx.Response) -> None:
    async with make(site({"/a": response}), Clock()) as client:
        with pytest.raises(RunStopped) as exc:
            await client.get("https://imob.example/a")
    assert exc.value.reason == "captcha"


async def test_a_403_stops_the_run_as_blocked() -> None:
    async with make(site({"/a": httpx.Response(403, html="<p>no</p>")}), Clock()) as client:
        with pytest.raises(RunStopped) as exc:
            await client.get("https://imob.example/a")
    assert exc.value.reason == "blocked"


async def test_host_cap_skips_and_total_budget_stops() -> None:
    async with make(site({}), Clock(), host_daily_cap=2, total_daily_cap=4) as client:
        await client.get("https://a.example/1")  # robots + page = 2
        with pytest.raises(Skipped) as skipped:
            await client.get("https://a.example/2")
        assert skipped.value.reason == "host_cap"
        await client.get("https://b.example/1")  # 4 in total
        with pytest.raises(RunStopped) as stopped:
            await client.get("https://c.example/1")
    assert stopped.value.reason == "budget"


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/x",
        "http://127.0.0.1/x",
        "http://10.0.0.5/x",
        "http://[::1]/x",
        "http://intranet.local/x",
        "file:///etc/passwd",
    ],
)
async def test_private_addresses_are_never_fetched(url: str) -> None:
    async with make(site({}), Clock()) as client:
        with pytest.raises(Skipped) as exc:
            await client.get(url)
    assert exc.value.reason == "private_address"
