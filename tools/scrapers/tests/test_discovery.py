"""Platform detection, agency probe and portal discovery on synthetic pages (no network)."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import httpx

from casvitta_crawl.agency_sites.detect import (
    fingerprint,
    has_listing_json_ld,
    platform_from,
    registrable,
)
from casvitta_crawl.agency_sites.probe import probe_sites
from casvitta_crawl.frontier import read_frontier
from casvitta_crawl.manifest import RunWriter
from casvitta_crawl.politeness import HostRules, PoliteClient
from casvitta_crawl.portals import enabled, price_band, run_discovery

BUILDER_PAGE = """<html><head>
<script src="https://cdn.sitebuilder-exemplo.com.br/js/app.js"></script>
<link rel="stylesheet" href="https://static.sitebuilder-exemplo.com.br/css/site.css">
<script src="https://www.googletagmanager.com/gtag/js?id=X"></script>
<script src="/js/local.js"></script>
<script type="application/ld+json">{"@context":"https://schema.org","@graph":[
  {"@type":"RealEstateAgent","name":"Imobiliária Fictícia"},
  {"@type":"Offer","itemOffered":{"@type":"Apartment"}}]}</script>
</head><body><img src="https://img.sitebuilder-exemplo.com.br/a.jpg"></body></html>"""

WORDPRESS_PAGE = '<html><head><meta name="generator" content="WordPress 6.4.2"></head></html>'


def test_registrable_domains() -> None:
    assert registrable("cdn.exemplo.com.br") == "exemplo.com.br"
    assert registrable("static.exemplo.com") == "exemplo.com"


def test_the_platform_is_the_builder_cdn_not_analytics_or_the_site_itself() -> None:
    signals = fingerprint(BUILDER_PAGE, "https://imobficticia.com.br/")
    assert signals["asset_hosts"] == {"sitebuilder-exemplo.com.br": 3}
    assert platform_from(signals) == "sitebuilder-exemplo.com.br"
    assert signals["json_ld_types"] == ["Apartment", "Offer", "RealEstateAgent"]
    assert has_listing_json_ld(signals) is True


def test_a_generator_tag_names_the_platform() -> None:
    signals = fingerprint(WORDPRESS_PAGE, "https://outra.com.br/")
    assert platform_from(signals) == "wordpress"
    assert has_listing_json_ld(signals) is False


def site_handler(request: httpx.Request) -> httpx.Response:
    host = request.url.host
    if host == "fora.example":
        raise httpx.ConnectError("no route", request=request)
    if request.url.path == "/robots.txt":
        if host == "fechado.example":
            return httpx.Response(200, text="User-agent: *\nDisallow: /\n")
        return httpx.Response(
            200, text=f"User-agent: *\nAllow: /\nSitemap: https://{host}/sitemap.xml\n"
        )
    if host == "bloqueia.example":
        return httpx.Response(403, html="<p>Access denied</p>")
    return httpx.Response(200, html=BUILDER_PAGE)


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds


async def test_probe_records_each_site_and_goes_on_after_a_block(tmp_path: Path) -> None:
    clock = Clock()
    rows = [
        {"domain": d, "prospect_id": f"p{i}"}
        for i, d in enumerate(
            ["bom.example", "fechado.example", "bloqueia.example", "fora.example"]
        )
    ]
    writer = RunWriter(tmp_path, source="agency_site_probe", kind="discovery", operator="t")
    async with PoliteClient(
        transport=httpx.MockTransport(site_handler), clock=clock, sleep=clock.sleep
    ) as client:
        stats = await probe_sites(rows, client, writer)
    writer.finish()
    records = [
        json.loads(line) for line in (writer.folder / "records-0001.jsonl").read_text().splitlines()
    ]
    by_domain = {r["domain"]: r for r in records}
    assert stats.statuses == {"ok": 1, "robots_disallowed": 1, "blocked": 1, "unreachable": 1}
    good = by_domain["bom.example"]
    assert good["platform"] == "sitebuilder-exemplo.com.br"
    assert good["sitemap_urls"] == ["https://bom.example/sitemap.xml"]
    assert good["has_json_ld"] is True
    assert "html" not in json.dumps(good).lower()  # signals only, never the page text
    assert by_domain["bloqueia.example"]["blocked_reason"] == "blocked"


class FakePortal:
    """A portal shaped like the real ones, for the runner (real parsers need fixture HTML)."""

    name = "ficticio"
    host = "portal.example"
    rules = HostRules(min_interval_seconds=2.0, respect_robots=False)

    def search_urls(self, target: Mapping[str, Any]) -> list[str]:
        return [f"https://portal.example/venda/{target['street_slug']}?pagina=1"]

    def parse(self, html: str, url: str) -> list[dict[str, Any]]:
        page = int(url.rsplit("=", 1)[1])
        return [
            {
                "portal_listing_id": f"L{page}",
                "transaction": "sale",
                "street_raw": "R. Domingos de Morais",
                "neighborhood_raw": "Vila Mariana",
                "price_band": price_band(690_000, "sale"),
                "agency_name": "Imobiliária Fictícia",
                "agency_creci": "J-00000",
                "agency_profile_url": "https://portal.example/imobiliaria/1",
                "description": "never leaves the crawler",
                "broker_phone": "11999999999",
            },
            {"portal_listing_id": "L1", "transaction": "sale"},  # repeated across pages
        ]

    def next_page(self, html: str, url: str) -> str | None:
        page = int(url.rsplit("=", 1)[1])
        return url.rsplit("=", 1)[0] + f"={page + 1}"


async def test_discovery_keeps_only_the_allowed_fields(tmp_path: Path) -> None:
    clock = Clock()
    writer = RunWriter(tmp_path, source="portal_ficticio", kind="discovery", operator="t")
    targets = [{"street_id": "s1", "street_slug": "rua-domingos-de-morais"}]
    handler = httpx.MockTransport(lambda r: httpx.Response(200, html="<p>ok</p>"))
    async with PoliteClient(
        transport=handler,
        clock=clock,
        sleep=clock.sleep,
        rules={"portal.example": FakePortal.rules},
    ) as client:
        stats = await run_discovery(FakePortal(), targets, client, writer, max_pages_per_search=3)
    writer.finish()
    lines = (writer.folder / "records-0001.jsonl").read_text().splitlines()
    records = [json.loads(line) for line in lines]
    assert stats.pages == 3 and stats.observations == 3  # L1, L2, L3 once each
    assert [r["portal_listing_id"] for r in records] == ["L1", "L2", "L3"]
    assert "description" not in records[0] and "broker_phone" not in records[0]
    assert records[0]["price_band"] == "500-750k"
    assert records[0]["target_street_id"] == "s1"
    assert client.pages_total == 3  # portals: no robots.txt request (owner's decision)


def test_kill_switch_and_bands() -> None:
    assert enabled("zap", {}) is True
    assert enabled("zap", {"SCRAPER_PORTAL_ZAP_ENABLED": "false"}) is False
    assert price_band(250_000, "sale") == "<300k"
    assert price_band(2_500_000, "sale") == ">2M"
    assert price_band(4_000, "rent") == "3,5-5k/mes"
    assert price_band(None, "sale") is None


def test_frontier_files_are_read_with_a_limit(tmp_path: Path) -> None:
    path = tmp_path / "portals.jsonl"
    path.write_text('{"street_id": "a"}\n\n{"street_id": "b"}\n{"street_id": "c"}\n')
    assert [r["street_id"] for r in read_frontier(path, limit=2)] == ["a", "b"]
