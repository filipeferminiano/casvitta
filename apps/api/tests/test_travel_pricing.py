"""Stay prices (TR-B): rate resolution, packages, minimum stay and totals, in cents."""

from __future__ import annotations

from datetime import date

import pytest

from app.domains.travel.models import RateKind
from app.domains.travel.pricing import (
    Quote,
    QuoteError,
    Rate,
    from_price_cents,
    night_price,
    quote,
)

# CV-U124 on the board (TP3): Toninhas, Ubatuba.
RATES = (
    Rate("Baixa temporada", RateKind.BASE, nightly_cents=52_000, min_nights=2),
    Rate(
        "Fins de semana e feriados",
        RateKind.WEEKDAYS,
        nightly_cents=64_000,
        weekdays=(5, 6),
        min_nights=2,
    ),
    Rate(
        "Alta",
        RateKind.SEASON,
        nightly_cents=78_000,
        starts_on=date(2026, 12, 15),
        ends_on=date(2027, 3, 1),
        min_nights=4,
    ),
    Rate(
        "Réveillon",
        RateKind.PACKAGE,
        package_cents=690_000,
        starts_on=date(2026, 12, 27),
        ends_on=date(2027, 1, 2),
        min_nights=6,
    ),
)
FEES = {"cleaning_cents": 25_000, "deposit_cents": 100_000}


def _ok(result: Quote | QuoteError) -> Quote:
    assert isinstance(result, Quote), result
    return result


def test_reveillon_package_matches_the_board() -> None:
    q = _ok(quote(RATES, date(2026, 12, 27), date(2027, 1, 2), guests=6, capacity=8, **FEES))
    assert q.nights == 6
    assert [(line.name, line.kind, line.amount_cents) for line in q.lines] == [
        ("Réveillon", "package", 690_000)
    ]
    assert q.total_cents == 715_000  # R$ 6.900 + R$ 250
    assert q.deposit_cents == 100_000  # shown apart, not in the total


@pytest.mark.parametrize(
    ("checkin", "checkout", "lines", "lodging"),
    [
        # Low season weekdays: Mon–Wed nights at the base rate.
        (date(2026, 11, 2), date(2026, 11, 5), [("Baixa temporada", 3, 156_000)], 156_000),
        # Thu, Fri, Sat nights: Thursday base, Friday and Saturday weekend.
        (
            date(2026, 11, 5),
            date(2026, 11, 8),
            [("Baixa temporada", 1, 52_000), ("Fins de semana e feriados", 2, 128_000)],
            180_000,
        ),
        # High season beats the weekend price.
        (date(2027, 1, 15), date(2027, 1, 19), [("Alta", 4, 312_000)], 312_000),
        # Package plus nightly nights around it: 6 package nights + 2 high-season nights.
        (
            date(2026, 12, 25),
            date(2027, 1, 4),
            [("Alta", 2, 156_000), ("Réveillon", 6, 690_000), ("Alta", 2, 156_000)],
            None,
        ),
    ],
)
def test_nightly_resolution(
    checkin: date, checkout: date, lines: list[tuple[str, int, int]], lodging: int | None
) -> None:
    q = _ok(quote(RATES, checkin, checkout, guests=2, capacity=8))
    if lodging is None:
        # Nights before and after the package fall in one "Alta" group, listed in order.
        assert [(line.name, line.nights) for line in q.lines] == [("Alta", 4), ("Réveillon", 6)]
        assert q.lodging_cents == 4 * 78_000 + 690_000
    else:
        assert [(line.name, line.nights, line.amount_cents) for line in q.lines] == lines
        assert q.lodging_cents == lodging
    assert q.total_cents == q.lodging_cents  # no fees given


def test_packages_are_sold_whole() -> None:
    error = quote(RATES, date(2026, 12, 29), date(2027, 1, 3), guests=2, capacity=8)
    assert error == QuoteError(
        "package_partial",
        package="Réveillon",
        package_starts_on=date(2026, 12, 27),
        package_ends_on=date(2027, 1, 2),
    )


def test_minimum_stay_is_the_largest_among_periods_used() -> None:
    assert quote(RATES, date(2026, 11, 2), date(2026, 11, 3), guests=2, capacity=8) == QuoteError(
        "min_nights", min_nights=2
    )
    # Three high-season nights: the season asks for 4.
    assert quote(RATES, date(2027, 1, 15), date(2027, 1, 18), guests=2, capacity=8) == QuoteError(
        "min_nights", min_nights=4
    )


@pytest.mark.parametrize(
    ("kwargs", "total"),
    [
        ({}, 156_000),
        ({"cleaning_cents": 25_000}, 181_000),
        ({"cleaning_cents": 25_000, "tourism_tax_cents": 3_000}, 184_000),
        # A tourism tax the host did not inform stays out of the total (shown "Não informado").
        ({"cleaning_cents": 25_000, "tourism_tax_cents": None}, 181_000),
    ],
)
def test_totals_in_cents(kwargs: dict[str, int | None], total: int) -> None:
    q = _ok(quote(RATES, date(2026, 11, 2), date(2026, 11, 5), guests=2, capacity=8, **kwargs))
    assert q.total_cents == total


def test_guests_and_dates_are_checked() -> None:
    assert quote(RATES, date(2026, 11, 5), date(2026, 11, 5), guests=2, capacity=8) == QuoteError(
        "invalid_dates"
    )
    assert quote(RATES, date(2026, 11, 2), date(2026, 11, 5), guests=9, capacity=8) == QuoteError(
        "too_many_guests", capacity=8
    )
    no_base = [r for r in RATES if r.kind != RateKind.BASE]
    assert quote(no_base, date(2026, 11, 2), date(2026, 11, 5), guests=2, capacity=8) == QuoteError(
        "no_rate"
    )


def test_card_price_and_night_shares() -> None:
    assert from_price_cents(RATES) == 52_000
    assert night_price(RATES, date(2026, 12, 28)) == 115_000  # R$ 6.900 / 6
    assert night_price(RATES, date(2026, 11, 6)) == 64_000  # a Friday
    assert from_price_cents([]) is None
