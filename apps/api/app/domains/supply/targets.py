"""Supply targets: the streets that need listings, from Search Console demand (SUP-1, BO32).

Nightly: page demand of the last 28 days (ending at the newest Search Console day) is resolved to
streets and summed per street × transaction. A street becomes an `active` target at
TARGET_MIN_IMPRESSIONS_28D impressions; staff can add one (`manual`) or pause one (`paused`), and
those keep their status whatever the demand. Active targets that fall below the threshold are
dropped. Every target gets its priority and the components BO32 shows.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.logging import get_logger
from app.core.settings import Settings
from app.core.time import today_local, utcnow
from app.domains.accounts.models import AuditLog
from app.domains.listings.models import Channel
from app.domains.market_data.models import MarketCity, MarketNeighborhood, MarketStreet
from app.domains.properties.models import Transaction
from app.domains.properties.service import _slug_text, public_listings
from app.domains.staff.audit import Actor, record
from app.domains.staff.models import StaffUser
from app.domains.staff.service import actor_name
from app.domains.supply.models import (
    DemandSource,
    SeoPageDemand,
    SupplyTarget,
    TargetStatus,
    TargetTransaction,
)
from app.domains.supply.pages import MarketStreetResolver, PageRef, PlaceResolver, parse_page
from app.domains.supply.priority import PriorityConfig, load_config, street_priority

log = get_logger(__name__)

WINDOW_DAYS = 28
GAP_CLIENT_LISTINGS = 3  # BO32 "Lacuna": demand above the threshold and < 3 client listings
Key = tuple[uuid.UUID, TargetTransaction]


@dataclass(slots=True)
class Demand:
    impressions: int = 0
    clicks: int = 0
    weighted_position: float = 0.0
    pages: set[str] = field(default_factory=set)

    def add(self, impressions: int, clicks: int, position: float, path: str) -> None:
        self.impressions += impressions
        self.clicks += clicks
        self.weighted_position += position * impressions
        self.pages.add(path)

    @property
    def avg_position(self) -> float | None:
        if not self.impressions:
            return None
        return round(self.weighted_position / self.impressions, 2)


@dataclass(frozen=True, slots=True)
class RecomputeResult:
    window_start: date
    window_end: date
    pages: int
    unresolved_pages: int
    created: int
    updated: int
    dropped: int


async def _window_end(session: AsyncSession, settings: Settings) -> date:
    """The newest day with page demand, from the API or an uploaded export, whichever is later
    (a fresh CSV must not be ignored because older API rows exist)."""
    api = await session.scalar(
        select(func.max(SeoPageDemand.day)).where(
            SeoPageDemand.source == DemandSource.API, SeoPageDemand.query == ""
        )
    )
    csv = await session.scalar(
        select(func.max(SeoPageDemand.day)).where(SeoPageDemand.source == DemandSource.CSV)
    )
    days = [d for d in (api, csv) if d is not None]
    return max(days) if days else today_local() - timedelta(days=settings.gsc_lag_days)


async def page_totals(
    session: AsyncSession, start: date, end: date
) -> dict[str, tuple[int, int, float]]:
    """page_path → (impressions, clicks, impression-weighted position sum). API first; the CSV
    export only for pages the API has no rows for in the window."""
    totals: dict[str, tuple[int, int, float]] = {}
    api = await session.execute(
        select(
            SeoPageDemand.page_path,
            func.sum(SeoPageDemand.impressions),
            func.sum(SeoPageDemand.clicks),
            func.sum(SeoPageDemand.position * SeoPageDemand.impressions),
        )
        .where(
            SeoPageDemand.source == DemandSource.API,
            SeoPageDemand.query == "",
            SeoPageDemand.day >= start,
            SeoPageDemand.day <= end,
        )
        .group_by(SeoPageDemand.page_path)
    )
    for path, impressions, clicks, weighted in api:
        totals[path] = (int(impressions or 0), int(clicks or 0), float(weighted or 0.0))
    newest_csv = await session.scalar(
        select(func.max(SeoPageDemand.day)).where(
            SeoPageDemand.source == DemandSource.CSV,
            SeoPageDemand.day >= start,
            SeoPageDemand.day <= end,
        )
    )
    if newest_csv is not None:
        csv_rows = await session.execute(
            select(
                SeoPageDemand.page_path,
                func.sum(SeoPageDemand.impressions),
                func.sum(SeoPageDemand.clicks),
                func.sum(SeoPageDemand.position * SeoPageDemand.impressions),
            )
            .where(SeoPageDemand.source == DemandSource.CSV, SeoPageDemand.day == newest_csv)
            .group_by(SeoPageDemand.page_path)
        )
        for path, impressions, clicks, weighted in csv_rows:
            if path not in totals:
                totals[path] = (int(impressions or 0), int(clicks or 0), float(weighted or 0.0))
    return totals


def street_demand(
    totals: dict[str, tuple[int, int, float]], resolver: PlaceResolver
) -> tuple[dict[Key, Demand], int]:
    """Demand per street × transaction, and how many street pages did not resolve."""
    demand: dict[Key, Demand] = defaultdict(Demand)
    unresolved = 0
    for path, (impressions, clicks, weighted) in totals.items():
        ref = parse_page(path)
        if ref is None or ref.kind == "neighborhood":
            continue  # neighborhood pages are kept in seo_page_demand, not targeted
        street_id = resolver.street_id(ref)
        if street_id is None:
            unresolved += 1
            continue
        position = weighted / impressions if impressions else 0.0
        demand[(street_id, ref.transaction)].add(impressions, clicks, position, path)
    return demand, unresolved


async def client_live_counts(session: AsyncSession, resolver: PlaceResolver) -> dict[Key, int]:
    """Live client listings per street, through the public gate (CRECI verified, publishing not
    paused). A listing counts on a street only when its broker shows the street publicly, as on
    the street pages; it counts for its transaction and for `both`."""
    counts: dict[Key, int] = defaultdict(int)
    listings = await public_listings(session, channel=Channel.MARKETPLACE, limit=100_000)
    for listing in listings:
        if not listing.street:
            continue
        ref = PageRef(
            "street",
            TargetTransaction.BOTH,
            _slug_text(listing.city),
            _slug_text(listing.neighborhood),
            _slug_text(listing.street),
        )
        street_id = resolver.street_id(ref)
        if street_id is None:
            continue
        own = (
            TargetTransaction.SALE
            if listing.transaction == Transaction.SALE
            else (TargetTransaction.RENT)
        )
        counts[(street_id, own)] += 1
        counts[(street_id, TargetTransaction.BOTH)] += 1
    return counts


def _impressions(n: int) -> str:
    return f"{n:,} {'impressão' if n == 1 else 'impressões'}".replace(",", ".")


def demand_reason(impressions: int, threshold: int) -> str:
    """Why an active target is one, in pt-BR (shown in BO32)."""
    if threshold <= 1:
        return f"{_impressions(impressions)} em 28 dias"
    return f"{_impressions(impressions)} em 28 dias (mínimo {threshold:,})".replace(",", ".")


def _score(
    target: SupplyTarget, settings: Settings, config: PriorityConfig
) -> tuple[float, dict[str, Any]]:
    impressions = target.impressions_28d
    if target.status is TargetStatus.MANUAL:
        # Staff chose the street: it ranks at least like a street at the threshold.
        impressions = max(impressions, settings.target_min_impressions_28d)
    return street_priority(
        impressions,
        target.avg_position,
        target.client_live + target.indexed_live,
        settings.target_listings_per_street,
        config,
    )


async def recompute(
    session: AsyncSession,
    settings: Settings,
    *,
    resolver: PlaceResolver | None = None,
    config: PriorityConfig | None = None,
) -> RecomputeResult:
    config = config or load_config()
    end = await _window_end(session, settings)
    start = end - timedelta(days=WINDOW_DAYS - 1)
    totals = await page_totals(session, start, end)
    if resolver is None:
        refs = [ref for ref in map(parse_page, totals) if ref is not None]
        resolver = await MarketStreetResolver.load(session, refs)
    demand, unresolved = street_demand(totals, resolver)
    live = await client_live_counts(session, resolver)
    existing = {
        (t.street_id, t.transaction): t for t in await session.scalars(select(SupplyTarget))
    }
    now = utcnow()
    created = updated = dropped = 0
    threshold = settings.target_min_impressions_28d
    for key in set(demand) | set(existing):
        stats = demand.get(key, Demand())
        target = existing.get(key)
        qualifies = stats.impressions >= threshold
        if target is None:
            if not qualifies:
                continue
            target = SupplyTarget(
                street_id=key[0],
                transaction=key[1],
                status=TargetStatus.ACTIVE,
                reason=demand_reason(stats.impressions, threshold),
            )
            session.add(target)
            created += 1
        elif target.status is TargetStatus.ACTIVE and not qualifies:
            await session.delete(target)
            dropped += 1
            continue
        else:
            updated += 1
            if target.status is TargetStatus.ACTIVE:
                target.reason = demand_reason(stats.impressions, threshold)
        target.impressions_28d = stats.impressions
        target.clicks_28d = stats.clicks
        target.avg_position = stats.avg_position
        target.client_live = live.get(key, 0)
        target.indexed_live = 0  # indexed listings go live in SUP-5
        target.priority, components = _score(target, settings, config)
        target.priority_components = {
            **components,
            "pages": sorted(stats.pages)[:20],
            "window_start": start.isoformat(),
            "window_end": end.isoformat(),
        }
        target.computed_at = now
    await session.commit()
    result = RecomputeResult(start, end, len(totals), unresolved, created, updated, dropped)
    log.info(
        "supply_targets_recomputed",
        window_end=end.isoformat(),
        pages=len(totals),
        unresolved=unresolved,
        created=created,
        updated=updated,
        dropped=dropped,
    )
    return result


# ------------------------------------------------------------------ staff (BO32)


class TargetOut(BaseModel):
    id: uuid.UUID
    street_id: uuid.UUID
    street_name: str
    street_slug: str
    neighborhood_name: str
    neighborhood_slug: str
    city_slug: str
    transaction: TargetTransaction
    status: TargetStatus
    reason: str
    impressions_28d: int
    clicks_28d: int
    avg_position: float | None
    client_live: int
    indexed_live: int
    priority: float
    priority_components: dict[str, Any]
    gap: bool  # "Lacuna": demand above the threshold and fewer than 3 client listings
    computed_at: str | None


class TargetPage(BaseModel):
    items: list[TargetOut]
    total: int
    threshold: int
    listings_per_street: int  # the goal behind "lacuna de oferta" (e.g. 1 de 12 no ar)
    window_end: date | None


class ManualTargetIn(BaseModel):
    """A street by id, or by the URL of one of our street pages (the transaction then comes
    from the URL unless given)."""

    street_id: uuid.UUID | None = None
    page_url: str | None = Field(default=None, max_length=600)
    transaction: TargetTransaction | None = None
    reason: str = Field(min_length=3, max_length=200)


class TargetStatusIn(BaseModel):
    status: TargetStatus
    reason: str = Field(min_length=3, max_length=200)


async def list_targets(
    session: AsyncSession,
    settings: Settings,
    *,
    status: TargetStatus | None = None,
    gap_only: bool = False,
    limit: int = 100,
    offset: int = 0,
) -> TargetPage:
    query = (
        select(SupplyTarget, MarketStreet, MarketNeighborhood, MarketCity)
        .join(MarketStreet, MarketStreet.id == SupplyTarget.street_id)
        .join(MarketNeighborhood, MarketNeighborhood.id == MarketStreet.neighborhood_id)
        .join(MarketCity, MarketCity.id == MarketStreet.city_id)
    )
    threshold = settings.target_min_impressions_28d
    if status is not None:
        query = query.where(SupplyTarget.status == status)
    if gap_only:
        query = query.where(
            SupplyTarget.impressions_28d >= threshold,
            SupplyTarget.client_live < GAP_CLIENT_LISTINGS,
        )
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.execute(
        query.order_by(
            case((SupplyTarget.status == TargetStatus.PAUSED, 1), else_=0),
            SupplyTarget.priority.desc(),
            SupplyTarget.id,
        )
        .limit(limit)
        .offset(offset)
    )
    items = [
        TargetOut(
            id=t.id,
            street_id=street.id,
            street_name=street.name,
            street_slug=street.slug,
            neighborhood_name=hood.name,
            neighborhood_slug=hood.slug,
            city_slug=city.slug,
            transaction=t.transaction,
            status=t.status,
            reason=t.reason,
            impressions_28d=t.impressions_28d,
            clicks_28d=t.clicks_28d,
            avg_position=t.avg_position,
            client_live=t.client_live,
            indexed_live=t.indexed_live,
            priority=t.priority,
            priority_components=t.priority_components,
            gap=t.impressions_28d >= threshold and t.client_live < GAP_CLIENT_LISTINGS,
            computed_at=t.computed_at.isoformat() if t.computed_at else None,
        )
        for t, street, hood, city in rows
    ]
    return TargetPage(
        items=items,
        total=total,
        threshold=threshold,
        listings_per_street=settings.target_listings_per_street,
        window_end=await _window_end(session, settings),
    )


async def _street_for(
    session: AsyncSession, data: ManualTargetIn
) -> tuple[uuid.UUID, TargetTransaction]:
    if data.page_url:
        ref = parse_page(data.page_url)
        street_id = None
        if ref is not None and ref.kind == "street":
            street_id = (await MarketStreetResolver.load(session)).street_id(ref)
        if ref is None or street_id is None:
            raise AppError("supply_target_page_unknown", status_code=422)
        return street_id, data.transaction or ref.transaction
    if data.street_id is None or await session.get(MarketStreet, data.street_id) is None:
        raise AppError("not_found", status_code=404)
    return data.street_id, data.transaction or TargetTransaction.BOTH


async def add_manual(
    session: AsyncSession, actor: Actor, settings: Settings, data: ManualTargetIn
) -> SupplyTarget:
    street_id, transaction = await _street_for(session, data)
    target = await session.scalar(
        select(SupplyTarget).where(
            SupplyTarget.street_id == street_id,
            SupplyTarget.transaction == transaction,
        )
    )
    if target is None:
        target = SupplyTarget(
            street_id=street_id,
            transaction=transaction,
            impressions_28d=0,
            clicks_28d=0,
            client_live=0,
            indexed_live=0,
            priority_components={},
        )
        session.add(target)
    target.status = TargetStatus.MANUAL
    target.reason = data.reason
    target.status_changed_by_staff_id = actor.staff_id
    target.priority, components = _score(target, settings, load_config())
    target.priority_components = {**(target.priority_components or {}), **components}
    await session.flush()
    record(
        session,
        actor,
        "supply.target_added",
        "supply_targets",
        target.id,
        reason=data.reason,
        transaction=transaction.value,
    )
    await session.commit()
    return target


async def set_status(
    session: AsyncSession,
    actor: Actor,
    settings: Settings,
    target_id: uuid.UUID,
    data: TargetStatusIn,
) -> SupplyTarget:
    target = await session.get(SupplyTarget, target_id)
    if target is None:
        raise AppError("not_found", status_code=404)
    before = target.status
    target.status = data.status
    target.reason = data.reason
    target.status_changed_by_staff_id = actor.staff_id
    target.priority, components = _score(target, settings, load_config())
    target.priority_components = {**(target.priority_components or {}), **components}
    record(
        session,
        actor,
        "supply.target_status_changed",
        "supply_targets",
        target.id,
        reason=data.reason,
        before=before.value,
        after=data.status.value,
    )
    await session.commit()
    return target


class DemandStatus(BaseModel):
    gsc_enabled: bool
    newest_api_day: date | None
    newest_csv_day: date | None
    page_rows: int
    query_rows: int


async def demand_status(session: AsyncSession, settings: Settings) -> DemandStatus:
    newest_api = await session.scalar(
        select(func.max(SeoPageDemand.day)).where(SeoPageDemand.source == DemandSource.API)
    )
    newest_csv = await session.scalar(
        select(func.max(SeoPageDemand.day)).where(SeoPageDemand.source == DemandSource.CSV)
    )
    page_rows = await session.scalar(
        select(func.count()).select_from(SeoPageDemand).where(SeoPageDemand.query == "")
    )
    query_rows = await session.scalar(
        select(func.count()).select_from(SeoPageDemand).where(SeoPageDemand.query != "")
    )
    return DemandStatus(
        gsc_enabled=settings.gsc_enabled,
        newest_api_day=newest_api,
        newest_csv_day=newest_csv,
        page_rows=page_rows or 0,
        query_rows=query_rows or 0,
    )


class TargetHistoryItem(BaseModel):
    occurred_at: str
    action: str  # supply.target_added, supply.target_status_changed
    actor_name: str
    reason: str | None
    before: str | None
    after: str | None


async def history(session: AsyncSession, target_id: uuid.UUID) -> list[TargetHistoryItem]:
    """Staff changes to one target, newest first, from the audit log."""
    if await session.get(SupplyTarget, target_id) is None:
        raise AppError("not_found", status_code=404)
    rows = await session.execute(
        select(AuditLog, StaffUser.name)
        .outerjoin(StaffUser, StaffUser.id == AuditLog.actor_staff_id)
        .where(AuditLog.entity == "supply_targets", AuditLog.entity_id == str(target_id))
        .order_by(AuditLog.occurred_at.desc(), AuditLog.id.desc())
        .limit(50)
    )
    out: list[TargetHistoryItem] = []
    for row, name in rows:
        details = row.details or {}
        added = row.action == "supply.target_added"
        out.append(
            TargetHistoryItem(
                occurred_at=row.occurred_at.isoformat(),
                action=row.action,
                actor_name=actor_name(row, name),
                reason=row.reason,
                before=details.get("before"),
                after=details.get("after") or ("manual" if added else None),
            )
        )
    return out
