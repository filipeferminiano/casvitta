"""Work lists for the crawl host and the platform ranking (SUP-2).

The crawler never reads the database: the API writes JSONL frontier files (crawl-outbox) and the
crawler writes runs back to the crawl inbox.
"""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings import Settings
from app.core.time import today_local, utcnow
from app.domains.market_data.models import MarketCity, MarketNeighborhood, MarketStreet
from app.domains.prospecting.models import EnrichmentRecord, Prospect, ProspectKind
from app.domains.supply.discovery.models import PortalStockObservation
from app.domains.supply.models import SupplySource, SupplyTarget, TargetStatus
from app.domains.supply.priority import agency_priority, load_config
from app.domains.supply.street_match import canonical

PROBE_AGAIN_AFTER_DAYS = 30
COVERAGE_GOAL = 0.70


async def target_streets(session: AsyncSession) -> list[dict[str, Any]]:
    """Active and manual targets, highest priority first, with names for the portals' search."""
    rows = await session.execute(
        select(SupplyTarget, MarketStreet, MarketNeighborhood, MarketCity)
        .join(MarketStreet, MarketStreet.id == SupplyTarget.street_id)
        .join(MarketNeighborhood, MarketNeighborhood.id == MarketStreet.neighborhood_id)
        .join(MarketCity, MarketCity.id == MarketStreet.city_id)
        .where(SupplyTarget.status != TargetStatus.PAUSED)
        .order_by(SupplyTarget.priority.desc())
    )
    return [
        {
            "target_id": str(t.id),
            "street_id": str(street.id),
            "city_slug": city.slug,
            "city_name": city.name,
            "uf": city.uf,
            "neighborhood_slug": hood.slug,
            "neighborhood_name": hood.name,
            "street_slug": street.slug,
            "street_name": street.name,
            "transaction": t.transaction.value,
            "priority": t.priority,
        }
        for t, street, hood, city in rows
    ]


async def agency_estimates(
    session: AsyncSession, settings: Settings
) -> dict[uuid.UUID, list[tuple[float, int]]]:
    """Per agency: (street priority, listings seen on that street) over target streets."""
    since = utcnow() - timedelta(days=settings.discovery_window_days)
    priorities = {
        street_id: priority
        for street_id, priority in await session.execute(
            select(SupplyTarget.street_id, func.max(SupplyTarget.priority))
            .where(SupplyTarget.status != TargetStatus.PAUSED)
            .group_by(SupplyTarget.street_id)
        )
    }
    out: dict[uuid.UUID, list[tuple[float, int]]] = defaultdict(list)
    for agency_id, street_id, count in await session.execute(
        select(
            PortalStockObservation.agency_prospect_id,
            PortalStockObservation.street_id,
            func.count(),
        )
        .where(
            PortalStockObservation.agency_prospect_id.is_not(None),
            PortalStockObservation.street_id.is_not(None),
            PortalStockObservation.last_seen_at >= since,
        )
        .group_by(PortalStockObservation.agency_prospect_id, PortalStockObservation.street_id)
    ):
        if street_id in priorities and agency_id is not None:
            out[agency_id].append((priorities[street_id], int(count)))
    return dict(out)


