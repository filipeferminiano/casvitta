"""Public stays: verification, availability, search, medians, peak dates and the stay page.

Cross-tenant reads (stays belong to hosts' workspaces), like the marketplace listings. Only
published stays of verified hosts in workspaces with publishing on are ever returned (VG13: an
unverified host is never in search). Demo stays only when include_demo (dev, e2e).
"""

from __future__ import annotations

import statistics
import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.settings import Settings
from app.core.tenancy import cross_tenant
from app.domains.accounts.models import BrokerProfile, Workspace
from app.domains.prospecting.creci import display_creci
from app.domains.travel.models import (
    CheckStatus,
    Destination,
    DestinationRegion,
    Host,
    HostKind,
    PeakDate,
    RateKind,
    Stay,
    StayCalendarBlock,
    StayKind,
    StayRatePeriod,
    StayStatus,
)
from app.domains.travel.pricing import Quote, QuoteError, Rate, from_price_cents, night_price, quote
from app.domains.travel.schemas import (
    AccessOut,
    AirportOut,
    AlternativeDates,
    AvailabilityState,
    BlockedRange,
    DestinationPage,
    DestinationRef,
    EventOut,
    HostOut,
    MonthMedian,
    PeakDateOut,
    PeakDatePage,
    PeakStayItem,
    QuoteLineOut,
    QuoteOut,
    QuoteProblem,
    RatePeriodOut,
    RegionOut,
    SitemapDestination,
    SourceKind,
    StayCard,
    StayDetail,
    StayResults,
    TravelPlaceRef,
    TravelSitemap,
)

DEFAULT_GUESTS = 2
PREVIEW_SIZE = 3
NEARBY_SIZE = 3
ALTERNATIVES = 3
ALTERNATIVE_SHIFT_DAYS = 7
# A stay free for the peak window but with taken nights this close to it: "Últimas datas".
LAST_DATES_MARGIN_DAYS = 3
# "Livre a partir de 06/01": look this far after the window start.
FREE_FROM_HORIZON_DAYS = 21
CALENDAR_DAYS = 180
# Medians are rounded to R$ 10 (they are estimates, not prices).
MEDIAN_ROUND_CENTS = 1_000

SOURCE_KINDS: dict[HostKind, SourceKind] = {
    HostKind.BROKER: "verified_host",
    HostKind.INN_HOTEL: "inn_cadastur",
    HostKind.OWNER: "owner",
    HostKind.MANAGER: "manager",
}


# --- Verification -------------------------------------------------------------------------------


def host_verified(host: Host, broker: BrokerProfile | None, today: date) -> bool:
    """Whether the host's badges are earned. Pousadas and hotels need a valid, unexpired Cadastur
    and CNPJ (Lei 11.771); brokers a verified CRECI (rule 1); managers a valid CNPJ and the
    responsible person's identity; owners a checked identity and ownership."""
    valid = CheckStatus.VALID
    if host.kind == HostKind.BROKER:
        return broker is not None and broker.creci_verified_at is not None
    if host.kind == HostKind.INN_HOTEL:
        cadastur_current = host.cadastur_expires_on is None or host.cadastur_expires_on >= today
        return host.cnpj_status == valid and host.cadastur_status == valid and cadastur_current
    if host.kind == HostKind.MANAGER:
        return host.cnpj_status == valid and host.identity_status == valid
    return host.identity_status == valid and host.ownership_status == valid


# --- Loading ------------------------------------------------------------------------------------


@dataclass(slots=True)
class Loaded:
    stay: Stay
    host: Host
    broker: BrokerProfile | None
    rates: list[Rate]
    blocks: list[tuple[date, date]] = field(default_factory=list)

    @property
    def card_price(self) -> int | None:
        return from_price_cents(self.rates)


def to_rate(period: StayRatePeriod) -> Rate:
    return Rate(
        name=period.name,
        kind=period.kind,
        nightly_cents=period.nightly_cents,
        package_cents=period.package_cents,
        starts_on=period.starts_on,
        ends_on=period.ends_on,
        weekdays=tuple(period.weekdays or ()),
        min_nights=period.min_nights,
    )


