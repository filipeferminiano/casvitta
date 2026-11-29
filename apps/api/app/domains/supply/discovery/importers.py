"""Crawl-inbox importers for discovery runs: portal stock counts and agency-site probes."""

from __future__ import annotations

import contextlib
import uuid
from collections import Counter
from datetime import datetime
from typing import Any, ClassVar
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import utcnow
from app.domains.prospecting.models import ScrapeRun
from app.domains.supply.discovery.agencies import AgencyIndex
from app.domains.supply.discovery.models import PortalStockObservation
from app.domains.supply.models import RobotsStatus, SourceHealth, SupplySource
from app.domains.supply.street_match import StreetIndex

PORTALS = ("zap", "vivareal", "olx", "quintoandar", "imovelweb")
TRANSACTIONS = {"sale", "rent"}


def _text(value: object, limit: int) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text[:limit] or None


class PortalImporter:
    """Records: portal_listing_id, transaction, street_raw, neighborhood_raw, price_band,
    agency_name, agency_creci, agency_profile_url. Nothing else from a portal is kept."""

    fill_fields: tuple[str, ...] = ("agency_name", "street_raw", "transaction")

    def __init__(self, portal: str) -> None:
        self.portal = portal

    async def import_records(
        self, session: AsyncSession, run: ScrapeRun, records: list[dict[str, Any]]
    ) -> dict[str, int]:
        streets = await StreetIndex.load(session)
        agencies = await AgencyIndex.load(session)
        outcomes: Counter[str] = Counter()
        now = utcnow()
        ids = [str(r.get("portal_listing_id") or "") for r in records]
        existing = {
            o.portal_listing_id: o
            for o in await session.scalars(
                select(PortalStockObservation).where(
                    PortalStockObservation.portal == self.portal,
                    PortalStockObservation.portal_listing_id.in_([i for i in ids if i]),
                )
            )
        }
        seen: set[str] = set()
        for record in records:
            listing_id = _text(record.get("portal_listing_id"), 80)
            transaction = record.get("transaction")
            if not listing_id or transaction not in TRANSACTIONS or listing_id in seen:
                outcomes["skipped"] += 1
                continue
            seen.add(listing_id)
            street = streets.match(record.get("street_raw"), record.get("neighborhood_raw"))
            agency = agencies.match(record.get("agency_name"), record.get("agency_creci"))
            row = existing.get(listing_id)
            if row is None:
                row = PortalStockObservation(
                    portal=self.portal, portal_listing_id=listing_id, first_seen_at=now
                )
                session.add(row)
                outcomes["created"] += 1
            else:
                outcomes["matched"] += 1
            row.transaction = str(transaction)
            row.price_band = _text(record.get("price_band"), 20)
            row.street_raw = _text(record.get("street_raw"), 200)
            row.neighborhood_raw = _text(record.get("neighborhood_raw"), 120)
            row.street_id = street.street_id
            row.neighborhood_id = street.neighborhood_id
            row.match_confidence = street.confidence
            row.agency_name = _text(record.get("agency_name"), 200)
            row.agency_creci = _text(record.get("agency_creci"), 20)
            row.agency_profile_url = _text(record.get("agency_profile_url"), 500)
            row.agency_prospect_id = agency.prospect_id
            row.agency_match = agency.how if agency.prospect_id else "none"
            row.last_seen_at = now
            row.last_run_id = run.id
            outcomes[f"street_{street.how}"] += 1
            outcomes[f"agency_{agency.how}"] += 1
        await session.flush()
        return dict(outcomes)


def _domain(value: object) -> str | None:
    text = str(value or "").strip().lower()
    if not text:
        return None
    host = urlsplit(text if "//" in text else f"//{text}").hostname or ""
    host = host.removeprefix("www.")
    return host[:253] or None


class AgencyProbeImporter:
    """Records from casvitta_crawl probe: domain, prospect_id, status, platform, signals,
    sitemap_urls, has_json_ld. Upserts supply_sources (one row per agency website)."""

    fill_fields: tuple[str, ...] = ("domain", "status")
    STATUSES: ClassVar[dict[str, tuple[RobotsStatus, SourceHealth]]] = {
        "ok": (RobotsStatus.ALLOWED, SourceHealth.OK),
        "robots_disallowed": (RobotsStatus.DISALLOWED, SourceHealth.OK),
        "blocked": (RobotsStatus.BLOCKED, SourceHealth.FAILING),
        "unreachable": (RobotsStatus.UNKNOWN, SourceHealth.FAILING),
    }

    async def import_records(
        self, session: AsyncSession, run: ScrapeRun, records: list[dict[str, Any]]
    ) -> dict[str, int]:
        outcomes: Counter[str] = Counter()
        now: datetime = utcnow()
        domains = [d for d in (_domain(r.get("domain")) for r in records) if d]
        existing = {
            s.domain: s
            for s in await session.scalars(
                select(SupplySource).where(SupplySource.domain.in_(domains))
            )
        }
        for record in records:
            domain = _domain(record.get("domain"))
            status = str(record.get("status") or "")
            if domain is None or status not in self.STATUSES:
                outcomes["skipped"] += 1
                continue
            source = existing.get(domain)
            if source is None:
                source = SupplySource(
                    domain=domain, platform_signals={}, sitemap_urls=[], enabled=True
                )
                session.add(source)
                existing[domain] = source
                outcomes["created"] += 1
            else:
                outcomes["matched"] += 1
            robots, health = self.STATUSES[status]
            prospect = record.get("prospect_id")
            if prospect and source.agency_prospect_id is None:
                with contextlib.suppress(ValueError):
                    source.agency_prospect_id = uuid.UUID(str(prospect))
            source.robots_status = robots
            source.robots_checked_at = now
            source.health = health
            if status == "ok":
                source.detected_platform = _text(record.get("platform"), 60)
                signals = record.get("signals")
                source.platform_signals = {
                    **(signals if isinstance(signals, dict) else {}),
                    "has_json_ld": bool(record.get("has_json_ld")),
                }
                sitemaps = record.get("sitemap_urls")
                if isinstance(sitemaps, list):
                    source.sitemap_urls = [str(u)[:500] for u in sitemaps[:20]]
            source.last_run_id = run.id
            source.last_run_at = now
            outcomes[f"status_{status}"] += 1
        await session.flush()
        return dict(outcomes)
