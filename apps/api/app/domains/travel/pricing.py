"""Stay prices: which rate applies to each night, packages, minimum stay and the total.

Pure functions on integer cents (CLAUDE.md rule 6). Rules:

- Nights run from check-in up to the day before check-out.
- A PACKAGE (Réveillon, Carnaval) is sold whole: a stay that touches any of its nights must cover
  all of them, and pays the package price for those nights.
- Every other night takes, in order: the SEASON covering it (the one starting latest wins when
  seasons overlap), else a WEEKDAYS period for that weekday, else the BASE rate.
- The minimum stay is the largest `min_nights` among the periods the stay uses.
- Total = lodging + cleaning fee + tourism tax when the host informed one. The deposit is shown
  apart: it is returned after the stay.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

from app.domains.travel.models import RateKind


@dataclass(frozen=True, slots=True)
class Rate:
    name: str
    kind: RateKind
    nightly_cents: int | None = None
    package_cents: int | None = None
    starts_on: date | None = None
    ends_on: date | None = None  # exclusive: the check-out day of the range
    weekdays: tuple[int, ...] = ()
    min_nights: int = 1

    def covers(self, night: date) -> bool:
        if self.kind in (RateKind.SEASON, RateKind.PACKAGE):
            return (
                self.starts_on is not None
                and self.ends_on is not None
                and self.starts_on <= night < self.ends_on
            )
        if self.kind == RateKind.WEEKDAYS:
            return night.isoweekday() in self.weekdays
        return self.kind == RateKind.BASE

    @property
    def package_nights(self) -> int:
        if self.starts_on is None or self.ends_on is None:
            return 0
        return (self.ends_on - self.starts_on).days


@dataclass(frozen=True, slots=True)
class QuoteLine:
    name: str
    kind: Literal["nightly", "package"]
    nights: int
    # Price per night for nightly lines; the package price for packages.
    unit_cents: int
    amount_cents: int


@dataclass(frozen=True, slots=True)
class Quote:
    nights: int
    lines: tuple[QuoteLine, ...]
    lodging_cents: int
    cleaning_cents: int | None
    tourism_tax_cents: int | None
    total_cents: int
    deposit_cents: int | None
    min_nights: int


QuoteErrorCode = Literal[
    "invalid_dates", "too_many_guests", "no_rate", "package_partial", "min_nights"
]


@dataclass(frozen=True, slots=True)
class QuoteError:
    code: QuoteErrorCode
    # min_nights: the minimum; package_partial: the package window; too_many_guests: capacity.
    min_nights: int | None = None
    package: str | None = None
    package_starts_on: date | None = None
    package_ends_on: date | None = None
    capacity: int | None = None


@dataclass(slots=True)
class _Group:
    rate: Rate
    # The package price, or the price per night.
    unit_cents: int
    nights: list[date] = field(default_factory=list)


def nights_between(checkin: date, checkout: date) -> list[date]:
    return [checkin + timedelta(days=i) for i in range((checkout - checkin).days)]


def nightly_rate(rates: Sequence[Rate], night: date) -> Rate | None:
    """The nightly (non-package) rate for one night."""
    seasons = [r for r in rates if r.kind == RateKind.SEASON and r.covers(night)]
    if seasons:
        return max(seasons, key=lambda r: r.starts_on or date.min)
    for kind in (RateKind.WEEKDAYS, RateKind.BASE):
        for candidate in rates:
            if candidate.kind == kind and candidate.covers(night):
                return candidate
    return None


def night_price(rates: Sequence[Rate], night: date) -> int | None:
    """What one night costs: a package night is its share of the package (for medians)."""
    for rate in rates:
        if rate.kind == RateKind.PACKAGE and rate.covers(night) and rate.package_cents:
            return rate.package_cents // max(rate.package_nights, 1)
    nightly = nightly_rate(rates, night)
    return nightly.nightly_cents if nightly else None


def quote(
    rates: Sequence[Rate],
    checkin: date,
    checkout: date,
    *,
    guests: int,
    capacity: int,
    cleaning_cents: int | None = None,
    tourism_tax_cents: int | None = None,
    deposit_cents: int | None = None,
) -> Quote | QuoteError:
    if checkout <= checkin:
        return QuoteError("invalid_dates")
    if guests > capacity:
        return QuoteError("too_many_guests", capacity=capacity)
    stay_nights = nights_between(checkin, checkout)
    remaining = set(stay_nights)
    groups: list[_Group] = []

    for package in (r for r in rates if r.kind == RateKind.PACKAGE):
        touched = [n for n in stay_nights if package.covers(n)]
        if not touched:
            continue
        if len(touched) < package.package_nights or package.package_cents is None:
            return QuoteError(
                "package_partial",
                package=package.name,
                package_starts_on=package.starts_on,
                package_ends_on=package.ends_on,
            )
        groups.append(_Group(package, package.package_cents, touched))
        remaining.difference_update(touched)

    by_rate: dict[int, _Group] = {}
    for night in sorted(remaining):
        rate = nightly_rate(rates, night)
        if rate is None or rate.nightly_cents is None:
            return QuoteError("no_rate")
        group = by_rate.get(id(rate))
        if group is None:
            group = by_rate[id(rate)] = _Group(rate, rate.nightly_cents)
            groups.append(group)
        group.nights.append(night)

    minimum = max((g.rate.min_nights for g in groups), default=1)
    if len(stay_nights) < minimum:
        return QuoteError("min_nights", min_nights=minimum)

    groups.sort(key=lambda g: min(g.nights))
    lines = tuple(_line(g) for g in groups)
    lodging = sum(line.amount_cents for line in lines)
    total = lodging + (cleaning_cents or 0) + (tourism_tax_cents or 0)
    return Quote(
        nights=len(stay_nights),
        lines=lines,
        lodging_cents=lodging,
        cleaning_cents=cleaning_cents,
        tourism_tax_cents=tourism_tax_cents,
        total_cents=total,
        deposit_cents=deposit_cents,
        min_nights=minimum,
    )


def _line(group: _Group) -> QuoteLine:
    nights = len(group.nights)
    if group.rate.kind == RateKind.PACKAGE:
        return QuoteLine(group.rate.name, "package", nights, group.unit_cents, group.unit_cents)
    return QuoteLine(
        group.rate.name, "nightly", nights, group.unit_cents, group.unit_cents * nights
    )


def from_price_cents(rates: Sequence[Rate]) -> int | None:
    """The lowest nightly price ("R$ 520 / noite" on a card without dates)."""
    prices = [r.nightly_cents for r in rates if r.kind != RateKind.PACKAGE and r.nightly_cents]
    return min(prices) if prices else None