async def _load(
    session: AsyncSession,
    *,
    today: date,
    now: datetime,
    include_demo: bool,
    destination_id: uuid.UUID | None = None,
    code: str | None = None,
    verified_only: bool = True,
) -> list[Loaded]:
    stmt = (
        select(Stay, Host, BrokerProfile)
        .join(Host, Host.id == Stay.host_id)
        .outerjoin(BrokerProfile, BrokerProfile.id == Host.broker_profile_id)
        .join(Workspace, Workspace.id == Stay.workspace_id)
        .where(Stay.status == StayStatus.PUBLISHED, Workspace.publishing_paused_at.is_(None))
        .options(
            selectinload(Stay.rate_periods),
            selectinload(Stay.region),
            selectinload(Stay.destination),
        )
        .order_by(Stay.code)
    )
    if destination_id is not None:
        stmt = stmt.where(Stay.destination_id == destination_id)
    if code is not None:
        stmt = stmt.where(Stay.code == code)
    if not include_demo:
        stmt = stmt.where(Stay.is_demo.is_(False))
    with cross_tenant(session):
        rows = (await session.execute(stmt)).all()
        loaded = [
            Loaded(stay, host, broker, [to_rate(p) for p in stay.rate_periods])
            for stay, host, broker in rows
            if not verified_only or host_verified(host, broker, today)
        ]
        if loaded:
            blocks = (
                await session.scalars(
                    select(StayCalendarBlock).where(
                        StayCalendarBlock.stay_id.in_([item.stay.id for item in loaded]),
                        StayCalendarBlock.ends_on > today,
                        or_(
                            StayCalendarBlock.hold_until.is_(None),
                            StayCalendarBlock.hold_until > now,
                        ),
                    )
                )
            ).all()
            by_stay: dict[uuid.UUID, list[tuple[date, date]]] = defaultdict(list)
            for block in blocks:
                by_stay[block.stay_id].append((block.starts_on, block.ends_on))
            for item in loaded:
                item.blocks = sorted(by_stay.get(item.stay.id, []))
    return loaded


async def destination_by_key(session: AsyncSession, state: str, slug: str) -> Destination | None:
    return await session.scalar(
        select(Destination)
        .where(Destination.state == state.upper(), Destination.slug == slug)
        .options(selectinload(Destination.regions), selectinload(Destination.events))
    )


# --- Availability and quotes --------------------------------------------------------------------


def is_free(blocks: Iterable[tuple[date, date]], checkin: date, checkout: date) -> bool:
    return all(not (start < checkout and end > checkin) for start, end in blocks)


def merged(blocks: Sequence[tuple[date, date]]) -> list[tuple[date, date]]:
    out: list[tuple[date, date]] = []
    for start, end in sorted(blocks):
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out


def quote_for(item: Loaded, checkin: date, checkout: date, guests: int) -> Quote | QuoteProblem:
    stay = item.stay
    result = quote(
        item.rates,
        checkin,
        checkout,
        guests=guests,
        capacity=stay.capacity,
        cleaning_cents=stay.cleaning_fee_cents,
        tourism_tax_cents=stay.tourism_tax_cents,
        deposit_cents=stay.deposit_cents,
    )
    if isinstance(result, QuoteError):
        return QuoteProblem(
            code=result.code,
            min_nights=result.min_nights,
            package=result.package,
            package_starts_on=result.package_starts_on,
            package_ends_on=result.package_ends_on,
            capacity=result.capacity,
        )
    if not is_free(item.blocks, checkin, checkout):
        return QuoteProblem(code="dates_taken")
    return result


