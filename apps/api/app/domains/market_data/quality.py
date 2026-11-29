"""Page-quality score (0-100) of condominium and street pages, for sitemap prioritization.

Only pages at or above the configured threshold go in the sitemap, so crawl budget goes to the
strongest pages first. Pages below it stay live and indexable (their robots tag comes from the
privacy gates, not from this score); they are simply not submitted. The thresholds are settings
(MARKET_SITEMAP_MIN_BUILDING_SCORE, MARKET_SITEMAP_MIN_STREET_SCORE) so they can be raised.

The signals are the ones these pages actually have: there are no unit counts, photos or written
descriptions for them yet.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


def _months_between(earlier: date, later: date) -> int:
    return (later.year - earlier.year) * 12 + later.month - earlier.month


@dataclass(frozen=True, slots=True)
class BuildingSignals:
    sales: int  # cleaned sales, all history
    median_sample: int  # sales behind the medians
    last_sale_month: date | None
    window_end: date
    named: bool  # a building name from the source, the queries people type
    has_year: bool


@dataclass(frozen=True, slots=True)
class StreetSignals:
    sales_36m: int
    median_sample: int
    sales_12m: int
    buildings_with_pages: int


def building_score(s: BuildingSignals, min_price_group: int) -> int:
    """Sales volume 40, prices shown 20, a sale in the last 24 months 15, a real name 15, year 5
    (maximum 95)."""
    score = 40 * min(s.sales, 40) / 40
    if s.median_sample >= min_price_group:
        score += 20
    if s.last_sale_month and _months_between(s.last_sale_month, s.window_end) <= 24:
        score += 15
    if s.named:
        score += 15
    if s.has_year:
        score += 5
    return round(score)


def street_score(s: StreetSignals, min_price_group: int) -> int:
    """Sales in 36 months 40, prices shown 20, buildings with a page 25, a recent sale 15."""
    score = 40 * min(s.sales_36m, 60) / 60
    if s.median_sample >= min_price_group:
        score += 20
    score += 25 * min(s.buildings_with_pages, 5) / 5
    if s.sales_12m > 0:
        score += 15
    return round(score)
