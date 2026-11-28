"""Casvitta Viagens read services (public pages)."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings import Settings
from app.domains.travel.models import Destination, PeakDate
from app.domains.travel.schemas import DestinationCard, PeakDateOut, TravelHome

TRENDING_SIZE = 4


def _card(
    destination: Destination, *, include_demo: bool, stays_count: int, median_cents: int | None
) -> DestinationCard:
    # Demo content (access, regions, events) never reaches a page that hides demo data; the
    # reference row (name, UF, kind) is real geography and always shows.
    demo_hidden = destination.is_demo and not include_demo
    return DestinationCard(
        state=destination.state,
        slug=destination.slug,
        name=destination.name,
        kind=destination.kind,
        macro_region=destination.macro_region,
        stays_count=stays_count,
        nightly_median_cents=median_cents,
        has_content=destination.access is not None and not demo_hidden,
        is_demo=destination.is_demo and not demo_hidden,
    )


async def upcoming_peak_dates(
    session: AsyncSession, today: date, *, featured_only: bool = False
) -> list[PeakDate]:
    stmt = select(PeakDate).where(PeakDate.ends_on >= today).order_by(PeakDate.starts_on)
    if featured_only:
        stmt = stmt.where(PeakDate.featured.is_(True))
    return list((await session.scalars(stmt)).all())


async def home(
    session: AsyncSession, settings: Settings, today: date, *, include_demo: bool
) -> TravelHome:
    """The /viajar payload. Demo content is left out unless include_demo (dev, e2e)."""
    stmt = select(Destination).order_by(Destination.position)
    destinations = (await session.scalars(stmt)).all()
    cards = [
        _card(d, include_demo=include_demo, stays_count=0, median_cents=None) for d in destinations
    ]
    with_content = [c for c in cards if c.has_content]
    # Most stays first; ties keep the reference order (sorted is stable).
    trending = sorted(with_content, key=lambda c: -c.stays_count)[:TRENDING_SIZE]
    peaks = await upcoming_peak_dates(session, today, featured_only=True)
    return TravelHome(
        destinations=cards,
        trending=trending,
        peak_dates=[
            PeakDateOut(
                key=p.key,
                name=p.name,
                year=p.year,
                starts_on=p.starts_on,
                ends_on=p.ends_on,
                free_stays_count=None,
            )
            for p in peaks
        ],
        median_min_n=settings.travel_median_min_n,
    )