def quote_out(result: Quote, checkin: date, checkout: date, guests: int) -> QuoteOut:
    return QuoteOut(
        checkin=checkin,
        checkout=checkout,
        nights=result.nights,
        guests=guests,
        lines=[
            QuoteLineOut(
                name=line.name,
                kind=line.kind,
                nights=line.nights,
                unit_cents=line.unit_cents,
                amount_cents=line.amount_cents,
            )
            for line in result.lines
        ],
        lodging_cents=result.lodging_cents,
        cleaning_cents=result.cleaning_cents,
        tourism_tax_cents=result.tourism_tax_cents,
        total_cents=result.total_cents,
        deposit_cents=result.deposit_cents,
    )


# --- Cards --------------------------------------------------------------------------------------


def destination_ref(destination: Destination) -> DestinationRef:
    return DestinationRef(
        state=destination.state, slug=destination.slug, name=destination.name, kind=destination.kind
    )


def host_out(host: Host, broker: BrokerProfile | None, today: date) -> HostOut:
    creci = None
    if host.kind == HostKind.BROKER and broker and broker.creci_number and broker.creci_state:
        creci = display_creci(broker.creci_state, broker.creci_number)
    return HostOut(
        display_name=host.display_name,
        kind=host.kind,
        source_kind=SOURCE_KINDS[host.kind],
        verified=host_verified(host, broker, today),
        creci=creci,
    )


def card(
    item: Loaded,
    today: date,
    *,
    quote_value: QuoteOut | None = None,
    availability: AvailabilityState | None = None,
    free_from: date | None = None,
) -> StayCard:
    stay = item.stay
    return StayCard(
        code=stay.code,
        title=stay.title,
        kind=stay.kind,
        destination=destination_ref(stay.destination),
        region=TravelPlaceRef(slug=stay.region.slug, name=stay.region.name)
        if stay.region
        else None,
        bedrooms=stay.bedrooms,
        capacity=stay.capacity,
        amenities=list(stay.amenities),
        accepts_pets=stay.max_pets > 0,
        host=host_out(item.host, item.broker, today),
        booking_mode=stay.booking_mode,
        from_nightly_cents=item.card_price,
        quote=quote_value,
        sponsored=False,  # featured packages are deferred with payments
        availability=availability,
        free_from=free_from,
        latitude=float(stay.latitude) if stay.latitude is not None else None,
        longitude=float(stay.longitude) if stay.longitude is not None else None,
        is_demo=stay.is_demo,
    )


# --- Search -------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SearchFilters:
    max_total_cents: int | None = None
    house_or_chalet: bool = False
    pets: bool = False
    amenities: frozenset[str] = frozenset()
    host_kinds: frozenset[HostKind] = frozenset()
    region: str | None = None

    def keys(self) -> list[str]:
        """Filter names for analytics (keys only, never values)."""
        names = [
            *(["max_total"] if self.max_total_cents is not None else []),
            *(["house_chalet"] if self.house_or_chalet else []),
            *(["pet"] if self.pets else []),
            *sorted(self.amenities),
            *(["host_kind"] if self.host_kinds else []),
            *(["region"] if self.region else []),
        ]
        return names

    def matches(self, item: Loaded, total_cents: int | None) -> bool:
        stay = item.stay
        if self.house_or_chalet and stay.kind not in (StayKind.HOUSE, StayKind.CHALET):
            return False
        if self.pets and stay.max_pets < 1:
            return False
        if not self.amenities.issubset(stay.amenities):
            return False
        if self.host_kinds and item.host.kind not in self.host_kinds:
            return False
        if self.region and (stay.region is None or stay.region.slug != self.region):
            return False
        return not (
            self.max_total_cents is not None
            and total_cents is not None
            and total_cents > self.max_total_cents
        )


def _ranked(
    loaded: list[Loaded],
    filters: SearchFilters,
    guests: int,
    dates: tuple[date, date] | None,
    today: date,
) -> list[StayCard]:
    """Relevance: free on the dates, then total price, then code (reviews come with payments)."""
    scored: list[tuple[int, str, StayCard]] = []
    for item in loaded:
        if item.stay.capacity < guests:
            continue
        if dates is None:
            if filters.matches(item, None):
                price = item.card_price or 0
                scored.append((price, item.stay.code, card(item, today)))
            continue
        result = quote_for(item, dates[0], dates[1], guests)
        if isinstance(result, QuoteProblem):
            continue
        if filters.matches(item, result.total_cents):
            out = quote_out(result, dates[0], dates[1], guests)
            scored.append((result.total_cents, item.stay.code, card(item, today, quote_value=out)))
    scored.sort(key=lambda entry: (entry[0], entry[1]))
    return [entry[2] for entry in scored]


