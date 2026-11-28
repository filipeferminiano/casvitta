"""Reads for bank listings: the public pages (gated estimates) and the backoffice summary."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from sqlalchemy import Select, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.bank_listings.models import (
    BankListing,
    BankListingEvent,
    BankListingStatus,
    BankListSnapshot,
    BankSource,
    EstimateConfidence,
    MatchLevel,
)
from app.domains.bank_listings.pricing import valuation_area
from app.domains.bank_listings.schemas import (
    BankCity,
    BankListingCard,
    BankListingDetail,
    BankListingPage,
    BankPlaceRef,
    CountOut,
    EstimateOut,
    HistoryItem,
    JobRunOut,
    MarketSourceOut,
    NoEstimateReason,
    PriceVsEstimate,
    SaleEventOut,
    SnapshotOut,
    StaffBankListing,
    StaffBankListingPage,
    StaffBankSummary,
)
from app.domains.market_data import service as market_service
from app.domains.market_data.aggregate import area_band
from app.domains.market_data.models import MarketCity, MarketNeighborhood
from app.domains.prospecting.models import JobRun
from app.integrations.caixa.parse import BankPropertyType, SaleModality

JOB_NAME = "caixa_daily"
PUBLIC_CONFIDENCE = (EstimateConfidence.HIGH, EstimateConfidence.MEDIUM)
Sort = Literal["recent", "price", "date"]


def public_estimate(listing: BankListing) -> EstimateOut | None:
    if (
        listing.estimate_confidence not in PUBLIC_CONFIDENCE
        or listing.estimate_center_cents is None
        or listing.estimate_low_cents is None
        or listing.estimate_high_cents is None
        or listing.estimate_window_end is None
    ):
        return None
    area = valuation_area(listing)
    return EstimateOut(
        low_cents=listing.estimate_low_cents,
        center_cents=listing.estimate_center_cents,
        high_cents=listing.estimate_high_cents,
        confidence=listing.estimate_confidence,
        comparables=listing.estimate_comparables or 0,
        window_end=listing.estimate_window_end,
        area_band=area_band(area) if area is not None else None,
    )


def price_vs_estimate(price: int | None, estimate: EstimateOut | None) -> PriceVsEstimate | None:
    if price is None or estimate is None:
        return None
    if price < estimate.low_cents:
        return "below_range"
    if price > estimate.high_cents:
        return "above_range"
    return "within_range"


def no_estimate_reason(
    listing: BankListing, estimate: EstimateOut | None
) -> NoEstimateReason | None:
    """Why a listing shows no comparison (each reason has its own copy in the web)."""
    if estimate is not None:
        return "awaiting_detail" if listing.compared_price_cents is None else None
    if listing.match_level == MatchLevel.NOT_COVERED or listing.city_id is None:
        return "not_covered"
    if listing.property_type not in (BankPropertyType.APARTMENT, BankPropertyType.HOUSE):
        return "kind_not_valued"
    if valuation_area(listing) is None:
        return "no_area"
    if listing.match_level == MatchLevel.UNMATCHED:
        return "unmatched"
    return "few_sales"  # no usable group, or confidence baixa (never public)


def _next_event(listing: BankListing, now: datetime) -> SaleEventOut | None:
    events = [SaleEventOut.model_validate(e) for e in listing.events or []]
    upcoming = sorted((e for e in events if e.starts_at >= now), key=lambda e: e.starts_at)
    return upcoming[0] if upcoming else None


def _card_fields(
    listing: BankListing, hood: MarketNeighborhood | None, now: datetime
) -> dict[str, object]:
    estimate = public_estimate(listing)
    price = listing.compared_price_cents
    return {
        "source": listing.source,
        "external_id": listing.external_id,
        "status": listing.status,
        "modality": listing.modality,
        "property_type": listing.property_type,
        "state": listing.state,
        "city_name": listing.city_name,
        "city_slug": listing.city_slug,
        "neighborhood": BankPlaceRef(slug=hood.slug, name=hood.name) if hood else None,
        "neighborhood_raw": listing.neighborhood_raw,
        "address": listing.address_raw,
        "list_price_cents": listing.list_price_cents,
        "min_price_1st_cents": listing.min_price_1st_cents,
        "min_price_2nd_cents": listing.min_price_2nd_cents,
        "appraisal_cents": listing.appraisal_cents,
        "area_m2": listing.area_private_m2 or listing.area_total_m2,
        "area_land_m2": listing.area_land_m2,
        "bedrooms": listing.bedrooms,
        "parking": listing.parking,
        "financing_accepted": listing.financing_accepted,
        "next_event": _next_event(listing, now),
        "estimate": estimate if price is not None else None,
        "compared_price_cents": price,
        "price_vs_estimate": price_vs_estimate(price, estimate),
        "no_estimate_reason": no_estimate_reason(listing, estimate),
        "detail_url": listing.detail_url,
        "is_demo": listing.is_demo,
    }


def _with_hood(query: Select[BankListing]) -> Select[BankListing, MarketNeighborhood]:
    return query.add_columns(MarketNeighborhood).outerjoin(
        MarketNeighborhood, MarketNeighborhood.id == BankListing.neighborhood_id
    )


def _below_range() -> Any:
    return and_(
        BankListing.estimate_confidence.in_(PUBLIC_CONFIDENCE),
        BankListing.compared_price_cents < BankListing.estimate_low_cents,
    )


async def _market_source(session: AsyncSession, city: MarketCity | None) -> MarketSourceOut | None:
    if city is None:
        return None
    info = await market_service.source_info(session, city)
    if info.window_end is None:
        return None
    return MarketSourceOut(
        refreshed_at=info.refreshed_at, data_through=info.data_through, window_end=info.window_end
    )


async def list_cities(session: AsyncSession) -> list[BankCity]:
    rows = await session.execute(
        select(
            BankListing.state,
            BankListing.city_slug,
            func.min(BankListing.city_name),
            func.count(),
            func.bool_or(BankListing.city_id.is_not(None)),
        )
        .where(BankListing.status == BankListingStatus.ACTIVE)
        .group_by(BankListing.state, BankListing.city_slug)
        .order_by(func.count().desc())
    )
    return [
        BankCity(state=st, slug=slug, name=name, count=n, estimates_available=bool(covered))
        for st, slug, name, n, covered in rows
    ]


async def list_public(
    session: AsyncSession,
    *,
    state: str,
    city_slug: str,
    neighborhood_slug: str | None = None,
    modality: SaleModality | None = None,
    property_type: BankPropertyType | None = None,
    max_price_cents: int | None = None,
    financing: bool = False,
    fgts: bool = False,
    below_range: bool = False,
    sort: Sort = "recent",
    limit: int = 24,
    offset: int = 0,
    now: datetime,
) -> BankListingPage | None:
    """None when the neighborhood does not exist; an empty page when the city has no listings."""
    base = select(BankListing).where(
        BankListing.status == BankListingStatus.ACTIVE,
        BankListing.state == state.upper(),
        BankListing.city_slug == city_slug,
    )
    city = await session.scalar(
        select(MarketCity).where(MarketCity.slug == city_slug, MarketCity.uf == state.upper())
    )
    if neighborhood_slug:
        hood_id = (
            await session.scalar(
                select(MarketNeighborhood.id).where(
                    MarketNeighborhood.city_id == city.id,
                    MarketNeighborhood.slug == neighborhood_slug,
                )
            )
            if city
            else None
        )
        if hood_id is None:
            return None
        base = base.where(BankListing.neighborhood_id == hood_id)
    filtered = base
    if property_type:
        filtered = filtered.where(BankListing.property_type == property_type)
    if max_price_cents:
        filtered = filtered.where(BankListing.list_price_cents <= max_price_cents)
    if financing:
        filtered = filtered.where(BankListing.financing_accepted.is_(True))
    if fgts:
        filtered = filtered.where(BankListing.accepts_fgts.is_(True))
    if below_range:
        filtered = filtered.where(_below_range())
    # Chip counts ignore the modality filter itself (so every chip keeps its number).
    counts_rows = await session.execute(
        filtered.with_only_columns(BankListing.modality, func.count()).group_by(
            BankListing.modality
        )
    )
    modality_counts = sorted(
        (CountOut(key=m.value, count=n) for m, n in counts_rows), key=lambda c: -c.count
    )
    if modality:
        filtered = filtered.where(BankListing.modality == modality)
    total = await session.scalar(select(func.count()).select_from(filtered.subquery())) or 0
    orders: dict[str, tuple[Any, ...]] = {
        "recent": (BankListing.first_seen_on.desc(), BankListing.external_id),
        "price": (BankListing.list_price_cents.asc(), BankListing.external_id),
        "date": (BankListing.next_event_at.asc().nulls_last(), BankListing.external_id),
    }
    order = orders[sort]
    rows = await session.execute(_with_hood(filtered).order_by(*order).limit(limit).offset(offset))
    generated = await session.scalar(
        select(BankListSnapshot.generated_on)
        .where(BankListSnapshot.applied.is_(True))
        .order_by(BankListSnapshot.created_at.desc())
        .limit(1)
    )
    return BankListingPage(
        items=[BankListingCard.model_validate(_card_fields(x, h, now)) for x, h in rows],
        total=total,
        modality_counts=modality_counts,
        list_generated_on=generated,
        estimates_available=city is not None,
        market_source=await _market_source(session, city),
    )


async def get_public(
    session: AsyncSession, source: BankSource, external_id: str, *, now: datetime
) -> BankListingDetail | None:
    row = (
        await session.execute(
            _with_hood(select(BankListing)).where(
                BankListing.source == source, BankListing.external_id == external_id
            )
        )
    ).first()
    if row is None:
        return None
    listing, hood = row
    events = await session.scalars(
        select(BankListingEvent)
        .where(BankListingEvent.listing_id == listing.id)
        .order_by(BankListingEvent.occurred_on, BankListingEvent.kind)
    )
    history = [
        HistoryItem(
            on=e.occurred_on,
            kind=e.kind,
            before=e.payload.get("before"),
            after=e.payload.get("after", e.payload.get("price_cents")),
        )
        for e in events
    ]
    city = await session.get(MarketCity, listing.city_id) if listing.city_id else None
    return BankListingDetail.model_validate(
        _card_fields(listing, hood, now)
        | {
            "area_total_m2": listing.area_total_m2,
            "area_private_m2": listing.area_private_m2,
            "accepts_fgts": listing.accepts_fgts,
            "cash_only": listing.cash_only,
            "condo_debt_rule": listing.condo_debt_rule,
            "tax_debt_rule": listing.tax_debt_rule,
            "events": [SaleEventOut.model_validate(e) for e in listing.events or []],
            "edital_url": listing.edital_url,
            "photo_count": listing.photo_count,
            "first_seen_on": listing.first_seen_on,
            "last_seen_on": listing.last_seen_on,
            "delisted_on": listing.delisted_on,
            "history": history,
            "market_source": await _market_source(session, city),
        }
    )


# --- staff ---------------------------------------------------------------------------------


async def _counts(session: AsyncSession, column: Any, *where: Any) -> list[CountOut]:
    rows = await session.execute(
        select(column, func.count()).where(*where).group_by(column).order_by(func.count().desc())
    )
    return [CountOut(key=str(getattr(k, "value", k)), count=n) for k, n in rows]


async def staff_summary(session: AsyncSession, *, public_enabled: bool) -> StaffBankSummary:
    active = BankListing.status == BankListingStatus.ACTIVE
    status_counts = {c.key: c.count for c in await _counts(session, BankListing.status)}
    snapshots = await session.scalars(
        select(BankListSnapshot).order_by(BankListSnapshot.created_at.desc()).limit(10)
    )
    runs = await session.scalars(
        select(JobRun).where(JobRun.name == JOB_NAME).order_by(JobRun.started_at.desc()).limit(10)
    )
    return StaffBankSummary(
        public_enabled=public_enabled,
        active=status_counts.get(BankListingStatus.ACTIVE.value, 0),
        delisted=status_counts.get(BankListingStatus.DELISTED.value, 0),
        by_modality=await _counts(session, BankListing.modality, active),
        by_state=(await _counts(session, BankListing.state, active))[:10],
        match_levels=await _counts(
            session, BankListing.match_level, active, BankListing.city_id.is_not(None)
        ),
        confidence=await _counts(
            session,
            BankListing.estimate_confidence,
            active,
            BankListing.estimate_confidence.is_not(None),
        ),
        details_read=await session.scalar(
            select(func.count()).where(active, BankListing.detail_fetched_at.is_not(None))
        )
        or 0,
        snapshots=[
            SnapshotOut(
                snapshot_on=s.snapshot_on,
                generated_on=s.generated_on,
                rows=s.rows,
                applied=s.applied,
                report=s.report,
            )
            for s in snapshots
        ],
        runs=[
            JobRunOut(
                status=r.status.value,
                started_at=r.started_at,
                finished_at=r.finished_at,
                error=r.error,
                details=r.details,
            )
            for r in runs
        ],
    )


async def staff_list(
    session: AsyncSession,
    *,
    state: str | None,
    status: BankListingStatus | None,
    match_level: MatchLevel | None,
    limit: int,
    offset: int,
) -> StaffBankListingPage:
    query = select(BankListing)
    if state:
        query = query.where(BankListing.state == state.upper())
    if status:
        query = query.where(BankListing.status == status)
    if match_level:
        query = query.where(BankListing.match_level == match_level)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.execute(
        _with_hood(query)
        .order_by(BankListing.last_seen_on.desc(), BankListing.external_id)
        .limit(limit)
        .offset(offset)
    )
    return StaffBankListingPage(
        items=[_staff_row(listing, hood) for listing, hood in rows], total=total
    )


def _staff_row(listing: BankListing, hood: MarketNeighborhood | None) -> StaffBankListing:
    return StaffBankListing(
        id=listing.id,
        source=listing.source,
        external_id=listing.external_id,
        status=listing.status,
        modality=listing.modality,
        property_type=listing.property_type,
        state=listing.state,
        city_name=listing.city_name,
        neighborhood_raw=listing.neighborhood_raw,
        address=listing.address_raw,
        match_level=listing.match_level,
        neighborhood=BankPlaceRef(slug=hood.slug, name=hood.name) if hood else None,
        list_price_cents=listing.list_price_cents,
        min_price_2nd_cents=listing.min_price_2nd_cents,
        appraisal_cents=listing.appraisal_cents,
        estimate_center_cents=listing.estimate_center_cents,
        estimate_confidence=listing.estimate_confidence,
        estimate_comparables=listing.estimate_comparables,
        area_suspect=listing.area_suspect,
        detail_fetched_at=listing.detail_fetched_at,
        last_seen_on=listing.last_seen_on,
        is_demo=listing.is_demo,
    )
