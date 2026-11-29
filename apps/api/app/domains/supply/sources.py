"""BO35 · Fontes e execuções: agency websites, their probes and crawl runs, the daily budget.

Portal counts appear here only as internal totals per agency ("anúncios nos portais"); nothing
from a portal is public (CLAUDE.md §8.5).
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.settings import Settings
from app.core.time import TZ, utcnow
from app.domains.market_data.models import MarketNeighborhood, MarketStreet
from app.domains.prospecting.models import Prospect, ScrapeRun, ScrapeRunKind
from app.domains.staff.audit import Actor, record
from app.domains.supply.discovery import frontier
from app.domains.supply.discovery.models import PortalStockObservation
from app.domains.supply.models import RobotsStatus, SourceHealth, SupplySource


class SourceOut(BaseModel):
    id: uuid.UUID
    domain: str
    agency_prospect_id: uuid.UUID | None
    agency_name: str | None
    platform: str | None
    robots_status: RobotsStatus
    health: SourceHealth
    enabled: bool
    disabled_reason: str | None
    has_json_ld: bool
    sitemaps: int
    portal_listings: int  # seen on portals in the discovery window (internal count)
    indexed_listings: int  # collected from the site itself (SUP-3)
    last_probe_at: datetime | None
    last_run_at: datetime | None


class PlatformCount(BaseModel):
    platform: str
    sources: int


class SourcePage(BaseModel):
    items: list[SourceOut]
    total: int
    platforms: list[PlatformCount]
    statuses: dict[str, int]


class PortalStreet(BaseModel):
    street_name: str
    neighborhood_name: str
    listings: int


class SourceDetail(SourceOut):
    signals: dict[str, Any]
    sitemap_urls: list[str]
    portal_streets: list[PortalStreet]


class SourceSwitchIn(BaseModel):
    enabled: bool
    reason: str = Field(min_length=3, max_length=300)


class RunOut(BaseModel):
    id: uuid.UUID
    source: str
    kind: ScrapeRunKind
    operator: str
    status: str
    error: str | None
    started_at: datetime
    finished_at: datetime | None
    pages_fetched: int | None
    pages_skipped_robots: int | None
    stopped_reason: str | None
    rows_read: int
    rows_created: int
    rows_review: int
    outcomes: dict[str, int]
    scope: dict[str, Any]


class BudgetOut(BaseModel):
    pages_today: int
    daily_cap: int
    recheck_share: float
    recheck_reserved: int
    per_host_cap: int


class PlatformRankOut(BaseModel):
    platform: str
    agencies: int
    est_listings: int
    share: float
    cumulative: float
    build_parser: bool


STATUS_FILTERS = {
    "ok": SupplySource.health == SourceHealth.OK,
    "robots": SupplySource.robots_status == RobotsStatus.DISALLOWED,
    "blocked": SupplySource.robots_status == RobotsStatus.BLOCKED,
    "failing": SupplySource.health == SourceHealth.FAILING,
    "off": SupplySource.enabled.is_(False),
}


async def _portal_counts(
    session: AsyncSession, settings: Settings, prospect_ids: list[uuid.UUID]
) -> dict[uuid.UUID, int]:
    if not prospect_ids:
        return {}
    since = utcnow() - timedelta(days=settings.discovery_window_days)
    rows = await session.execute(
        select(PortalStockObservation.agency_prospect_id, func.count())
        .where(
            PortalStockObservation.agency_prospect_id.in_(prospect_ids),
            PortalStockObservation.last_seen_at >= since,
        )
        .group_by(PortalStockObservation.agency_prospect_id)
    )
    return {pid: int(n) for pid, n in rows if pid is not None}


def _out(source: SupplySource, agency: str | None, portal: int) -> dict[str, Any]:
    signals = source.platform_signals or {}
    return {
        "id": source.id,
        "domain": source.domain,
        "agency_prospect_id": source.agency_prospect_id,
        "agency_name": agency,
        "platform": source.detected_platform,
        "robots_status": source.robots_status,
        "health": source.health,
        "enabled": source.enabled,
        "disabled_reason": source.disabled_reason,
        "has_json_ld": bool(signals.get("has_json_ld")),
        "sitemaps": len(source.sitemap_urls or []),
        "portal_listings": portal,
        "indexed_listings": 0,
        "last_probe_at": source.robots_checked_at,
        "last_run_at": source.last_run_at,
    }


def _filtered(
    query: Select[SupplySource, str | None], q: str | None, platform: str | None, status: str | None
) -> Select[SupplySource, str | None]:
    if q:
        like = f"%{q.strip().lower()}%"
        query = query.where(
            or_(func.lower(SupplySource.domain).like(like), func.lower(Prospect.name).like(like))
        )
    if platform == "(nenhuma)":
        query = query.where(SupplySource.detected_platform.is_(None))
    elif platform:
        query = query.where(SupplySource.detected_platform == platform)
    if status in STATUS_FILTERS:
        query = query.where(STATUS_FILTERS[status])
    return query


async def list_sources(
    session: AsyncSession,
    settings: Settings,
    *,
    q: str | None = None,
    platform: str | None = None,
    status: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> SourcePage:
    base = select(SupplySource, Prospect.name).outerjoin(
        Prospect, Prospect.id == SupplySource.agency_prospect_id
    )
    query = _filtered(base, q, platform, status)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = (
        await session.execute(
            query.order_by(
                SupplySource.enabled.desc(),
                SupplySource.detected_platform.is_(None),
                SupplySource.domain,
            )
            .limit(limit)
            .offset(offset)
        )
    ).all()
    counts = await _portal_counts(
        session, settings, [s.agency_prospect_id for s, _ in rows if s.agency_prospect_id]
    )
    items = [
        SourceOut(
            **_out(s, name, counts.get(s.agency_prospect_id, 0) if s.agency_prospect_id else 0)
        )
        for s, name in rows
    ]
    platforms = [
        PlatformCount(platform=p or "(nenhuma)", sources=int(n))
        for p, n in await session.execute(
            select(SupplySource.detected_platform, func.count())
            .group_by(SupplySource.detected_platform)
            .order_by(func.count().desc())
        )
    ]
    statuses = {
        key: int(
            await session.scalar(select(func.count()).select_from(SupplySource).where(cond)) or 0
        )
        for key, cond in STATUS_FILTERS.items()
    }
    statuses["all"] = int(await session.scalar(select(func.count()).select_from(SupplySource)) or 0)
    return SourcePage(items=items, total=total, platforms=platforms, statuses=statuses)


async def get_source(
    session: AsyncSession, settings: Settings, source_id: uuid.UUID
) -> SourceDetail:
    source = await session.get(SupplySource, source_id)
    if source is None:
        raise AppError("not_found", status_code=404)
    agency = None
    streets: list[PortalStreet] = []
    portal = 0
    if source.agency_prospect_id:
        prospect = await session.get(Prospect, source.agency_prospect_id)
        agency = prospect.name if prospect else None
        since = utcnow() - timedelta(days=settings.discovery_window_days)
        by_street: dict[tuple[str, str], int] = defaultdict(int)
        for street, hood, n in await session.execute(
            select(MarketStreet.name, MarketNeighborhood.name, func.count())
            .select_from(PortalStockObservation)
            .join(MarketStreet, MarketStreet.id == PortalStockObservation.street_id)
            .join(MarketNeighborhood, MarketNeighborhood.id == MarketStreet.neighborhood_id)
            .where(
                PortalStockObservation.agency_prospect_id == source.agency_prospect_id,
                PortalStockObservation.last_seen_at >= since,
            )
            .group_by(MarketStreet.name, MarketNeighborhood.name)
        ):
            by_street[(street, hood)] += int(n)
        streets = [
            PortalStreet(street_name=s, neighborhood_name=h, listings=n)
            for (s, h), n in sorted(by_street.items(), key=lambda kv: -kv[1])[:20]
        ]
        portal = (await _portal_counts(session, settings, [source.agency_prospect_id])).get(
            source.agency_prospect_id, 0
        )
    return SourceDetail(
        **_out(source, agency, portal),
        signals={k: v for k, v in (source.platform_signals or {}).items() if k != "has_json_ld"},
        sitemap_urls=list(source.sitemap_urls or []),
        portal_streets=streets,
    )


async def switch_source(
    session: AsyncSession, actor: Actor, source_id: uuid.UUID, data: SourceSwitchIn
) -> SupplySource:
    """Kill switch (Admin): a switched-off source leaves the frontier until switched on."""
    source = await session.get(SupplySource, source_id)
    if source is None:
        raise AppError("not_found", status_code=404)
    source.enabled = data.enabled
    source.disabled_reason = None if data.enabled else data.reason
    record(
        session,
        actor,
        "supply.source_switched",
        "supply_sources",
        source.id,
        reason=data.reason,
        enabled=data.enabled,
        domain=source.domain,
    )
    await session.commit()
    return source


def _int(value: object) -> int | None:
    return value if isinstance(value, int) else None


async def list_runs(session: AsyncSession, limit: int = 50) -> list[RunOut]:
    rows = await session.scalars(
        select(ScrapeRun)
        .where(ScrapeRun.kind.in_([ScrapeRunKind.SUPPLY, ScrapeRunKind.DISCOVERY]))
        .order_by(ScrapeRun.started_at.desc())
        .limit(limit)
    )
    out: list[RunOut] = []
    for run in rows:
        params = run.parameters or {}
        stopped = params.get("stopped_reason")
        out.append(
            RunOut(
                id=run.id,
                source=run.source,
                kind=run.kind,
                operator=run.operator,
                status=run.status.value,
                error=run.error,
                started_at=run.started_at,
                finished_at=run.finished_at,
                pages_fetched=_int(params.get("pages_fetched")),
                pages_skipped_robots=_int(params.get("pages_skipped_robots")),
                stopped_reason=stopped if isinstance(stopped, str) else None,
                rows_read=run.rows_read,
                rows_created=run.rows_created,
                rows_review=run.rows_review,
                outcomes=run.outcomes or {},
                scope=run.scope or {},
            )
        )
    return out


async def budget(session: AsyncSession, settings: Settings, today: date | None = None) -> BudgetOut:
    """Pages crawled today (São Paulo day) against the daily cap, from the runs' manifests."""
    day = today or utcnow().astimezone(TZ).date()
    start = datetime.combine(day, datetime.min.time(), tzinfo=TZ)
    used = 0
    for params in await session.scalars(
        select(ScrapeRun.parameters).where(
            ScrapeRun.kind.in_([ScrapeRunKind.SUPPLY, ScrapeRunKind.DISCOVERY]),
            ScrapeRun.started_at >= start,
            ScrapeRun.started_at < start + timedelta(days=1),
        )
    ):
        used += _int((params or {}).get("pages_fetched")) or 0
    cap = settings.crawl_pages_per_day
    return BudgetOut(
        pages_today=used,
        daily_cap=cap,
        recheck_share=settings.recheck_capacity_share,
        recheck_reserved=int(cap * settings.recheck_capacity_share),
        per_host_cap=settings.crawl_pages_per_host_per_day,
    )


async def platforms(session: AsyncSession, settings: Settings) -> list[PlatformRankOut]:
    return [
        PlatformRankOut(
            platform=r.platform,
            agencies=r.agencies,
            est_listings=r.est_listings,
            share=r.share,
            cumulative=r.cumulative,
            build_parser=r.build_parser,
        )
        for r in await frontier.platform_ranking(session, settings)
    ]
