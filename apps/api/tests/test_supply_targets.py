"""Search Console demand → supply targets (SUP-1), on fictitious fixtures; nothing calls Google."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import date, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.settings import Settings
from app.domains.accounts.models import AuditLog
from app.domains.listings.models import Channel
from app.domains.market_data.models import (
    MarketBuilding,
    MarketCity,
    MarketNeighborhood,
    MarketSlugRedirect,
    MarketStreet,
    SlugEntity,
)
from app.domains.properties import service as properties
from app.domains.staff.audit import Actor
from app.domains.staff.models import StaffRole
from app.domains.supply import demand, priority, targets
from app.domains.supply.models import (
    DemandSource,
    SeoPageDemand,
    SupplyTarget,
    TargetStatus,
    TargetTransaction,
)
from app.domains.supply.pages import MarketStreetResolver, PageRef, parse_page
from app.integrations.registry import Integrations
from app.integrations.search_console.fake import FakeSearchConsole
from tests.staff_helpers import add_broker, add_staff, make_client, signed_in_as, staff_settings
from tests.test_properties import bound, ready_property

TODAY = date(2026, 11, 29)
SETTINGS = Settings(target_min_impressions_28d=300)  # the tests below were written at 300
BASE = "/v1/staff/supply"
MODULES = ["overview", "creci", "captures", "accounts", "team", "supply"]


@dataclass
class Places:
    city: MarketCity
    vila_mariana: MarketNeighborhood
    domingos: MarketStreet
    moema: MarketNeighborhood
    ibirapuera: MarketStreet


async def make_places(session: AsyncSession) -> Places:
    city = MarketCity(slug="sao-paulo", name="São Paulo", uf="SP")
    session.add(city)
    await session.flush()
    vm = MarketNeighborhood(city_id=city.id, slug="vila-mariana", name="Vila Mariana")
    moema = MarketNeighborhood(city_id=city.id, slug="moema", name="Moema")
    session.add_all([vm, moema])
    await session.flush()
    domingos = MarketStreet(
        city_id=city.id,
        neighborhood_id=vm.id,
        name_key="R DOMINGOS DE MORAIS",
        name="Rua Domingos de Morais",
        slug="rua-domingos-de-morais",
    )
    ibirapuera = MarketStreet(
        city_id=city.id,
        neighborhood_id=moema.id,
        name_key="AV IBIRAPUERA",
        name="Avenida Ibirapuera",
        slug="avenida-ibirapuera",
    )
    session.add_all([domingos, ibirapuera])
    await session.flush()
    session.add(
        MarketSlugRedirect(
            city_id=city.id,
            entity_type=SlugEntity.STREET,
            entity_id=domingos.id,
            parent_id=vm.id,
            old_slug="r-domingos-de-morais",
        )
    )
    await session.commit()
    return Places(city, vm, domingos, moema, ibirapuera)


# ------------------------------------------------------------------ pages and resolver


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (
            "https://casvitta.com.br/imoveis/venda/sao-paulo/vila-mariana/rua-domingos-de-morais/",
            PageRef(
                "street",
                TargetTransaction.SALE,
                "sao-paulo",
                "vila-mariana",
                "rua-domingos-de-morais",
            ),
        ),
        (
            "/imoveis/aluguel/sao-paulo/moema/avenida-ibirapuera?ordem=preco",
            PageRef("street", TargetTransaction.RENT, "sao-paulo", "moema", "avenida-ibirapuera"),
        ),
        (
            "/rua/sao-paulo/vila-mariana/rua-domingos-de-morais",
            PageRef(
                "street",
                TargetTransaction.BOTH,
                "sao-paulo",
                "vila-mariana",
                "rua-domingos-de-morais",
            ),
        ),
        (
            "/imoveis/venda/sao-paulo/vila-mariana",
            PageRef("neighborhood", TargetTransaction.SALE, "sao-paulo", "vila-mariana"),
        ),
        (
            "/preco-m2/sao-paulo/vila-mariana",
            PageRef("neighborhood", TargetTransaction.BOTH, "sao-paulo", "vila-mariana"),
        ),
        ("/imoveis/permuta/sao-paulo/vila-mariana/rua-x", None),
        ("/imovel/apartamento-cv-1", None),
        ("/", None),
    ],
)
def test_our_page_urls_resolve_to_a_place(url: str, expected: PageRef | None) -> None:
    assert parse_page(url) == expected


async def test_resolver_follows_old_slugs_and_ignores_unknown_places(session: AsyncSession) -> None:
    places = await make_places(session)
    resolver = await MarketStreetResolver.load(session)

    current = parse_page("/rua/sao-paulo/vila-mariana/rua-domingos-de-morais")
    old = parse_page("/rua/sao-paulo/vila-mariana/r-domingos-de-morais")
    wrong_hood = parse_page("/rua/sao-paulo/moema/rua-domingos-de-morais")
    unknown_city = parse_page("/rua/rio-de-janeiro/vila-mariana/rua-domingos-de-morais")
    assert current and old and wrong_hood and unknown_city

    assert resolver.street_id(current) == places.domingos.id
    assert resolver.street_id(old) == places.domingos.id
    assert resolver.street_id(wrong_hood) is None
    assert resolver.street_id(unknown_city) is None


# ------------------------------------------------------------------ priority


def test_position_weight_bands() -> None:
    config = priority.load_config()
    weights = [priority.position_weight(p, config) for p in (1, 3, 3.5, 10, 15, 40, 41)]
    assert weights == [0.7, 0.7, 1.0, 1.0, 0.8, 0.4, 0.1]
    assert priority.position_weight(None, config) == 1.0


def test_gap_has_a_floor_so_full_streets_still_get_refreshes() -> None:
    config = priority.load_config()
    assert priority.gap(0, 12, config) == 1.0
    assert priority.gap(6, 12, config) == 0.5
    assert priority.gap(12, 12, config) == 0.1
    assert priority.gap(30, 12, config) == 0.1


def test_street_priority_multiplies_its_components() -> None:
    config = priority.load_config()
    value, components = priority.street_priority(1_000, 6.0, 3, 12, config)
    assert value == 1_000 * 1.0 * 0.75
    assert components["position_weight"] == 1.0
    assert components["gap"] == 0.75
    assert components["config_version"] == 1


def test_agency_priority_weights_streets_by_listings_and_crawlability() -> None:
    config = priority.load_config()
    streets = [(750.0, 4), (100.0, 2)]
    assert priority.agency_priority(streets, "platform_parser", config) == 3_200.0
    assert priority.agency_priority(streets, "json_ld", config) == 2_560.0
    assert priority.agency_priority(streets, "llm_only", config) == 1_600.0
    assert priority.agency_priority(streets, "blocked", config) == 0.0


# ------------------------------------------------------------------ demand


async def _api_rows(session: AsyncSession, *, queries: bool) -> int:
    kind = SeoPageDemand.query != "" if queries else SeoPageDemand.query == ""
    return (
        await session.scalar(
            select(func.count())
            .select_from(SeoPageDemand)
            .where(SeoPageDemand.source == DemandSource.API, kind)
        )
        or 0
    )


async def test_first_sync_backfills_then_daily_syncs_replace_three_days(
    session: AsyncSession,
) -> None:
    gsc = FakeSearchConsole()
    first = await demand.sync(session, gsc, SETTINGS, today=TODAY)

    assert first.backfill is True
    assert first.end == TODAY - timedelta(days=3)
    assert first.start == date(2025, 7, 1)  # 16 months back, from the first of the month
    days = (first.end - first.start).days + 1
    assert await _api_rows(session, queries=False) == days * 6
    assert await _api_rows(session, queries=True) == 28  # one page has a query, 28 days

    second = await demand.sync(session, gsc, SETTINGS, today=TODAY + timedelta(days=1))
    assert second.backfill is False
    assert (second.start, second.end) == (TODAY - timedelta(days=4), TODAY - timedelta(days=2))
    assert await _api_rows(session, queries=False) == (days + 1) * 6  # one new day, no duplicates


async def test_query_rows_are_kept_only_for_the_retention_period(session: AsyncSession) -> None:
    gsc = FakeSearchConsole()
    short = Settings(seo_query_demand_retention_days=10)
    await demand.sync(session, gsc, short, today=TODAY)
    oldest = await session.scalar(
        select(func.min(SeoPageDemand.day)).where(SeoPageDemand.query != "")
    )
    assert oldest == TODAY - timedelta(days=3) - timedelta(days=10)


@pytest.mark.parametrize(
    "csv_text",
    [
        "Top pages,Clicks,Impressions,CTR,Position\n"
        "https://casvitta.com.br/rua/sao-paulo/vila-mariana/rua-domingos-de-morais,12,"
        '"1,234",0.97%,6.3\n',
        "Principais páginas;Cliques;Impressões;CTR;Posição\n"
        "https://casvitta.com.br/rua/sao-paulo/vila-mariana/rua-domingos-de-morais;12;"
        "1.234;0,97%;6,3\n",
    ],
)
def test_the_pages_export_parses_in_both_locales(csv_text: str) -> None:
    rows = demand.parse_pages_csv(csv_text.encode())
    [(url, clicks, impressions, ctr, position)] = rows
    assert url.endswith("/rua-domingos-de-morais")
    assert (clicks, impressions) == (12, 1234)
    assert ctr == pytest.approx(0.0097)
    assert position == pytest.approx(6.3)


def test_a_file_that_is_not_the_pages_export_is_refused() -> None:
    with pytest.raises(AppError) as exc:
        demand.parse_pages_csv(b"nome,telefone\nAna,11999999999\n")
    assert exc.value.code == "supply_demand_csv_invalid"


# ------------------------------------------------------------------ targets


async def _targets(
    session: AsyncSession,
) -> dict[tuple[uuid.UUID, TargetTransaction], SupplyTarget]:
    return {(t.street_id, t.transaction): t for t in await session.scalars(select(SupplyTarget))}


async def test_streets_above_the_threshold_become_targets(session: AsyncSession) -> None:
    places = await make_places(session)
    await demand.sync(session, FakeSearchConsole(), SETTINGS, today=TODAY)

    result = await targets.recompute(session, SETTINGS)

    found = await _targets(session)
    sale = found[(places.domingos.id, TargetTransaction.SALE)]
    both = found[(places.domingos.id, TargetTransaction.BOTH)]
    # Fixture: 40/day on the sale page, 12/day on the street hub; 5/day rent, 3/day Moema.
    assert (sale.impressions_28d, sale.clicks_28d, sale.avg_position) == (1_120, 56, 6.2)
    assert both.impressions_28d == 336
    assert (places.domingos.id, TargetTransaction.RENT) not in found
    assert (places.ibirapuera.id, TargetTransaction.SALE) not in found
    assert sale.status is TargetStatus.ACTIVE
    assert sale.priority == 1_120 * 1.0 * 1.0  # position 6.2 → 1.0, no listings → gap 1
    assert sale.priority_components["window_end"] == (TODAY - timedelta(days=3)).isoformat()
    assert result.created == 2 and result.unresolved_pages == 0


async def test_manual_and_paused_targets_keep_their_status_and_active_ones_drop(
    session: AsyncSession,
) -> None:
    places = await make_places(session)
    await demand.sync(session, FakeSearchConsole(), SETTINGS, today=TODAY)
    await targets.recompute(session, SETTINGS)
    found = await _targets(session)
    found[(places.domingos.id, TargetTransaction.BOTH)].status = TargetStatus.PAUSED
    session.add(
        SupplyTarget(
            street_id=places.ibirapuera.id,
            transaction=TargetTransaction.RENT,
            status=TargetStatus.MANUAL,
            reason="pedido do comercial",
        )
    )
    await session.commit()

    higher = Settings(target_min_impressions_28d=5_000)
    result = await targets.recompute(session, higher)

    found = await _targets(session)
    assert (places.domingos.id, TargetTransaction.SALE) not in found  # active, now below
    assert found[(places.domingos.id, TargetTransaction.BOTH)].status is TargetStatus.PAUSED
    manual = found[(places.ibirapuera.id, TargetTransaction.RENT)]
    assert manual.status is TargetStatus.MANUAL
    assert manual.priority == 5_000 * 1.0 * 1.0  # ranks like a street at the threshold
    assert result.dropped == 1


async def test_the_csv_export_fills_in_when_the_api_has_no_rows(session: AsyncSession) -> None:
    places = await make_places(session)
    csv_text = (
        "Top pages,Clicks,Impressions,CTR,Position\n"
        "https://casvitta.com.br/imoveis/aluguel/sao-paulo/moema/avenida-ibirapuera,9,450,2%,12\n"
    )
    staff = await signed_actor(session)
    await demand.import_pages_csv(session, staff, csv_text.encode(), period_end=TODAY)

    await targets.recompute(session, SETTINGS)

    found = await _targets(session)
    rent = found[(places.ibirapuera.id, TargetTransaction.RENT)]
    assert (rent.impressions_28d, rent.avg_position) == (450, 12.0)
    assert rent.priority == 450 * 0.8 * 1.0


async def test_live_client_listings_count_on_their_street(make_session) -> None:  # type: ignore[no-untyped-def]
    async with make_session() as setup:
        places = await make_places(setup)
        broker = await add_broker(setup, "Ana Ribeiro", verified=True)
    s = await bound(make_session, broker)
    shown = await ready_property(s, show_street=True)
    hidden = await ready_property(s)  # street not public: never counted on a street
    for prop in (shown, hidden):
        await properties.publish(s, prop.id, Channel.MARKETPLACE)
    await s.commit()
    await s.close()

    async with make_session() as public:
        resolver = await MarketStreetResolver.load(public)
        counts = await targets.client_live_counts(public, resolver)
    assert counts == {
        (places.domingos.id, TargetTransaction.SALE): 1,
        (places.domingos.id, TargetTransaction.BOTH): 1,
    }


async def signed_actor(session: AsyncSession) -> Actor:

    staff = await add_staff(
        session, f"ops{uuid.uuid4().hex[:6]}@casvitta.com.br", StaffRole.OPERATIONS
    )
    return Actor.staff(staff.id, staff.name, frozenset(), None)


# ------------------------------------------------------------------ staff API (BO32)


@pytest.fixture
async def api(make_session, integrations: Integrations) -> AsyncIterator[AsyncClient]:  # type: ignore[no-untyped-def]
    async with make_client(
        make_session, integrations, staff_settings(backoffice_modules=MODULES)
    ) as client:
        yield client


@pytest.mark.parametrize(
    ("role", "can_view", "can_manage"),
    [
        (StaffRole.ADMIN, True, True),
        (StaffRole.OPERATIONS, True, True),
        (StaffRole.COMMERCIAL, True, True),
        (StaffRole.READ_ONLY, True, False),
        (StaffRole.FINANCE, False, False),
    ],
)
async def test_permissions_per_role(  # noqa: PLR0917
    api: AsyncClient,
    integrations: Integrations,
    session: AsyncSession,
    role: StaffRole,
    can_view: bool,
    can_manage: bool,
) -> None:
    places = await make_places(session)
    await signed_in_as(api, integrations, session, role)

    listed = await api.get(f"{BASE}/targets")
    added = await api.post(
        f"{BASE}/targets",
        json={"street_id": str(places.ibirapuera.id), "transaction": "sale", "reason": "teste"},
    )

    assert listed.status_code == (200 if can_view else 403)
    assert added.status_code == (201 if can_manage else 403)


async def test_staff_add_pause_and_import_with_audit(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    places = await make_places(session)
    await signed_in_as(api, integrations, session, StaffRole.OPERATIONS)

    added = await api.post(
        f"{BASE}/targets",
        json={
            "street_id": str(places.ibirapuera.id),
            "transaction": "sale",
            "reason": "imobiliária parceira pediu",
        },
    )
    assert added.status_code == 201, added.text
    target_id = added.json()["id"]
    paused = await api.patch(
        f"{BASE}/targets/{target_id}", json={"status": "paused", "reason": "rua sem estoque"}
    )
    assert paused.json()["status"] == "paused"

    csv_text = (
        "Top pages,Clicks,Impressions,CTR,Position\n"
        "https://casvitta.com.br/imoveis/venda/sao-paulo/vila-mariana/rua-domingos-de-morais,"
        "30,900,3.3%,4.1\n"
    )
    imported = await api.post(
        f"{BASE}/demand/csv",
        files={"file": ("pages.csv", csv_text.encode(), "text/csv")},
        data={"period_end": "2026-11-28"},
    )
    assert imported.status_code == 201, imported.text
    assert imported.json()["rows"] == 1

    page = (await api.get(f"{BASE}/targets")).json()
    by_street = {(i["street_slug"], i["transaction"]): i for i in page["items"]}
    sale = by_street[("rua-domingos-de-morais", "sale")]
    assert sale["status"] == "active" and sale["gap"] is True
    assert by_street[("avenida-ibirapuera", "sale")]["status"] == "paused"
    assert page["items"][0]["street_slug"] == "rua-domingos-de-morais"  # highest priority first
    assert page["items"][-1]["status"] == "paused"  # paused last, whatever their priority
    assert page["listings_per_street"] == 12

    history = (await api.get(f"{BASE}/targets/{target_id}/history")).json()
    assert [(h["after"], h["reason"]) for h in history] == [
        ("paused", "rua sem estoque"),
        ("manual", "imobiliária parceira pediu"),
    ]
    assert history[0]["actor_name"] and history[0]["before"] == "manual"

    actions = set(await session.scalars(select(AuditLog.action).where(AuditLog.entity.like("s%"))))
    assert {
        "supply.target_added",
        "supply.target_status_changed",
        "supply.demand_csv_imported",
    } <= actions


async def test_a_wrong_file_gets_a_message_that_says_how_to_fix_it(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    await signed_in_as(api, integrations, session, StaffRole.OPERATIONS)
    r = await api.post(
        f"{BASE}/demand/csv", files={"file": ("x.csv", b"nome,telefone\nAna,1\n", "text/csv")}
    )
    assert r.status_code == 422
    assert "Exporte" in r.text


async def test_the_module_is_off_unless_enabled(
    make_session,
    integrations: Integrations,
    session: AsyncSession,  # type: ignore[no-untyped-def]
) -> None:
    off = staff_settings(backoffice_modules=[m for m in MODULES if m != "supply"])
    async with make_client(make_session, integrations, off) as client:
        await signed_in_as(client, integrations, session, StaffRole.ADMIN)
        assert (await client.get(f"{BASE}/targets")).status_code == 404


async def test_by_default_any_street_with_demand_is_a_target(session: AsyncSession) -> None:
    places = await make_places(session)
    defaults = Settings()
    assert defaults.target_min_impressions_28d == 1
    await demand.sync(session, FakeSearchConsole(), defaults, today=TODAY)

    await targets.recompute(session, defaults)

    found = await _targets(session)
    # 5/day for rent and 3/day on Avenida Ibirapuera: below 300, now targets too.
    assert found[(places.domingos.id, TargetTransaction.RENT)].impressions_28d == 140
    moema = found[(places.ibirapuera.id, TargetTransaction.SALE)]
    assert moema.status is TargetStatus.ACTIVE
    assert moema.reason == "84 impressões em 28 dias"
    assert targets.demand_reason(1, 1) == "1 impressão em 28 dias"
    assert targets.demand_reason(1_120, 300) == "1.120 impressões em 28 dias (mínimo 300)"


async def test_a_newer_csv_is_used_even_when_older_api_rows_exist(session: AsyncSession) -> None:
    places = await make_places(session)
    await demand.sync(session, FakeSearchConsole(), SETTINGS, today=TODAY)  # API rows to 26/11
    csv_text = (
        "Top pages,Clicks,Impressions,CTR,Position\n"
        "https://casvitta.com.br/rua/sao-paulo/moema/avenida-ibirapuera,4,77,5.2%,9\n"
    )
    staff = await signed_actor(session)
    await demand.import_pages_csv(session, staff, csv_text.encode(), period_end=TODAY)

    await targets.recompute(session, Settings())

    found = await _targets(session)
    both = found[(places.ibirapuera.id, TargetTransaction.BOTH)]
    assert both.impressions_28d == 77
    assert both.priority_components["window_end"] == TODAY.isoformat()


def test_production_never_syncs_the_fixture() -> None:
    assert demand.should_sync(Settings(app_env="development")) is True
    # model_construct: production settings would demand every production secret.
    prod = Settings.model_construct(app_env="production", gsc_enabled=False)
    assert demand.should_sync(prod) is False
    prod_on = Settings.model_construct(app_env="production", gsc_enabled=True)
    assert demand.should_sync(prod_on) is True


async def _building(session: AsyncSession, places: Places) -> MarketBuilding:
    building = MarketBuilding(
        city_id=places.city.id,
        neighborhood_id=places.vila_mariana.id,
        street_id=places.domingos.id,
        building_key="0001|R DOMINGOS DE MORAIS|1200",
        street_number=1200,
        name="Edifício na Rua Domingos de Morais, 1200",
        slug="edificio-na-rua-domingos-de-morais-1200",
    )
    session.add(building)
    await session.flush()
    session.add(
        MarketSlugRedirect(
            city_id=places.city.id,
            entity_type=SlugEntity.BUILDING,
            entity_id=building.id,
            parent_id=places.vila_mariana.id,
            old_slug="edificio-domingos-1200",
        )
    )
    await session.commit()
    return building


async def test_building_pages_count_for_their_street(session: AsyncSession) -> None:
    places = await make_places(session)
    await _building(session, places)
    page = "/condominio/sao-paulo/vila-mariana/edificio-na-rua-domingos-de-morais-1200"
    old = "/condominio/sao-paulo/vila-mariana/edificio-domingos-1200"
    refs = [parse_page(page), parse_page(old)]
    assert refs[0] == PageRef(
        "building",
        TargetTransaction.BOTH,
        "sao-paulo",
        "vila-mariana",
        building="edificio-na-rua-domingos-de-morais-1200",
    )
    resolver = await MarketStreetResolver.load(session, [r for r in refs if r])
    assert [resolver.street_id(r) for r in refs if r] == [places.domingos.id] * 2

    csv_text = (
        "Top pages,Clicks,Impressions,CTR,Position\n"
        f"https://casvitta.com.br{page},2,40,5%,12\n"
        "https://casvitta.com.br/rua/sao-paulo/vila-mariana/rua-domingos-de-morais,1,10,10%,7\n"
    )
    staff = await signed_actor(session)
    await demand.import_pages_csv(session, staff, csv_text.encode(), period_end=TODAY)

    await targets.recompute(session, Settings())

    both = (await _targets(session))[(places.domingos.id, TargetTransaction.BOTH)]
    assert both.impressions_28d == 50  # the building page and the street page
    assert both.avg_position == 11.0  # impression-weighted: (40 x 12 + 10 x 7) / 50
    assert page in both.priority_components["pages"]
