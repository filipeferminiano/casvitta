"""Page-quality scores behind sitemap prioritization (SEO Task 3)."""

from datetime import date

from app.domains.market_data.quality import (
    BuildingSignals,
    StreetSignals,
    building_score,
    street_score,
)


def test_a_busy_named_building_scores_the_maximum() -> None:
    signals = BuildingSignals(
        sales=60,
        median_sample=40,
        last_sale_month=date(2026, 6, 1),
        window_end=date(2026, 8, 31),
        named=True,
        has_year=True,
    )
    assert building_score(signals, min_price_group=10) == 95  # the maximum


def test_a_quiet_unnamed_building_scores_low() -> None:
    signals = BuildingSignals(
        sales=6,
        median_sample=5,
        last_sale_month=date(2021, 1, 1),
        window_end=date(2026, 8, 31),
        named=False,
        has_year=True,
    )
    assert building_score(signals, min_price_group=10) == 11  # 6 of 40 sales + year


def test_street_score_rewards_buildings_and_recent_sales() -> None:
    weak = StreetSignals(sales_36m=6, median_sample=6, sales_12m=0, buildings_with_pages=0)
    strong = StreetSignals(sales_36m=90, median_sample=80, sales_12m=20, buildings_with_pages=8)
    assert street_score(weak, min_price_group=10) == 4
    assert street_score(strong, min_price_group=10) == 100