async def search(
    session: AsyncSession,
    settings: Settings,
    destination: Destination,
    *,
    checkin: date | None,
    checkout: date | None,
    guests: int,
    filters: SearchFilters,
    today: date,
    now: datetime,
    include_demo: bool,
) -> StayResults:
    loaded = await _load(
        session, today=today, now=now, include_demo=include_demo, destination_id=destination.id
    )
    dates = (checkin, checkout) if checkin and checkout else None
    items = _ranked(loaded, filters, guests, dates, today)
    alternatives: list[AlternativeDates] = []
    if dates and not items:
        nights = (dates[1] - dates[0]).days
        for shift in _shifts():
            start = dates[0] + timedelta(days=shift)
            if start < today:
                continue
            window = (start, start + timedelta(days=nights))
            count = len(_ranked(loaded, filters, guests, window, today))
            if count:
                alternatives.append(
                    AlternativeDates(checkin=window[0], checkout=window[1], available_count=count)
                )
            if len(alternatives) == ALTERNATIVES:
                break
    plain = dates is None and not filters.keys() and guests == DEFAULT_GUESTS
    return StayResults(
        destination=destination_ref(destination),
        checkin=checkin if dates else None,
        checkout=checkout if dates else None,
        guests=guests,
        filters=filters.keys(),
        results_count=len(items),
        verified_count=len(items),
        items=items,
        alternatives=sorted(alternatives, key=lambda a: a.checkin),
        indexable=plain and len(loaded) >= settings.travel_index_destination_min_stays,
    )


def _shifts() -> Iterable[int]:
    for days in range(1, ALTERNATIVE_SHIFT_DAYS + 1):
        yield days
        yield -days


# --- Medians ------------------------------------------------------------------------------------


def _round_median(values: Sequence[int]) -> int:
    middle = statistics.median(values)
    return round(middle / MEDIAN_ROUND_CENTS) * MEDIAN_ROUND_CENTS


def _months_ahead(today: date) -> list[tuple[int, int]]:
    """(year, month) for the 12 months starting with the current one."""
    out = []
    year, month = today.year, today.month
    for _ in range(12):
        out.append((year, month))
        month += 1
        if month == 13:
            year, month = year + 1, 1
    return out


def _month_average(rates: Sequence[Rate], year: int, month: int) -> int | None:
    day = date(year, month, 1)
    prices = []
    while day.month == month:
        price = night_price(rates, day)
        if price is not None:
            prices.append(price)
        day += timedelta(days=1)
    return sum(prices) // len(prices) if prices else None


@dataclass(slots=True)
class _StayPrices:
    item: Loaded
    by_month: dict[int, int]  # month → average nightly cents

    @property
    def year_average(self) -> int | None:
        values = list(self.by_month.values())
        return sum(values) // len(values) if values else None


def _stay_prices(loaded: Sequence[Loaded], today: date) -> list[_StayPrices]:
    """Nightly prices for 2 guests: stays that host at least 2, from the hosts' own rates."""
    out = []
    for item in loaded:
        if item.stay.capacity < DEFAULT_GUESTS:
            continue
        by_month = {}
        for year, month in _months_ahead(today):
            average = _month_average(item.rates, year, month)
            if average is not None:
                by_month[month] = average
        out.append(_StayPrices(item, by_month))
    return out


def _median_or_none(values: Sequence[int], min_n: int) -> int | None:
    return _round_median(values) if len(values) >= min_n and values else None


# --- Pages --------------------------------------------------------------------------------------


