"""BO6 moderation checks (pure functions) and the queue rule: exceptions and reports only."""

from __future__ import annotations

import uuid

from app.core.settings import Settings
from app.domains.backoffice.moderation import (
    ListingForReview,
    NoListingsYet,
    check_creci,
    check_duplicate,
    check_photo_text,
    check_price,
    needs_person,
    queue,
    run_checks,
)

SETTINGS = Settings()


def listing(**overrides: object) -> ListingForReview:
    fields: dict[str, object] = {
        "listing_id": uuid.uuid4(),
        "title": "Apto · Rua Joaquim Távora",
        "broker_name": "Bianca Lopes",
        "broker_creci_verified": True,
        "transaction": "sale",
        "price_cents": 69_000_000,
        "comparable_prices_cents": [70_000_000, 71_200_000, 69_500_000, 72_000_000, 70_800_000],
        "photo_text_ratios": [0.0, 0.02],
    }
    fields.update(overrides)
    return ListingForReview(**fields)  # type: ignore[arg-type]


def test_clean_listing_publishes_directly() -> None:
    item = listing()
    checks = run_checks(item, SETTINGS)
    assert [c.outcome for c in checks] == ["ok"] * 4
    assert "authorization" not in {c.key for c in checks}  # no owner authorization check
    assert not needs_person(checks, item)


def test_creci_must_be_verified() -> None:
    assert check_creci(listing(broker_creci_verified=False)).outcome == "fail"


def test_price_far_from_the_median_goes_to_a_person() -> None:
    # The mockup case: 27 % below the median of the comparables.
    comps = [71_200_000] * 14
    cheap = check_price(listing(price_cents=52_000_000, comparable_prices_cents=comps), SETTINGS)
    assert cheap.outcome == "review" and cheap.detail["pct"] == -27
    assert cheap.detail["count"] == 14 and cheap.detail["median_cents"] == 71_200_000
    near = check_price(listing(price_cents=60_000_000, comparable_prices_cents=comps), SETTINGS)
    assert near.outcome == "ok"  # -16 %, inside the 25 % band


def test_price_is_not_judged_with_few_comparables() -> None:
    result = check_price(
        listing(price_cents=10_000_000, comparable_prices_cents=[70_000_000] * 4), SETTINGS
    )
    assert result.outcome == "ok" and result.detail == {"count": 4, "few": 1}


def test_text_on_photos_and_duplicates_go_to_a_person() -> None:
    assert check_photo_text(listing(photo_text_ratios=[0.01, 0.4]), SETTINGS).outcome == "review"
    assert check_photo_text(listing(photo_text_ratios=[]), SETTINGS).outcome == "ok"
    assert check_duplicate(listing(duplicate_of=uuid.uuid4())).outcome == "review"


def test_a_report_always_goes_to_a_person() -> None:
    item = listing(reports=["já vendido"])
    assert needs_person(run_checks(item, SETTINGS), item)


def test_thresholds_come_from_settings() -> None:
    strict = Settings(moderation_price_deviation_pct=10)
    comps = [71_200_000] * 14
    assert (
        check_price(listing(price_cents=62_000_000, comparable_prices_cents=comps), strict).outcome
        == "review"
    )


async def test_queue_is_off_until_listings_exist() -> None:
    off = await queue(NoListingsYet(), SETTINGS)
    assert off.enabled is False and off.items == []

    class Two:
        async def listings_to_check(self) -> list[ListingForReview]:
            return [
                listing(),
                listing(price_cents=52_000_000, comparable_prices_cents=[71_200_000] * 14),
            ]

    on = await queue(Two(), Settings(backoffice_modules=["moderation"]))
    assert on.enabled is True
    assert [i.price_cents for i in on.items] == [52_000_000]  # only the exception


async def test_revenue_shows_catalog_lines_without_amounts(session) -> None:  # type: ignore[no-untyped-def]
    from app.domains.backoffice.revenue import revenue  # noqa: PLC0415

    out = await revenue(session, Settings())
    assert out.enabled is False  # billing is not wired: no numbers
    lines = {line.key: line for line in out.lines}
    assert lines["plan_essential"].price_cents == 4_900
    assert lines["plan_agency"].price_from is True  # "a partir de R$ 499"
    assert "plan_free" not in lines and "plan_corretor" not in lines  # legacy is never sold
    assert lines["addon_ai_conversations_500"].price_cents == 4_900
    assert lines["highlight_7d"].price_cents == 3_900
    assert lines["highlight_30d"].price_cents == 11_900
    assert lines["owner_30d"].price_cents == 5_900
    assert {lines[k].status for k in ("commission_rent", "commission_sale", "insurance")} == {
        "soon"
    }
    assert not any("media" in key or "ads" in key for key in lines)  # rule 14
