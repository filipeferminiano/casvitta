"""Daily sync of a bank's sale list: apply the list, locate, read detail pages, value.

1. ``apply_list``: upsert by (source, external_id) and record what changed since the last list
   (listed, price_changed, modality_changed, delisted, relisted). A list whose size moves more than
   CAIXA_MAX_COUNT_CHANGE_PCT from the active count is not applied (likely a broken download).
   Rows whose free text looks like personal data are never stored.
2. ``locate_pending``: listings without a location get one (places.py).
3. ``fetch_details``: up to CAIXA_DETAIL_BUDGET detail pages; covered cities and Leilão SFI first
   (their 2nd-auction price is only there). A price or modality change asks for a fresh read.
4. ``value_pending``: the ITBI estimate, again whenever the market data window moves.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import utcnow
from app.domains.bank_listings.models import (
    BankListing,
    BankListingEvent,
    BankListingEventKind,
    BankListingStatus,
    BankListSnapshot,
    BankSource,
)
from app.domains.bank_listings.places import PlaceIndex
from app.domains.bank_listings.pricing import value_listing
from app.domains.market_data import service as market_service
from app.domains.market_data.locate import slugify
from app.domains.market_data.models import MarketCity
from app.domains.market_data.valuation import ValuationRules
from app.integrations.caixa.parse import (
    CaixaDetail,
    CaixaList,
    CaixaRow,
    SaleModality,
    looks_personal,
    parse_detail,
)
from app.integrations.caixa.port import BASE_URL, CaixaSource

E = BankListingEventKind
COMMIT_EVERY = 25


@dataclass(slots=True)
class ListReport:
    rows: int = 0
    applied: bool = False
    reason: str | None = None
    listed: int = 0
    relisted: int = 0
    price_changed: int = 0
    modality_changed: int = 0
    delisted: int = 0
    skipped_personal: int = 0
    skipped_lines: int = 0
    active_before: int = 0

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class DailyReport:
    list: ListReport = field(default_factory=ListReport)
    located: int = 0
    details: int = 0
    valued: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "list": self.list.as_dict(),
            "located": self.located,
            "details": self.details,
            "valued": self.valued,
        }


# --- 1. list -------------------------------------------------------------------------------


async def apply_list(
    session: AsyncSession,
    parsed: CaixaList,
    *,
    source: BankSource,
    day: date,
    is_demo: bool,
    last_modified: str | None,
    max_change_pct: int,
) -> ListReport:
    report = ListReport(rows=len(parsed.rows), skipped_lines=parsed.skipped_lines)
    existing = {
        listing.external_id: listing
        for listing in await session.scalars(
            select(BankListing).where(BankListing.source == source)
        )
    }
    active = [x for x in existing.values() if x.status == BankListingStatus.ACTIVE]
    report.active_before = len(active)
    if active and abs(len(parsed.rows) - len(active)) * 100 > max_change_pct * len(active):
        report.reason = "count_jump"
    elif not parsed.rows:
        report.reason = "empty_list"
    if report.reason is None:
        seen = _apply_rows(session, parsed.rows, existing, source, day, is_demo, report)
        for listing in active:
            if listing.external_id not in seen:
                listing.status = BankListingStatus.DELISTED
                listing.delisted_on = day
                _event(session, listing, E.DELISTED, day, {})
                report.delisted += 1
        report.applied = True
    session.add(
        BankListSnapshot(
            source=source,
            snapshot_on=day,
            generated_on=parsed.generated_on,
            last_modified=last_modified,
            rows=len(parsed.rows),
            applied=report.applied,
            report=report.as_dict(),
            created_at=utcnow(),
        )
    )
    await session.flush()
    return report


def _apply_rows(  # noqa: PLR0917
    session: AsyncSession,
    rows: list[CaixaRow],
    existing: dict[str, BankListing],
    source: BankSource,
    day: date,
    is_demo: bool,
    report: ListReport,
) -> set[str]:
    seen: set[str] = set()
    for row in rows:
        if looks_personal(row):
            report.skipped_personal += 1
            continue
        seen.add(row.external_id)
        listing = existing.get(row.external_id)
        if listing is None:
            listing = BankListing(
                source=source,
                external_id=row.external_id,
                status=BankListingStatus.ACTIVE,
                first_seen_on=day,
                last_seen_on=day,
                is_demo=is_demo,
                events=[],
            )
            _copy_row(listing, row)
            session.add(listing)
            existing[row.external_id] = listing
            _event(session, listing, E.LISTED, day, {"price_cents": row.price_cents})
            report.listed += 1
            continue
        if listing.status == BankListingStatus.DELISTED:
            listing.status = BankListingStatus.ACTIVE
            listing.delisted_on = None
            _event(session, listing, E.RELISTED, day, {"price_cents": row.price_cents})
            report.relisted += 1
        if listing.list_price_cents != row.price_cents:
            _event(
                session,
                listing,
                E.PRICE_CHANGED,
                day,
                {"before": listing.list_price_cents, "after": row.price_cents},
            )
            report.price_changed += 1
            listing.detail_fetched_at = None  # auction prices on the page may have moved too
        if listing.modality != row.modality:
            _event(
                session,
                listing,
                E.MODALITY_CHANGED,
                day,
                {"before": listing.modality.value, "after": row.modality.value},
            )
            report.modality_changed += 1
            listing.detail_fetched_at = None
            listing.min_price_1st_cents = listing.min_price_2nd_cents = None
            listing.events = []
            listing.edital_url = None
        if (
            listing.address_raw != row.address_raw
            or listing.neighborhood_raw != row.neighborhood_raw
        ):
            listing.match_level = None  # locate again
        _copy_row(listing, row)
        listing.last_seen_on = day
    return seen


def _copy_row(listing: BankListing, row: CaixaRow) -> None:
    listing.modality = row.modality
    listing.modality_raw = row.modality_raw
    listing.property_type = row.property_type
    listing.property_type_raw = row.property_type_raw
    listing.state = row.uf
    listing.city_name = row.city
    listing.city_slug = slugify(row.city)
    listing.neighborhood_raw = row.neighborhood_raw
    listing.address_raw = row.address_raw
    listing.street_number = row.street_number
    listing.list_price_cents = row.price_cents
    listing.appraisal_cents = row.appraisal_cents
    listing.area_total_m2 = row.area_total_m2
    listing.area_private_m2 = row.area_private_m2
    listing.area_land_m2 = row.area_land_m2
    listing.area_suspect = row.area_suspect
    listing.bedrooms = row.bedrooms
    listing.parking = row.parking
    listing.financing_accepted = row.financing_accepted
    listing.detail_url = row.detail_url
    listing.compared_price_cents = compared_price(listing)


def _event(
    session: AsyncSession,
    listing: BankListing,
    kind: BankListingEventKind,
    day: date,
    payload: dict[str, Any],
) -> None:
    session.add(BankListingEvent(listing=listing, kind=kind, occurred_on=day, payload=payload))


# --- 2. locate -----------------------------------------------------------------------------


async def locate_pending(session: AsyncSession) -> int:
    index = PlaceIndex(session)
    pending = await session.scalars(
        select(BankListing).where(
            BankListing.status == BankListingStatus.ACTIVE, BankListing.match_level.is_(None)
        )
    )
    count = 0
    for listing in pending:
        street_raw = listing.address_raw.split(",")[0].strip() or None
        city_id, place = await index.locate(
            listing.state,
            listing.city_name,
            listing.neighborhood_raw,
            street_raw,
            listing.street_number,
        )
        listing.city_id = city_id
        listing.neighborhood_id = place.neighborhood_id
        listing.street_id = place.street_id
        listing.building_id = place.building_id
        listing.match_level = place.level
        listing.estimate_window_end = None  # value again
        count += 1
    await session.flush()
    return count


# --- 3. detail pages -----------------------------------------------------------------------


async def fetch_details(session: AsyncSession, source: CaixaSource, budget: int) -> int:
    """Reads up to ``budget`` pages; commits as it goes so a block keeps what was read."""
    if budget <= 0:
        return 0
    rows = await session.scalars(
        select(BankListing)
        .where(
            BankListing.status == BankListingStatus.ACTIVE, BankListing.detail_fetched_at.is_(None)
        )
        .order_by(
            case((BankListing.city_id.is_not(None), 0), else_=1),
            case((BankListing.modality == SaleModality.AUCTION_SFI, 0), else_=1),
            BankListing.first_seen_on.desc(),
            BankListing.external_id,
        )
        .limit(budget)
    )
    count = 0
    for listing in list(rows):
        raw = await source.detail_page(listing.external_id)
        apply_detail(listing, parse_detail(raw, BASE_URL) if raw else None, utcnow())
        count += 1
        if count % COMMIT_EVERY == 0:
            await session.commit()
    await session.flush()
    return count


def apply_detail(listing: BankListing, detail: CaixaDetail | None, now: datetime) -> None:
    listing.detail_fetched_at = now
    if detail is None:  # page gone: the next list will drop the listing
        return
    if listing.modality == SaleModality.AUCTION_SFI:
        listing.min_price_1st_cents = detail.min_price_1st_cents
        listing.min_price_2nd_cents = detail.min_price_2nd_cents
    listing.events = [
        {"label": e.label, "starts_at": e.starts_at.isoformat()} for e in detail.events
    ]
    listing.edital_url = detail.edital_url
    listing.cep = detail.cep
    listing.municipal_registration = detail.municipal_registration
    listing.failed_auctions_registered = detail.failed_auctions_registered
    listing.accepts_fgts = detail.accepts_fgts if detail.payment_informed else None
    listing.cash_only = detail.cash_only if detail.payment_informed else None
    listing.condo_debt_rule = detail.condo_debt_rule
    listing.tax_debt_rule = detail.tax_debt_rule
    listing.photo_count = detail.photo_count
    listing.compared_price_cents = compared_price(listing)
    upcoming = [e.starts_at for e in detail.events if e.starts_at >= now]
    past = [e.starts_at for e in detail.events if e.starts_at < now]
    listing.next_event_at = min(upcoming) if upcoming else (max(past) if past else None)


def compared_price(listing: BankListing) -> int | None:
    """Leilão SFI's list price is the 1st-auction minimum (often the debt, above the appraisal):
    compare the 2nd-auction minimum instead, and nothing until the detail page was read."""
    if listing.modality == SaleModality.AUCTION_SFI:
        return listing.min_price_2nd_cents
    return listing.list_price_cents


# --- 4. value ------------------------------------------------------------------------------


async def value_pending(session: AsyncSession, rules: ValuationRules) -> int:
    count = 0
    for city in list(await session.scalars(select(MarketCity))):
        window_end = (await market_service.source_info(session, city)).window_end
        if window_end is None:
            continue
        pending = await session.scalars(
            select(BankListing).where(
                BankListing.status == BankListingStatus.ACTIVE,
                BankListing.city_id == city.id,
                func.coalesce(BankListing.estimate_window_end, date(1900, 1, 1)) != window_end,
            )
        )
        for listing in list(pending):
            await value_listing(session, listing, rules, window_end)
            count += 1
            if count % 200 == 0:
                await session.flush()
    await session.flush()
    return count