async def destination_page(
    session: AsyncSession,
    settings: Settings,
    destination: Destination,
    *,
    today: date,
    now: datetime,
    include_demo: bool,
) -> DestinationPage:
    loaded = await _load(
        session, today=today, now=now, include_demo=include_demo, destination_id=destination.id
    )
    min_n = settings.travel_median_min_n
    prices = _stay_prices(loaded, today)
    months = [
        MonthMedian(
            month=month,
            nightly_median_cents=_median_or_none(values, min_n),
            n=len(values),
        )
        for month in range(1, 13)
        for values in [[p.by_month[month] for p in prices if month in p.by_month]]
    ]
    year_values = [v for p in prices if (v := p.year_average) is not None]
    year_median = _median_or_none(year_values, min_n)
    shown = [m for m in months if m.nightly_median_cents is not None]
    busiest = sorted(shown, key=lambda m: -(m.nightly_median_cents or 0))[:2]
    show_demo = include_demo or not destination.is_demo
    regions = []
    for region in destination.regions if show_demo else []:
        in_region = [p for p in prices if p.item.stay.region_id == region.id]
        region_values = [v for p in in_region if (v := p.year_average) is not None]
        regions.append(
            RegionOut(
                slug=region.slug,
                name=region.name,
                profile=region.profile,
                stays_count=sum(1 for item in loaded if item.stay.region_id == region.id),
                nightly_median_cents=_median_or_none(region_values, min_n),
                is_demo=region.is_demo,
            )
        )
    access = None
    if destination.access and show_demo:
        access = AccessOut(
            airports=[AirportOut(**a) for a in destination.access.get("airports", [])],
            bus=destination.access.get("bus"),
        )
    peaks = (
        await session.scalars(
            select(PeakDate).where(PeakDate.ends_on >= today).order_by(PeakDate.starts_on)
        )
    ).all()
    nearby = (
        await session.scalars(
            select(Destination)
            .where(
                Destination.macro_region == destination.macro_region,
                Destination.id != destination.id,
            )
            .order_by(Destination.position)
            .limit(NEARBY_SIZE)
        )
    ).all()
    return DestinationPage(
        destination=destination_ref(destination),
        macro_region=destination.macro_region,
        access=access,
        stays_count=len(loaded),
        nightly_median_cents=year_median,
        median_n=len(year_values),
        busiest_months=sorted(m.month for m in busiest) if year_median is not None else [],
        regions=regions,
        months=months,
        events=[
            EventOut(name=e.name, months=e.months, price_effect=e.price_effect, is_demo=e.is_demo)
            for e in (destination.events if show_demo else [])
        ],
        stays=_ranked(loaded, SearchFilters(), DEFAULT_GUESTS, None, today)[:PREVIEW_SIZE],
        peak_dates=[_peak_out(p, None) for p in peaks],
        nearby=[destination_ref(d) for d in nearby],
        median_min_n=min_n,
        indexable=len(loaded) >= settings.travel_index_destination_min_stays,
        is_demo=destination.is_demo and show_demo,
    )


def _peak_out(peak: PeakDate, free: int | None) -> PeakDateOut:
    return PeakDateOut(
        key=peak.key,
        name=peak.name,
        year=peak.year,
        starts_on=peak.starts_on,
        ends_on=peak.ends_on,
        free_stays_count=free,
    )


async def upcoming_peak(session: AsyncSession, key: str, today: date) -> PeakDate | None:
    """The next window for a key (/viajar/sp/ubatuba/reveillon is always the coming one)."""
    return await session.scalar(
        select(PeakDate)
        .where(PeakDate.key == key, PeakDate.ends_on >= today)
        .order_by(PeakDate.starts_on)
        .limit(1)
    )


