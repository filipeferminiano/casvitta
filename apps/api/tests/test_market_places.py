"""One street and one building per real address, whatever the ITBI spelling (SEO Task 2)."""

from __future__ import annotations

import hashlib
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.market_data.clean import CleanRow
from app.domains.market_data.models import (
    MarketBuilding,
    MarketCity,
    MarketNeighborhood,
    MarketSlugRedirect,
    MarketStreet,
    PropertyKind,
    SlugEntity,
)
from app.domains.market_data.normalize import (
    building_key,
    building_slug,
    canonical_building_key,
    street_identity,
)
from app.domains.market_data.places import LocatedRow, sync_buildings, sync_streets


def _row(sql: str, street: str, number: int, reference: str = "", year: int = 1966) -> LocatedRow:
    digest = hashlib.sha256(f"{sql}{street}{number}{reference}".encode()).hexdigest()
    row = CleanRow(
        row_hash=digest,
        sql=sql,
        street_key=street,
        street_number=number,
        cep="01046000",
        neighborhood_raw="",
        reference_raw=reference,
        kind=PropertyKind.APARTMENT,
        transaction_date=date(2026, 3, 1),
        payment_month=date(2026, 3, 1),
        value_cents=50_000_000,
        built_area_m2=Decimal(80),
        price_m2_cents=625_000,
        financing_type_code=None,
        financed_value_cents=None,
        construction_year=year,
        under_declared=False,
        bundled_parking=False,
    )
    return LocatedRow(row, "centro")


async def _place(session: AsyncSession) -> tuple[MarketCity, dict[str, MarketNeighborhood]]:
    city = MarketCity(slug="sao-paulo-places", name="São Paulo", uf="SP")
    session.add(city)
    await session.flush()
    centro = MarketNeighborhood(city_id=city.id, slug="centro", name="Centro", aliases=[])
    session.add(centro)
    await session.flush()
    return city, {"centro": centro}


async def _sync(
    session: AsyncSession,
    city: MarketCity,
    neighborhoods: dict[str, MarketNeighborhood],
    rows: list[LocatedRow],
) -> dict[str, MarketBuilding]:
    streets = await sync_streets(session, city.id, neighborhoods, rows)
    return await sync_buildings(session, city.id, neighborhoods, streets, rows)


async def _redirects(session: AsyncSession, entity: SlugEntity) -> dict[str, object]:
    rows = await session.scalars(
        select(MarketSlugRedirect).where(MarketSlugRedirect.entity_type == entity)
    )
    return {r.old_slug: r.entity_id for r in rows}


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("AV S LUIS", "AV SAO LUIS"),
        ("R DR VEIGA FILHO", "R DOUTOR VEIGA FILHO"),
        ("R CONS BROTERO", "R CONSELHEIRO BROTERO"),
    ],
)
def test_spellings_of_one_street_share_an_identity(a: str, b: str) -> None:
    assert street_identity(a) == street_identity(b)
    assert building_key("006064", a, 200) == building_key("006064", b, 200)


def test_different_streets_stay_apart() -> None:
    assert street_identity("R SANTA LUISA") != street_identity("R S LUIS")


def test_stored_raw_keys_are_canonicalized() -> None:
    assert canonical_building_key("006064|AV S LUIS|178") == "006064|avenida-sao-luis|178"
    assert canonical_building_key("006064|avenida-sao-luis|178") == "006064|avenida-sao-luis|178"


def test_a_taken_name_gets_its_address_not_a_number() -> None:
    taken = {"edificio-ana-maria"}
    slug = building_slug(
        "Edifício Ana Maria",
        named=True,
        street_name="Rua Conselheiro Brotero",
        street_number=585,
        taken=taken,
    )
    assert slug == "edificio-ana-maria-rua-conselheiro-brotero-585"
    unnamed = building_slug(
        "Edifício na Rua X, 1",
        named=False,
        street_name="Rua X",
        street_number=1,
        taken={"edificio-na-rua-x-1"},
    )
    assert unnamed == "edificio-na-rua-x-1-2"


async def test_two_spellings_make_one_street_and_one_building(session: AsyncSession) -> None:
    city, neighborhoods = await _place(session)
    rows = [
        _row("006064001", "R DR VEIGA FILHO", 477),
        _row("006064002", "R DOUTOR VEIGA FILHO", 477),
    ]
    buildings = await _sync(session, city, neighborhoods, rows)
    assert len({b.id for b in buildings.values()}) == 1
    streets = (
        await session.scalars(select(MarketStreet).where(MarketStreet.city_id == city.id))
    ).all()
    assert [s.slug for s in streets] == ["rua-doutor-veiga-filho"]


