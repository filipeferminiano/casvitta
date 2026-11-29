"""Discovery (SUP-2): street matching, agency matching, portal and probe imports, frontier and
platform ranking — on fictitious fixtures; nothing crawls."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings import Settings
from app.core.time import utcnow
from app.domains.market_data.models import MarketStreet
from app.domains.prospecting.models import (
    EnrichmentRecord,
    Prospect,
    ProspectCreciStatus,
    ProspectKind,
    ScrapeRunStatus,
)
from app.domains.supply import inbox
from app.domains.supply.discovery import frontier
from app.domains.supply.discovery.agencies import AgencyIndex, agency_key
from app.domains.supply.discovery.models import PortalStockObservation
from app.domains.supply.importers import IMPORTERS
from app.domains.supply.models import (
    RobotsStatus,
    SupplySource,
    SupplyTarget,
    TargetStatus,
    TargetTransaction,
)
from app.domains.supply.street_match import StreetIndex, canonical
from app.integrations.crawl_inbox.filesystem import FilesystemCrawlInbox
from tests.test_supply_inbox import write_run
from tests.test_supply_targets import Places, make_places

SETTINGS = Settings()


async def _agency(
    session: AsyncSession, name: str, *, creci: str | None = None, hoods: list[str] | None = None
) -> Prospect:
    prospect = Prospect(
        kind=ProspectKind.PJ,
        name=name,
        creci_uf="SP",
        creci_number=creci,
        creci_status=ProspectCreciStatus.UNKNOWN,
        city="São Paulo",
        neighborhoods=hoods or [],
    )
    session.add(prospect)
    await session.flush()
    return prospect


async def _same_name_elsewhere(session: AsyncSession, places: Places) -> MarketStreet:
    """A second "Rua Domingos de Morais" in Moema (long streets cross neighborhoods)."""
    street = MarketStreet(
        city_id=places.city.id,
        neighborhood_id=places.moema.id,
        name_key="R DOMINGOS DE MORAIS",
        name="Rua Domingos de Morais",
        slug="rua-domingos-de-morais",
    )
    session.add(street)
    await session.commit()
    return street


# ------------------------------------------------------------------ street matching


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("R. Domingos de Morais, 1200 - ap 41", "RUA DOMINGOS DE MORAIS"),
        ("Av Dr. Arnaldo", "AVENIDA DOUTOR ARNALDO"),
        ("Alameda  Santos nº 45", "ALAMEDA SANTOS"),
        ("rua são joaquim 300", "RUA SAO JOAQUIM"),
    ],
)
def test_canonical_street_names(raw: str, expected: str) -> None:
    assert canonical(raw) == expected


async def test_street_matching_levels(session: AsyncSession) -> None:
    places = await make_places(session)
    other = await _same_name_elsewhere(session, places)
    index = await StreetIndex.load(session)

    exact = index.match("R. Domingos de Morais, 900", "Vila Mariana")
    assert (exact.street_id, exact.confidence, exact.how) == (places.domingos.id, 1.0, "exact")
    in_moema = index.match("Rua Domingos de Morais", "Moema")
    assert in_moema.street_id == other.id  # same name, the neighborhood decides
    no_type = index.match("Domingos de Morais", "vila mariana")
    assert (no_type.confidence, no_type.how) == (0.9, "no_type")
    typo = index.match("Rua Domingos de Moraes", "Vila Mariana")
    assert typo.street_id == places.domingos.id and typo.how == "similar"
    assert 0.8 < typo.confidence < 0.9
    unique = index.match("Avenida Ibirapuera", None)
    assert (unique.street_id, unique.confidence) == (places.ibirapuera.id, 0.8)
    ambiguous = index.match("Rua Domingos de Morais", None)
    assert (ambiguous.confidence, ambiguous.how) == (0.5, "ambiguous_in_city")
    only_hood = index.match("", "Moema")
    assert (only_hood.street_id, only_hood.how) == (None, "neighborhood_only")


# ------------------------------------------------------------------ agency matching


def test_agency_keys_drop_the_noise() -> None:
    assert agency_key("Imobiliária Cedro Ltda.") == "CEDRO"
    assert agency_key("CEDRO IMÓVEIS - CRECI 12345-J") == "CEDRO"


async def test_agency_matching_by_creci_then_unique_name(session: AsyncSession) -> None:
    cedro = await _agency(session, "Imobiliária Cedro", creci="012345")
    await _agency(session, "Paineira Imóveis")
    await _agency(session, "Paineira Negócios Imobiliários")
    index = await AgencyIndex.load(session)

    assert index.match("Outro nome", "CRECI J-12345").prospect_id == cedro.id
    assert index.match("Cedro Imóveis Ltda", None).how == "name"
    assert index.match("Paineira Imóveis", None).how == "ambiguous"  # two candidates: no merge
    assert index.match("Desconhecida", None).how == "none"


# ------------------------------------------------------------------ imports


def _portal_record(listing: str, **over: Any) -> dict[str, Any]:
    return {
        "portal_listing_id": listing,
        "transaction": "sale",
        "street_raw": "R. Domingos de Morais",
        "neighborhood_raw": "Vila Mariana",
        "price_band": "500-750k",
        "agency_name": "Imobiliária Cedro",
        "agency_creci": "12345-J",
        "agency_profile_url": "https://portal.example/imobiliaria/cedro",
        **over,
    }


async def test_portal_runs_become_internal_observations(
    session: AsyncSession, tmp_path: Path
) -> None:
    places = await make_places(session)
    cedro = await _agency(session, "Imobiliária Cedro", creci="12345")
    box = FilesystemCrawlInbox(tmp_path)
    records = [_portal_record(f"Z{i}") for i in range(3)] + [
        _portal_record("Z3", agency_name="Sem Ficha", agency_creci=None),
        _portal_record("Z4", transaction="lease"),  # unknown transaction: skipped
    ]
    name = write_run(tmp_path, records, source="portal_zap")
    manifest = json.loads((tmp_path / name / "manifest.json").read_text())
    manifest["kind"] = "discovery"
    (tmp_path / name / "manifest.json").write_text(json.dumps(manifest))

    [result] = await inbox.import_ready(session, box, IMPORTERS, SETTINGS)

    assert result.status is ScrapeRunStatus.OK, result.reason
    rows = {o.portal_listing_id: o for o in await session.scalars(select(PortalStockObservation))}
    assert set(rows) == {"Z0", "Z1", "Z2", "Z3"}
    z0 = rows["Z0"]
    assert (z0.street_id, z0.match_confidence) == (places.domingos.id, 1.0)
    assert (z0.agency_prospect_id, z0.agency_match) == (cedro.id, "creci")
    assert rows["Z3"].agency_prospect_id is None and rows["Z3"].agency_match == "none"

    # Seen again in a later run: updated, not duplicated.
    again = write_run(tmp_path, [_portal_record("Z0", price_band="750k-1M")], source="portal_zap")
    await inbox.import_run(session, box, again, IMPORTERS, SETTINGS)
    await session.refresh(z0)
    assert z0.price_band == "750k-1M"
    assert len((await session.scalars(select(PortalStockObservation))).all()) == 4


async def test_probe_runs_fill_supply_sources(session: AsyncSession, tmp_path: Path) -> None:
    cedro = await _agency(session, "Imobiliária Cedro")
    box = FilesystemCrawlInbox(tmp_path)
    records = [
        {
            "domain": "https://www.imobcedro.com.br/",
            "prospect_id": str(cedro.id),
            "status": "ok",
            "platform": "sitebuilder-exemplo.com.br",
            "signals": {"generator": None, "asset_hosts": {"sitebuilder-exemplo.com.br": 3}},
            "has_json_ld": True,
            "sitemap_urls": ["https://imobcedro.com.br/sitemap.xml"],
        },
        {"domain": "fechada.com.br", "status": "robots_disallowed"},
        {"domain": "bloqueia.com.br", "status": "blocked"},
    ]
    write_run(tmp_path, records, source="agency_site_probe")

    [result] = await inbox.import_ready(session, box, IMPORTERS, SETTINGS)

    assert result.status is ScrapeRunStatus.OK, result.reason
    sources = {s.domain: s for s in await session.scalars(select(SupplySource))}
    cedro_site = sources["imobcedro.com.br"]
    assert cedro_site.agency_prospect_id == cedro.id
    assert cedro_site.detected_platform == "sitebuilder-exemplo.com.br"
    assert cedro_site.platform_signals["has_json_ld"] is True
    assert cedro_site.sitemap_urls == ["https://imobcedro.com.br/sitemap.xml"]
    assert sources["fechada.com.br"].robots_status is RobotsStatus.DISALLOWED
    assert sources["bloqueia.com.br"].robots_status is RobotsStatus.BLOCKED


# ------------------------------------------------------------------ frontier and ranking


async def _target(
    session: AsyncSession, street: MarketStreet, priority: float, **over: Any
) -> None:
    session.add(
        SupplyTarget(
            street_id=street.id,
            transaction=over.pop("transaction", TargetTransaction.BOTH),
            status=over.pop("status", TargetStatus.ACTIVE),
            reason="teste",
            impressions_28d=int(priority),
            clicks_28d=0,
            client_live=0,
            indexed_live=0,
            priority=priority,
            priority_components={},
        )
    )
    await session.commit()


def _observation(street: MarketStreet, agency: Prospect, listing: str) -> PortalStockObservation:
    now = utcnow()
    return PortalStockObservation(
        portal="zap",
        portal_listing_id=listing,
        transaction="sale",
        street_id=street.id,
        neighborhood_id=street.neighborhood_id,
        match_confidence=1.0,
        agency_prospect_id=agency.id,
        agency_match="creci",
        first_seen_at=now,
        last_seen_at=now,
    )


async def test_frontiers_and_platform_ranking(session: AsyncSession, tmp_path: Path) -> None:
    places = await make_places(session)
    await _target(session, places.domingos, 500.0)
    await _target(session, places.ibirapuera, 900.0, status=TargetStatus.PAUSED)
    big = await _agency(session, "Grande Imóveis")
    small = await _agency(session, "Pequena Imóveis", hoods=["Vila Mariana"])
    far = await _agency(session, "Longe Imóveis", hoods=["Pirituba"])
    for prospect, domain in (
        (big, "grande.com.br"),
        (small, "pequena.com.br"),
        (far, "longe.com.br"),
    ):
        session.add(
            EnrichmentRecord(
                prospect_id=prospect.id,
                source="google_maps",
                field="website",
                value=domain,
                confidence=0.9,
                collected_at=utcnow(),
            )
        )
    session.add_all(_observation(places.domingos, big, f"B{i}") for i in range(4))
    session.add(_observation(places.domingos, small, "S1"))
    await session.commit()

    streets = await frontier.target_streets(session)
    assert [s["street_slug"] for s in streets] == ["rua-domingos-de-morais"]  # paused left out
    assert streets[0]["neighborhood_name"] == "Vila Mariana"

    probe = await frontier.probe_list(session, SETTINGS)
    assert [r["domain"] for r in probe] == ["grande.com.br", "pequena.com.br"]  # Pirituba: none
    assert probe[0]["est_listings"] == 4 and probe[0]["priority"] == 2000.0
    path = frontier.write_frontier(Settings(crawl_outbox_dir=str(tmp_path)), "probe", probe)
    assert path.parent.name == "frontier" and len(path.read_text().splitlines()) == 2

    session.add_all(
        [
            SupplySource(
                domain="grande.com.br",
                agency_prospect_id=big.id,
                detected_platform="builder-a.com",
                platform_signals={},
                sitemap_urls=[],
                robots_status=RobotsStatus.ALLOWED,
                enabled=True,
                robots_checked_at=utcnow(),
            ),
            SupplySource(
                domain="pequena.com.br",
                agency_prospect_id=small.id,
                detected_platform="builder-b.com",
                platform_signals={},
                sitemap_urls=[],
                robots_status=RobotsStatus.ALLOWED,
                enabled=True,
                robots_checked_at=utcnow() - timedelta(days=40),
            ),
        ]
    )
    await session.commit()
    ranking = await frontier.platform_ranking(session, SETTINGS)
    assert [(r.platform, r.est_listings, r.build_parser) for r in ranking] == [
        ("builder-a.com", 4, True),  # 80 %: reaches the 70 % goal alone
        ("builder-b.com", 1, False),
    ]
    # Probed 40 days ago: due again; probed today: skipped.
    again = await frontier.probe_list(session, SETTINGS)
    assert [r["domain"] for r in again] == ["pequena.com.br"]


# ------------------------------------------------------------------ BO35 staff API

from collections.abc import AsyncIterator  # noqa: E402

from httpx import AsyncClient  # noqa: E402

from app.domains.accounts.models import AuditLog  # noqa: E402
from app.domains.staff.models import StaffRole  # noqa: E402
from app.integrations.registry import Integrations  # noqa: E402
from tests.staff_helpers import make_client, signed_in_as, staff_settings  # noqa: E402
from tests.test_supply_targets import MODULES  # noqa: E402

BASE = "/v1/staff/supply"


@pytest.fixture
async def api(make_session, integrations: Integrations) -> AsyncIterator[AsyncClient]:  # type: ignore[no-untyped-def]
    async with make_client(
        make_session, integrations, staff_settings(backoffice_modules=MODULES)
    ) as client:
        yield client


async def test_bo35_sources_runs_budget_and_switch(
    api: AsyncClient, integrations: Integrations, session: AsyncSession, tmp_path: Path
) -> None:
    places = await make_places(session)
    cedro = await _agency(session, "Imobiliária Cedro", creci="12345")
    session.add_all(_observation(places.domingos, cedro, f"C{i}") for i in range(3))
    await session.commit()
    box = FilesystemCrawlInbox(tmp_path)
    probe = [
        {
            "domain": "imobcedro.com.br",
            "prospect_id": str(cedro.id),
            "status": "ok",
            "platform": "builder-a.com",
            "signals": {"generator": None, "asset_hosts": {"builder-a.com": 4}},
            "has_json_ld": True,
            "sitemap_urls": ["https://imobcedro.com.br/sitemap.xml"],
        },
        {"domain": "fechada.com.br", "status": "robots_disallowed"},
    ]
    write_run(tmp_path, probe, source="agency_site_probe")
    await inbox.import_ready(session, box, IMPORTERS, SETTINGS)

    await signed_in_as(api, integrations, session, StaffRole.OPERATIONS)
    page = (await api.get(f"{BASE}/sources")).json()
    by_domain = {s["domain"]: s for s in page["items"]}
    cedro_row = by_domain["imobcedro.com.br"]
    assert cedro_row["agency_name"] == "Imobiliária Cedro"
    assert (cedro_row["platform"], cedro_row["has_json_ld"], cedro_row["sitemaps"]) == (
        "builder-a.com",
        True,
        1,
    )
    assert cedro_row["portal_listings"] == 3
    assert page["statuses"]["robots"] == 1 and page["statuses"]["all"] == 2
    assert {"platform": "builder-a.com", "sources": 1} in page["platforms"]
    only_robots = (await api.get(f"{BASE}/sources", params={"status": "robots"})).json()
    assert [s["domain"] for s in only_robots["items"]] == ["fechada.com.br"]
    found = (await api.get(f"{BASE}/sources", params={"q": "cedro"})).json()
    assert [s["domain"] for s in found["items"]] == ["imobcedro.com.br"]

    detail = (await api.get(f"{BASE}/sources/{cedro_row['id']}")).json()
    assert detail["portal_streets"] == [
        {
            "street_name": "Rua Domingos de Morais",
            "neighborhood_name": "Vila Mariana",
            "listings": 3,
        }
    ]
    assert detail["signals"]["asset_hosts"] == {"builder-a.com": 4}

    runs = (await api.get(f"{BASE}/runs")).json()
    assert runs[0]["source"] == "agency_site_probe" and runs[0]["status"] == "ok"
    assert runs[0]["pages_fetched"] == 2
    budget = (await api.get(f"{BASE}/budget")).json()
    assert budget["daily_cap"] == SETTINGS.crawl_pages_per_day
    assert budget["recheck_reserved"] == int(SETTINGS.crawl_pages_per_day * 0.4)

    # Kill switch: Admin only, with a reason, audited.
    denied = await api.patch(
        f"{BASE}/sources/{cedro_row['id']}", json={"enabled": False, "reason": "pedido"}
    )
    assert denied.status_code == 403
    await signed_in_as(api, integrations, session, StaffRole.ADMIN)
    off = await api.patch(
        f"{BASE}/sources/{cedro_row['id']}",
        json={"enabled": False, "reason": "imobiliária pediu para não coletar"},
    )
    assert off.json() == {"id": cedro_row["id"], "enabled": False}
    after = (await api.get(f"{BASE}/sources", params={"status": "off"})).json()
    assert after["items"][0]["disabled_reason"] == "imobiliária pediu para não coletar"
    actions = set(await session.scalars(select(AuditLog.action)))
    assert "supply.source_switched" in actions
    assert (await api.get(f"{BASE}/platforms")).status_code == 200