def peak_state(item: Loaded, window: tuple[date, date]) -> tuple[AvailabilityState, date | None]:
    start, end = window
    if is_free(item.blocks, start, end):
        margin = timedelta(days=LAST_DATES_MARGIN_DAYS)
        crowded = not is_free(item.blocks, start - margin, start) or not is_free(
            item.blocks, end, end + margin
        )
        return ("last_dates" if crowded else "available"), None
    # "Livre a partir de dd/mm": the earliest day from which the stay is free through the end
    # of the window (or for at least one night once the window is over).
    day = start
    horizon = start + timedelta(days=FREE_FROM_HORIZON_DAYS)
    while day < horizon:
        until = max(end, day + timedelta(days=1))
        clashing = [b_end for b_start, b_end in item.blocks if b_start < until and b_end > day]
        if not clashing:
            return "free_from", day
        day = max(clashing)
    return "unavailable", None


async def peak_page(
    session: AsyncSession,
    settings: Settings,
    destination: Destination,
    peak: PeakDate,
    *,
    guests: int,
    today: date,
    now: datetime,
    include_demo: bool,
) -> PeakDatePage:
    loaded = await _load(
        session, today=today, now=now, include_demo=include_demo, destination_id=destination.id
    )
    window = (peak.starts_on, peak.ends_on)
    order = {"available": 0, "last_dates": 1, "free_from": 2}
    items: list[tuple[int, int, str, PeakStayItem]] = []
    for item in loaded:
        if item.stay.capacity < guests:
            continue
        state, free_from = peak_state(item, window)
        if state == "unavailable":
            continue
        package = next(
            (
                r
                for r in item.rates
                if r.kind == RateKind.PACKAGE and (r.starts_on, r.ends_on) == window
            ),
            None,
        )
        price = (package.package_cents if package else None) or item.card_price or 0
        items.append(
            (
                order[state],
                price,
                item.stay.code,
                PeakStayItem(
                    card=card(item, today, availability=state, free_from=free_from),
                    availability=state,
                    free_from=free_from,
                    package_cents=package.package_cents if package else None,
                    package_nights=package.package_nights if package else None,
                ),
            )
        )
    items.sort(key=lambda entry: entry[:3])
    available = sum(1 for entry in items if entry[0] < order["free_from"])
    return PeakDatePage(
        destination=destination_ref(destination),
        peak=_peak_out(peak, available),
        available_count=available,
        items=[entry[3] for entry in items],
        indexable=available >= settings.travel_index_peak_min_stays,
    )


def _hours(value: time | None) -> str | None:
    """14h, 14h30 (CLAUDE.md §2)."""
    if value is None:
        return None
    return f"{value.hour}h" if value.minute == 0 else f"{value.hour}h{value.minute:02d}"


async def stay_detail(
    session: AsyncSession,
    code: str,
    *,
    checkin: date | None,
    checkout: date | None,
    guests: int,
    today: date,
    now: datetime,
    include_demo: bool,
) -> StayDetail | None:
    """The stay page. An unverified host's stay answers too (VG13 state), with requests closed
    and noindex; it never appears in search."""
    found = await _load(
        session,
        today=today,
        now=now,
        include_demo=include_demo,
        code=code.upper(),
        verified_only=False,
    )
    if not found:
        return None
    item = found[0]
    stay = item.stay
    verified = host_verified(item.host, item.broker, today)
    quote_value: QuoteOut | None = None
    problem: QuoteProblem | None = None
    if checkin and checkout:
        result = quote_for(item, checkin, checkout, guests)
        if isinstance(result, QuoteProblem):
            problem = result
        else:
            quote_value = quote_out(result, checkin, checkout, guests)
    horizon = today + timedelta(days=CALENDAR_DAYS)
    blocked = [
        BlockedRange(starts_on=max(start, today), ends_on=min(end, horizon))
        for start, end in merged(item.blocks)
        if end > today and start < horizon
    ]
    return StayDetail(
        card=card(item, today, quote_value=quote_value),
        description=stay.description,
        bathrooms=stay.bathrooms,
        parking=stay.parking,
        beach_distance_m=stay.beach_distance_m,
        checkin_time=_hours(stay.checkin_time) or "",
        checkout_time=_hours(stay.checkout_time) or "",
        max_pets=stay.max_pets,
        parties_allowed=stay.parties_allowed,
        quiet_from=_hours(stay.quiet_from),
        quiet_to=_hours(stay.quiet_to),
        cleaning_fee_cents=stay.cleaning_fee_cents,
        deposit_cents=stay.deposit_cents,
        deposit_return_days=stay.deposit_return_days,
        tourism_tax_cents=stay.tourism_tax_cents,
        cancellation_policy=stay.cancellation_policy,
        condo_statement=stay.condo_statement,
        condo_statement_on=stay.condo_statement_on,
        rate_periods=[
            RatePeriodOut(
                name=p.name,
                kind=p.kind,
                nightly_cents=p.nightly_cents,
                package_cents=p.package_cents,
                starts_on=p.starts_on,
                ends_on=p.ends_on,
                weekdays=p.weekdays,
                min_nights=p.min_nights,
            )
            for p in sorted(stay.rate_periods, key=_period_order)
        ],
        blocked=blocked,
        quote_problem=problem,
        requests_open=verified,
        indexable=verified,
    )


