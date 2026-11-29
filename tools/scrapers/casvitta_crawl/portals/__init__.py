"""Portal stock discovery (CLAUDE.md §8.2): counts and agency names only, never shown publicly.

Each portal is one module implementing ``Portal`` with its parser tested against saved fixture
HTML (tools/scrapers/tests/fixtures/portals/<name>/). A portal is registered in ``PORTALS`` only
once its parser exists. Robots.txt disallow lines are overridden for portals by the owner's
decision (recorded in each portal's module docstring); every other politeness rule applies, and
a block or CAPTCHA page stops the run. Kill switch: SCRAPER_PORTAL_<NAME>_ENABLED=false.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from casvitta_crawl.manifest import RunWriter
from casvitta_crawl.politeness import HostRules, PoliteClient, RunStopped, Skipped

# Only these fields leave the crawler for a portal listing (the API keeps nothing else).
OBSERVATION_FIELDS = (
    "portal_listing_id",
    "transaction",
    "street_raw",
    "neighborhood_raw",
    "price_band",
    "agency_name",
    "agency_creci",
    "agency_profile_url",
)


class Portal(Protocol):
    name: str  # zap, vivareal, olx, quintoandar, imovelweb
    host: str
    rules: HostRules

    def search_urls(self, target: Mapping[str, Any]) -> list[str]:
        """First search page(s) for a target street (sale and/or rent)."""
        ...

    def parse(self, html: str, url: str) -> list[dict[str, Any]]:
        """Observations on a search page, with only OBSERVATION_FIELDS."""
        ...

    def next_page(self, html: str, url: str) -> str | None: ...


PORTALS: dict[str, Portal] = {}


def enabled(name: str, env: Mapping[str, str]) -> bool:
    return env.get(f"SCRAPER_PORTAL_{name.upper()}_ENABLED", "true").lower() != "false"


SALE_BANDS = (
    (300_000, "<300k"),
    (500_000, "300-500k"),
    (750_000, "500-750k"),
    (1_000_000, "750k-1M"),
    (2_000_000, "1-2M"),
)
RENT_BANDS = ((2_000, "<2k/mes"), (3_500, "2-3,5k/mes"), (5_000, "3,5-5k/mes"), (8_000, "5-8k/mes"))


def price_band(reais: float | None, transaction: str) -> str | None:
    """A band instead of the price: discovery needs stock levels, not prices."""
    if reais is None or reais <= 0:
        return None
    bands, top = (RENT_BANDS, ">8k/mes") if transaction == "rent" else (SALE_BANDS, ">2M")
    for limit, label in bands:
        if reais < limit:
            return label
    return top


@dataclass
class DiscoveryStats:
    pages: int = 0
    observations: int = 0
    stopped_reason: str | None = None


async def run_discovery(
    portal: Portal,
    targets: Sequence[Mapping[str, Any]],
    client: PoliteClient,
    writer: RunWriter,
    *,
    max_pages_per_search: int = 3,
) -> DiscoveryStats:
    stats = DiscoveryStats()
    seen: set[str] = set()
    try:
        for target in targets:
            for url in portal.search_urls(target):
                next_url: str | None = url
                pages = 0
                while next_url and pages < max_pages_per_search:
                    try:
                        response = await client.get(next_url)
                    except Skipped:
                        break
                    pages += 1
                    stats.pages += 1
                    html = response.text
                    for item in portal.parse(html, next_url):
                        record = {k: item.get(k) for k in OBSERVATION_FIELDS}
                        key = str(record.get("portal_listing_id") or "")
                        if not key or key in seen:
                            continue
                        seen.add(key)
                        record["target_street_id"] = target.get("street_id")
                        writer.add_record(record)
                        stats.observations += 1
                    next_url = portal.next_page(html, next_url)
    except RunStopped as stop:
        stats.stopped_reason = stop.reason
    return stats