async def test_duplicates_stored_before_are_merged_with_redirects(session: AsyncSession) -> None:
    """The state production was in: one street and one building per spelling."""
    city, neighborhoods = await _place(session)
    centro = neighborhoods["centro"]
    accented = MarketStreet(
        city_id=city.id,
        neighborhood_id=centro.id,
        name_key="AV S LUIS",
        name="Avenida São Luis",
        slug="avenida-sao-luis",
    )
    plain = MarketStreet(
        city_id=city.id,
        neighborhood_id=centro.id,
        name_key="AV SAO LUIS",
        name="Avenida Sao Luis",
        slug="avenida-sao-luis-2",
    )
    session.add_all([accented, plain])
    await session.flush()
    first = MarketBuilding(
        city_id=city.id,
        neighborhood_id=centro.id,
        street_id=accented.id,
        building_key="006064|AV S LUIS|178",
        street_number=178,
        name="Condomínio Louvre",
        has_named_reference=True,
        slug="condominio-louvre",
        construction_year=1967,
    )
    second = MarketBuilding(
        city_id=city.id,
        neighborhood_id=centro.id,
        street_id=plain.id,
        building_key="006064|AV SAO LUIS|178",
        street_number=178,
        name="Condomínio Louvre",
        has_named_reference=True,
        slug="condominio-louvre-2",
        construction_year=1967,
    )
    session.add_all([first, second])
    await session.flush()

    rows = [
        _row("006064001", "AV S LUIS", 178, "COND LOUVRE", 1967),
        _row("006064002", "AV SAO LUIS", 178, "COND LOUVRE", 1967),
    ]
    buildings = await _sync(session, city, neighborhoods, rows)

    survivor = buildings[building_key("006064", "AV S LUIS", 178)]
    assert survivor.id == first.id
    assert survivor.slug == "condominio-louvre"
    assert survivor.building_key == "006064|avenida-sao-luis|178"
    assert (await _redirects(session, SlugEntity.BUILDING)) == {"condominio-louvre-2": first.id}
    assert (await _redirects(session, SlugEntity.STREET)) == {"avenida-sao-luis-2": accented.id}
    assert (await session.get(MarketStreet, accented.id)).name == "Avenida São Luis"  # type: ignore[union-attr]
    remaining = (
        await session.scalars(select(MarketBuilding).where(MarketBuilding.city_id == city.id))
    ).all()
    assert [b.id for b in remaining] == [first.id]


async def test_one_condominium_under_several_numbers_of_its_block(session: AsyncSession) -> None:
    """Copan: one building on Av. Ipiranga and Av. São Luís, same block, name and year."""
    city, neighborhoods = await _place(session)
    rows = [
        _row("006064001", "AV IPIRANGA", 200, "ED COPAN"),
        _row("006064002", "AV IPIRANGA", 200, "ED COPAN"),
        _row("006064003", "AV S LUIS", 200, "ED COPAN"),
    ]
    buildings = await _sync(session, city, neighborhoods, rows)
    ids = {b.id for b in buildings.values()}
    assert len(ids) == 1
    copan = next(iter(buildings.values()))
    assert (copan.slug, copan.street_number) == ("edificio-copan", 200)

    # A namesake in another block with another year is a different building, with its address.
    other = [*rows, _row("009001001", "R AUGUSTA", 10, "ED COPAN", 1990)]
    buildings = await _sync(session, city, neighborhoods, other)
    assert len({b.id for b in buildings.values()}) == 2
    namesake = buildings[building_key("009001", "R AUGUSTA", 10)]
    assert namesake.slug == "edificio-copan-rua-augusta-10"


async def test_a_bare_suffix_becomes_descriptive_and_redirects(session: AsyncSession) -> None:
    city, neighborhoods = await _place(session)
    rows = [
        _row("006064001", "AV IPIRANGA", 200, "ED COPAN"),
        _row("009001001", "R AUGUSTA", 10, "ED COPAN", 1990),
    ]
    buildings = await _sync(session, city, neighborhoods, rows)
    namesake = buildings[building_key("009001", "R AUGUSTA", 10)]
    namesake.slug = "edificio-copan-2"  # as stored before this change
    await session.flush()

    buildings = await _sync(session, city, neighborhoods, rows)
    namesake = buildings[building_key("009001", "R AUGUSTA", 10)]
    assert namesake.slug == "edificio-copan-rua-augusta-10"
    assert (await _redirects(session, SlugEntity.BUILDING)) == {"edificio-copan-2": namesake.id}