_KIND_ORDER = {RateKind.BASE: 0, RateKind.WEEKDAYS: 1, RateKind.SEASON: 2, RateKind.PACKAGE: 3}


def _period_order(period: StayRatePeriod) -> tuple[int, date]:
    return (_KIND_ORDER[period.kind], period.starts_on or date.min)


async def region_by_slug(
    session: AsyncSession, destination: Destination, slug: str
) -> DestinationRegion | None:
    return next((r for r in destination.regions if r.slug == slug), None)


async def sitemap(
    session: AsyncSession,
    settings: Settings,
    *,
    today: date,
    now: datetime,
    include_demo: bool,
) -> TravelSitemap:
    loaded = await _load(session, today=today, now=now, include_demo=include_demo)
    by_destination: dict[uuid.UUID, list[Loaded]] = defaultdict(list)
    for item in loaded:
        by_destination[item.stay.destination_id].append(item)
    peaks = (
        await session.scalars(
            select(PeakDate).where(PeakDate.ends_on >= today).order_by(PeakDate.starts_on)
        )
    ).all()
    upcoming: dict[str, PeakDate] = {}
    for peak in peaks:
        upcoming.setdefault(peak.key, peak)
    destinations = []
    for items in by_destination.values():
        if len(items) < settings.travel_index_destination_min_stays:
            continue
        destination = items[0].stay.destination
        indexable_peaks = [
            key
            for key, peak in upcoming.items()
            if sum(
                1
                for item in items
                if peak_state(item, (peak.starts_on, peak.ends_on))[0]
                in ("available", "last_dates")
            )
            >= settings.travel_index_peak_min_stays
        ]
        destinations.append(
            SitemapDestination(
                state=destination.state, slug=destination.slug, peaks=indexable_peaks
            )
        )
    destinations.sort(key=lambda d: (d.state, d.slug))
    return TravelSitemap(destinations=destinations, stays=[i.stay.code for i in loaded])


async def overview(
    session: AsyncSession, *, today: date, now: datetime, include_demo: bool
) -> list[Loaded]:
    """Every searchable stay (verified hosts), for the travel home's counts."""
    return await _load(session, today=today, now=now, include_demo=include_demo)


def destination_counts(
    loaded: Sequence[Loaded], today: date, min_n: int
) -> dict[uuid.UUID, tuple[int, int | None]]:
    """Per destination: (stays, nightly median for the next 12 months or None below min_n)."""
    by_destination: dict[uuid.UUID, list[Loaded]] = defaultdict(list)
    for item in loaded:
        by_destination[item.stay.destination_id].append(item)
    out = {}
    for destination_id, items in by_destination.items():
        values = [v for p in _stay_prices(items, today) if (v := p.year_average) is not None]
        out[destination_id] = (len(items), _median_or_none(values, min_n))
    return out


def free_for_window(loaded: Sequence[Loaded], window: tuple[date, date]) -> int:
    return sum(1 for item in loaded if is_free(item.blocks, *window))
