"""Casvitta Viagens TR-A: reference data, demo content, the /viajar payload and its launch flag."""

from __future__ import annotations

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings import get_settings
from app.domains.travel import service
from app.domains.travel.demo import DEMO_CONTENT, seed_travel_demo
from app.domains.travel.models import Destination, DestinationRegion, PeakDate
from app.domains.travel.reference import DESTINATIONS, PEAK_DATES, sync_reference
from app.integrations.registry import Integrations
from tests.staff_helpers import make_client, staff_settings

HOME_API = "/v1/public/travel/home"
TODAY = date(2026, 11, 28)


async def test_sync_reference_is_idempotent_and_keeps_curated_content(
    session: AsyncSession,
) -> None:
    assert await sync_reference(session) == (len(DESTINATIONS), len(PEAK_DATES))
    gramado = await session.scalar(select(Destination).where(Destination.slug == "gramado"))
    assert gramado is not None
    gramado.access = {"airports": [], "bus": None}
    gramado.name = "Renamed"

    assert await sync_reference(session) == (0, 0)
    assert await session.scalar(select(func.count()).select_from(Destination)) == len(DESTINATIONS)
    await session.refresh(gramado)
    assert gramado.name == "Gramado"  # reference fields follow the code
    assert gramado.access == {"airports": [], "bus": None}  # curated content is never touched


async def test_peak_dates_are_valid_windows() -> None:
    keys = {(p.key, p.year) for p in PEAK_DATES}
    assert len(keys) == len(PEAK_DATES)
    for peak in PEAK_DATES:
        assert peak.starts_on <= peak.ends_on
        assert peak.key == peak.key.lower() and " " not in peak.key  # URL slug
    # The four on the /viajar table, in the board's order.
    assert [p.key for p in PEAK_DATES if p.featured] == [
        "reveillon",
        "carnaval",
        "semana-santa",
        "ferias-de-julho",
    ]


async def test_demo_content_is_flagged(session: AsyncSession) -> None:
    await seed_travel_demo(session)
    await seed_travel_demo(session)  # idempotent: regions replaced, not duplicated
    demo = (await session.scalars(select(Destination).where(Destination.is_demo))).all()
    assert {(d.state, d.slug) for d in demo} == set(DEMO_CONTENT)
    regions = (await session.scalars(select(DestinationRegion))).all()
    assert regions and all(r.is_demo for r in regions)
    assert len(regions) == sum(len(c["regions"]) for c in DEMO_CONTENT.values())


async def test_home_hides_demo_content_unless_asked(session: AsyncSession) -> None:
    await seed_travel_demo(session)
    settings = get_settings()

    with_demo = await service.home(session, settings, TODAY, include_demo=True)
    # Most stays first (Gramado 12, Ubatuba 11, Florianópolis 4, Porto de Galinhas 3).
    assert [c.slug for c in with_demo.trending] == [
        "gramado",
        "ubatuba",
        "florianopolis",
        "porto-de-galinhas",
    ]
    assert all(c.is_demo for c in with_demo.trending)
    assert len(with_demo.destinations) == len(DESTINATIONS)

    without = await service.home(session, settings, TODAY, include_demo=False)
    assert without.trending == []  # no curated real content yet
    assert len(without.destinations) == len(DESTINATIONS)  # geography always shows
    assert not any(c.is_demo or c.has_content for c in without.destinations)
    # Demo stays never count without the demo.
    assert all(c.stays_count == 0 and c.nightly_median_cents is None for c in without.destinations)


async def test_home_lists_upcoming_featured_peak_dates(session: AsyncSession) -> None:
    await sync_reference(session)
    settings = get_settings()
    peaks = (await service.home(session, settings, TODAY, include_demo=False)).peak_dates
    assert [p.key for p in peaks] == ["reveillon", "carnaval", "semana-santa", "ferias-de-julho"]
    assert all(p.free_stays_count is None for p in peaks)

    later = await service.home(session, settings, date(2027, 3, 1), include_demo=False)
    assert [p.key for p in later.peak_dates] == ["semana-santa", "ferias-de-julho"]
    assert await session.scalar(select(func.count()).select_from(PeakDate)) == len(PEAK_DATES)


async def test_public_endpoint_is_off_until_launch(
    make_session,  # type: ignore[no-untyped-def]
    integrations: Integrations,
    session: AsyncSession,
) -> None:
    await seed_travel_demo(session)
    await session.commit()
    async with make_client(make_session, integrations, staff_settings()) as api:
        assert (await api.get(HOME_API)).status_code == 404

    on = staff_settings(travel_public=True, travel_include_demo=True)
    async with make_client(make_session, integrations, on) as api:
        response = await api.get(HOME_API)
        assert response.status_code == 200
        body = response.json()
        assert body["median_min_n"] == on.travel_median_min_n
        assert body["trending"][0]["slug"] == "gramado"
        assert body["trending"][0]["state"] == "RS"