async def probe_list(
    session: AsyncSession, settings: Settings, *, limit: int = 500
) -> list[dict[str, Any]]:
    """Agency websites to probe: agencies with stock on target streets first (by agency
    priority), then agencies registered in target neighborhoods. Skips domains probed in the
    last 30 days and switched-off sources."""
    config = load_config()
    estimates = await agency_estimates(session, settings)
    hood_names = {
        canonical(name)
        for (name,) in await session.execute(
            select(MarketNeighborhood.name)
            .join(MarketStreet, MarketStreet.neighborhood_id == MarketNeighborhood.id)
            .join(SupplyTarget, SupplyTarget.street_id == MarketStreet.id)
            .where(SupplyTarget.status != TargetStatus.PAUSED)
            .distinct()
        )
    }
    recent = utcnow() - timedelta(days=PROBE_AGAIN_AFTER_DAYS)
    skip = {
        domain
        for domain, checked, enabled in await session.execute(
            select(SupplySource.domain, SupplySource.robots_checked_at, SupplySource.enabled)
        )
        if not enabled or (checked is not None and checked >= recent)
    }
    sites: dict[uuid.UUID, str] = {}
    for prospect_id, value in await session.execute(
        select(EnrichmentRecord.prospect_id, EnrichmentRecord.value)
        .where(EnrichmentRecord.field == "website")
        .order_by(EnrichmentRecord.collected_at.desc())
    ):
        if isinstance(value, str) and prospect_id not in sites:
            sites[prospect_id] = value.strip().lower().removeprefix("www.")
    rows: list[dict[str, Any]] = []
    for prospect_id, name, hoods in await session.execute(
        select(Prospect.id, Prospect.name, Prospect.neighborhoods).where(
            Prospect.kind == ProspectKind.PJ,
            Prospect.is_demo.is_(False),
            Prospect.suppressed_at.is_(None),
            Prospect.id.in_(list(sites)),
        )
    ):
        domain = sites[prospect_id]
        if domain in skip:
            continue
        streets = estimates.get(prospect_id, [])
        in_target_hood = any(canonical(h) in hood_names for h in hoods or [])
        if not streets and not in_target_hood:
            continue
        rows.append(
            {
                "domain": domain,
                "prospect_id": str(prospect_id),
                "agency_name": name,
                "priority": agency_priority(streets, "platform_parser", config),
                "est_listings": sum(n for _, n in streets),
            }
        )
    rows.sort(key=lambda r: (-r["priority"], -r["est_listings"], r["domain"]))
    return rows[:limit]


def write_frontier(settings: Settings, name: str, rows: list[dict[str, Any]]) -> Path:
    folder = Path(settings.crawl_outbox_dir).resolve() / "frontier"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}-{today_local().isoformat()}.jsonl"
    partial = path.with_suffix(".partial")
    partial.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )
    partial.replace(path)
    return path


@dataclass(frozen=True, slots=True)
class PlatformRow:
    platform: str
    agencies: int
    est_listings: int
    share: float
    cumulative: float
    build_parser: bool


async def platform_ranking(session: AsyncSession, settings: Settings) -> list[PlatformRow]:
    """Detected platforms by estimated listings on target streets (agencies when no portal
    counts yet). The top ones that together reach 70 % get a dedicated parser in SUP-3."""
    estimates = await agency_estimates(session, settings)
    by_platform: dict[str, list[int]] = defaultdict(list)
    for platform, prospect_id, robots in await session.execute(
        select(
            SupplySource.detected_platform,
            SupplySource.agency_prospect_id,
            SupplySource.robots_status,
        )
    ):
        key = platform or (
            "(robots.txt bloqueia)" if robots.value == "disallowed" else "(não detectado)"
        )
        listings = sum(n for _, n in estimates.get(prospect_id, [])) if prospect_id else 0
        by_platform[key].append(listings)
    use_listings = any(sum(v) for v in by_platform.values())
    weight = {k: (sum(v) if use_listings else len(v)) for k, v in by_platform.items()}
    total = sum(weight.values()) or 1
    rows: list[PlatformRow] = []
    cumulative = 0.0
    for key in sorted(weight, key=lambda k: -weight[k]):
        share = weight[key] / total
        buildable = not key.startswith("(")
        before = cumulative
        if buildable:
            cumulative += share
        rows.append(
            PlatformRow(
                platform=key,
                agencies=len(by_platform[key]),
                est_listings=sum(by_platform[key]),
                share=round(share, 4),
                cumulative=round(cumulative, 4),
                build_parser=buildable and before < COVERAGE_GOAL,
            )
        )
    return rows
