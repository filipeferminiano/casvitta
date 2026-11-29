"""Demo content for Casvitta Viagens (is_demo=true; the UI shows "Demonstrativo").

Four destinations get curated content here: Gramado, Ubatuba, Florianópolis and Porto de Galinhas.
Regions, events and distances follow the boards (docs/mockups/travel/03-destination) and are
illustrative: they are not checked facts, which is why every row carries is_demo. Never seeded in
production (no demo seeds there).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.tenancy import cross_tenant
from app.domains.accounts.models import BrokerProfile, Membership, Role, User, Workspace
from app.domains.contacts.models import ContactKind, ContactSource, Person
from app.domains.travel.models import (
    BlockSource,
    BookingRequest,
    CancellationPolicy,
    CheckStatus,
    CondoStatement,
    Destination,
    DestinationEvent,
    DestinationRegion,
    Host,
    HostKind,
    PriceEffect,
    RateKind,
    RequestStatus,
    Stay,
    StayCalendarBlock,
    StayKind,
    StayRatePeriod,
    StayStatus,
)
from app.domains.travel.reference import sync_reference

Regions = list[tuple[str, str, str]]  # slug, name, profile
Events = list[tuple[str, list[int], PriceEffect]]

HIGH = PriceEffect.HIGH
MEDIUM = PriceEffect.MEDIUM

DEMO_CONTENT: dict[tuple[str, str], dict[str, Any]] = {
    ("RS", "gramado"): {
        "coords": (Decimal("-29.378600"), Decimal("-50.873900")),
        "access": {
            "airports": [
                {"iata": "CXJ", "name": "Caxias do Sul", "distance_km": 65},
                {"iata": "POA", "name": "Porto Alegre", "distance_km": 115},
            ],
            "bus": "rodoviaria_center",
        },
        "regions": [
            ("centro", "Centro", "A pé até a Rua Coberta e restaurantes"),
            ("planalto", "Planalto", "Chalés, vista e silêncio"),
            ("bavaria", "Bavária", "Casas maiores, perto do centro"),
            ("lago-negro", "Lago Negro", "Perto do lago e dos parques"),
        ],
        "events": [
            ("Natal Luz", [10, 11, 12, 1], HIGH),
            ("Festival de Cinema", [8], MEDIUM),
            ("Férias de inverno", [7], HIGH),
        ],
    },
    ("SP", "ubatuba"): {
        "coords": (Decimal("-23.433600"), Decimal("-45.083800")),
        "access": {
            "airports": [
                {"iata": "SJK", "name": "São José dos Campos", "distance_km": 100},
                {"iata": "GRU", "name": "São Paulo (Guarulhos)", "distance_km": 230},
            ],
            "bus": "rodoviaria_center",
        },
        "regions": [
            ("praia-grande", "Praia Grande", "Famílias e surf · 4 km do centro"),
            ("itagua", "Itaguá", "Quem quer o centro a pé"),
            ("toninhas", "Toninhas", "Famílias, mar calmo · 6 km"),
            ("lazaro", "Lázaro", "Grupos, casas grandes · 14 km"),
            ("pereque-acu", "Perequê-Açu", "Casais e orçamento menor · 2 km"),
            ("felix", "Félix", "Natureza e sossego · 15 km"),
        ],
        "events": [
            ("Réveillon", [12, 1], HIGH),
            ("Férias de julho", [7], MEDIUM),
        ],
    },
    ("SC", "florianopolis"): {
        "coords": (Decimal("-27.594900"), Decimal("-48.548200")),
        "access": {
            "airports": [{"iata": "FLN", "name": "Florianópolis", "distance_km": 12}],
            "bus": "rodoviaria_center",
        },
        "regions": [
            ("jurere", "Jurerê", "Mar calmo, casas grandes"),
            ("lagoa-da-conceicao", "Lagoa da Conceição", "Bares, restaurantes e trilhas"),
            ("campeche", "Campeche", "Surf e praia longa"),
            ("canasvieiras", "Canasvieiras", "Famílias, perto de tudo no norte"),
        ],
        "events": [
            ("Réveillon", [12, 1], HIGH),
            ("Carnaval", [2], HIGH),
        ],
    },
    ("PE", "porto-de-galinhas"): {
        "coords": (Decimal("-8.504000"), Decimal("-35.008000")),
        "access": {
            "airports": [{"iata": "REC", "name": "Recife", "distance_km": 60}],
            "bus": None,
        },
        "regions": [
            ("vila", "Vila", "Piscinas naturais e restaurantes a pé"),
            ("muro-alto", "Muro Alto", "Resorts e mar calmo"),
            ("cupe", "Cupê", "Casas de praia e sossego"),
            ("maracaipe", "Maracaípe", "Surf e pôr do sol"),
        ],
        "events": [
            ("Réveillon", [12, 1], HIGH),
            ("Férias de julho", [7], MEDIUM),
        ],
    },
}


async def seed_travel_demo(session: AsyncSession) -> None:
    """Reference data, demo content, hosts and stays. Idempotent: regions and events are replaced
    (stays keep their regions by slug), hosts and stays are created once."""
    await sync_reference(session)
    destinations = (
        await session.scalars(
            select(Destination).options(
                selectinload(Destination.regions), selectinload(Destination.events)
            )
        )
    ).all()
    by_key = {(d.state, d.slug): d for d in destinations}
    # Delete the previous demo rows first: the unit of work inserts before it deletes orphans,
    # which would hit the (destination, slug) unique constraint.
    for key in DEMO_CONTENT:
        by_key[key].regions.clear()
        by_key[key].events.clear()
    await session.flush()
    for key, content in DEMO_CONTENT.items():
        destination = by_key[key]
        destination.is_demo = True
        destination.latitude, destination.longitude = content["coords"]
        destination.access = content["access"]
        regions: Regions = content["regions"]
        events: Events = content["events"]
        destination.regions = [
            DestinationRegion(slug=slug, name=name, profile=profile, position=i, is_demo=True)
            for i, (slug, name, profile) in enumerate(regions)
        ]
        destination.events = [
            DestinationEvent(name=name, months=months, price_effect=effect, is_demo=True)
            for name, months, effect in events
        ]
    await session.flush()
    await seed_travel_stays(session)


# --- Demo hosts and stays (TR-B) ----------------------------------------------------------------

D = date
DEMO_VERIFIED_AT = datetime(2026, 10, 1, 12, 0, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class DemoHost:
    key: str
    kind: HostKind
    name: str
    whatsapp: str
    verified: bool = True
    creci: tuple[str, str] | None = None  # (UF, number)


HOSTS = (
    DemoHost("ana", HostKind.BROKER, "Ana Prado", "+5554900000101", creci=("RS", "99001-F")),
    DemoHost("renato", HostKind.BROKER, "Renato Lima", "+5512900000102", creci=("SP", "990002-F")),
    DemoHost("pousada", HostKind.INN_HOTEL, "Pousada Exemplo Ltda.", "+5554900000103"),
    DemoHost("gestora", HostKind.MANAGER, "Serra Gestão Ltda.", "+5554900000104"),
    DemoHost("proprietario", HostKind.OWNER, "Carla M.", "+5548900000105"),
    DemoHost("litoral", HostKind.MANAGER, "Litoral Temporada Ltda.", "+5581900000106"),
    # VG13: waiting for verification, never in search, requests blocked.
    DemoHost("pendente", HostKind.OWNER, "Paulo R.", "+5554900000107", verified=False),
)


@dataclass(frozen=True, slots=True)
class DemoStay:
    code: str
    destination: tuple[str, str]
    host: str
    region: str
    kind: StayKind
    title: str
    bedrooms: int
    capacity: int
    nightly: int  # base rate, cents
    amenities: tuple[str, ...] = ()
    pets: int = 0
    beach_m: int | None = None
    cleaning: int | None = 20_000
    deposit: int | None = None
    tourism_tax: int | None = None
    blocks: tuple[tuple[date, date], ...] = ()
    condo: CondoStatement = CondoStatement.NOT_APPLICABLE


GRAMADO = ("RS", "gramado")
UBATUBA = ("SP", "ubatuba")
FLORIPA = ("SC", "florianopolis")
PORTO = ("PE", "porto-de-galinhas")
CH, HO, AP, ST, RO = (
    StayKind.CHALET,
    StayKind.HOUSE,
    StayKind.APARTMENT,
    StayKind.STUDIO,
    StayKind.ROOM,
)
REVEILLON = (D(2026, 12, 27), D(2027, 1, 2))
CARNAVAL = (D(2027, 2, 5), D(2027, 2, 10))
WINTER = (D(2027, 7, 1), D(2027, 8, 1))

STAYS: tuple[DemoStay, ...] = (
    # Gramado: 12 verified stays (medians show), one pending host.
    DemoStay(
        "CV-G101",
        GRAMADO,
        "ana",
        "planalto",
        CH,
        "Chalé com lareira e vista",
        2,
        5,
        69_000,
        ("fireplace", "wifi", "garden"),
        pets=1,
        blocks=((D(2027, 7, 16), D(2027, 7, 18)),),
    ),
    DemoStay(
        "CV-G102",
        GRAMADO,
        "pousada",
        "centro",
        RO,
        "Pousada Exemplo · quarto família",
        1,
        4,
        52_000,
        ("breakfast", "wifi"),
        cleaning=None,
        tourism_tax=None,
    ),
    DemoStay(
        "CV-G103",
        GRAMADO,
        "proprietario",
        "centro",
        AP,
        "Apartamento a 3 quadras da Rua Coberta",
        1,
        3,
        41_000,
        ("wifi", "kitchen"),
    ),
    DemoStay(
        "CV-G104",
        GRAMADO,
        "gestora",
        "bavaria",
        HO,
        "Casa para família com jardim",
        3,
        8,
        115_000,
        ("fireplace", "garden", "bbq", "wifi"),
        pets=2,
        deposit=100_000,
    ),
    DemoStay(
        "CV-G105",
        GRAMADO,
        "ana",
        "lago-negro",
        CH,
        "Chalé perto do Lago Negro",
        1,
        2,
        56_000,
        ("fireplace", "wifi"),
    ),
    DemoStay(
        "CV-G106",
        GRAMADO,
        "gestora",
        "planalto",
        CH,
        "Chalé com banheira e lareira",
        1,
        2,
        74_000,
        ("fireplace", "wifi"),
        blocks=(WINTER,),
    ),
    DemoStay(
        "CV-G107",
        GRAMADO,
        "pousada",
        "centro",
        RO,
        "Pousada Exemplo · quarto casal",
        1,
        2,
        39_000,
        ("breakfast", "wifi"),
        cleaning=None,
    ),
    DemoStay(
        "CV-G108",
        GRAMADO,
        "gestora",
        "bavaria",
        HO,
        "Casa com lareira para 6",
        3,
        6,
        98_000,
        ("fireplace", "kitchen", "wifi"),
        pets=1,
    ),
    DemoStay(
        "CV-G109",
        GRAMADO,
        "proprietario",
        "lago-negro",
        AP,
        "Apartamento com sacada",
        2,
        4,
        48_000,
        ("wifi", "kitchen"),
    ),
    DemoStay(
        "CV-G110",
        GRAMADO,
        "ana",
        "centro",
        ST,
        "Studio na Borges de Medeiros",
        1,
        2,
        33_000,
        ("wifi",),
    ),
    DemoStay(
        "CV-G111",
        GRAMADO,
        "gestora",
        "planalto",
        CH,
        "Chalé duplo com vista para o vale",
        2,
        4,
        81_000,
        ("fireplace", "garden", "wifi"),
    ),
    DemoStay(
        "CV-G112",
        GRAMADO,
        "pousada",
        "bavaria",
        RO,
        "Pousada Exemplo · suíte com lareira",
        1,
        2,
        61_000,
        ("breakfast", "fireplace", "wifi"),
        cleaning=None,
    ),
    DemoStay(
        "CV-G190",
        GRAMADO,
        "pendente",
        "centro",
        AP,
        "Apartamento no centro",
        1,
        2,
        30_000,
        ("wifi",),
    ),
    # Ubatuba: 11 stays; Réveillon shows every state (TP2).
    DemoStay(
        "CV-U101",
        UBATUBA,
        "renato",
        "praia-grande",
        HO,
        "Casa pé na areia com piscina",
        4,
        10,
        115_000,
        ("beachfront", "pool", "bbq", "wifi"),
        beach_m=0,
        deposit=150_000,
        condo=CondoStatement.NOT_APPLICABLE,
    ),
    DemoStay(
        "CV-U118",
        UBATUBA,
        "renato",
        "itagua",
        AP,
        "Apartamento perto da praia",
        2,
        6,
        42_000,
        ("wifi", "kitchen"),
        pets=1,
        beach_m=200,
        condo=CondoStatement.ALLOWS,
    ),
    DemoStay(
        "CV-U124",
        UBATUBA,
        "renato",
        "toninhas",
        HO,
        "Casa em condomínio com piscina na Toninhas",
        3,
        8,
        52_000,
        ("pool", "bbq", "wifi"),
        pets=1,
        beach_m=300,
        cleaning=25_000,
        deposit=100_000,
        condo=CondoStatement.ALLOWS,
        blocks=(
            (D(2026, 12, 12), D(2026, 12, 13)),
            (D(2026, 12, 19), D(2026, 12, 23)),
            (D(2027, 1, 3), D(2027, 1, 10)),
            (D(2027, 1, 16), D(2027, 1, 25)),
        ),
    ),
    DemoStay(
        "CV-U131",
        UBATUBA,
        "renato",
        "pereque-acu",
        ST,
        "Studio no centro",
        1,
        3,
        26_000,
        ("wifi",),
        beach_m=600,
    ),
    DemoStay(
        "CV-U140",
        UBATUBA,
        "renato",
        "lazaro",
        HO,
        "Casa para grupos",
        5,
        12,
        148_000,
        ("pool", "bbq", "wifi"),
        beach_m=150,
        deposit=200_000,
        blocks=((D(2026, 12, 24), D(2026, 12, 27)),),
    ),
    DemoStay(
        "CV-U152",
        UBATUBA,
        "renato",
        "praia-grande",
        AP,
        "Apartamento com vista",
        2,
        5,
        39_000,
        ("sea_view", "wifi"),
        beach_m=100,
        condo=CondoStatement.ALLOWS,
        blocks=((D(2026, 12, 26), D(2027, 1, 6)),),
    ),
    DemoStay(
        "CV-U160",
        UBATUBA,
        "litoral",
        "toninhas",
        HO,
        "Casa com quintal na Toninhas",
        3,
        7,
        61_000,
        ("bbq", "garden", "wifi"),
        pets=2,
        beach_m=400,
    ),
    DemoStay(
        "CV-U161",
        UBATUBA,
        "litoral",
        "felix",
        HO,
        "Casa no meio do verde",
        2,
        5,
        87_000,
        ("garden", "wifi"),
        beach_m=500,
        blocks=(REVEILLON,),
    ),
    DemoStay(
        "CV-U162",
        UBATUBA,
        "litoral",
        "itagua",
        AP,
        "Apartamento com piscina",
        2,
        4,
        45_000,
        ("pool", "wifi"),
        beach_m=300,
        condo=CondoStatement.ALLOWS,
    ),
    DemoStay(
        "CV-U163",
        UBATUBA,
        "proprietario",
        "pereque-acu",
        HO,
        "Casa simples perto do rio",
        2,
        6,
        30_000,
        ("bbq",),
        pets=1,
        beach_m=800,
    ),
    DemoStay(
        "CV-U164",
        UBATUBA,
        "litoral",
        "praia-grande",
        AP,
        "Cobertura pé na areia",
        3,
        6,
        98_000,
        ("beachfront", "sea_view", "wifi"),
        beach_m=0,
        condo=CondoStatement.ALLOWS,
    ),
    # Florianópolis and Porto de Galinhas: below the median threshold (blocks hidden).
    DemoStay(
        "CV-F101",
        FLORIPA,
        "proprietario",
        "jurere",
        HO,
        "Casa em Jurerê com piscina",
        3,
        8,
        120_000,
        ("pool", "bbq", "wifi"),
        beach_m=250,
        condo=CondoStatement.ALLOWS,
    ),
    DemoStay(
        "CV-F102",
        FLORIPA,
        "litoral",
        "lagoa-da-conceicao",
        AP,
        "Apartamento na Lagoa",
        1,
        3,
        35_000,
        ("wifi",),
    ),
    DemoStay(
        "CV-F103",
        FLORIPA,
        "litoral",
        "campeche",
        HO,
        "Casa a 100 m da praia do Campeche",
        2,
        5,
        58_000,
        ("bbq", "wifi"),
        pets=1,
        beach_m=100,
    ),
    DemoStay(
        "CV-F104",
        FLORIPA,
        "proprietario",
        "canasvieiras",
        AP,
        "Apartamento para família",
        2,
        5,
        40_000,
        ("pool", "wifi"),
        beach_m=300,
        condo=CondoStatement.FORBIDS,
    ),
    DemoStay(
        "CV-P101",
        PORTO,
        "litoral",
        "muro-alto",
        AP,
        "Flat em Muro Alto",
        1,
        4,
        52_000,
        ("pool", "beachfront", "wifi"),
        beach_m=0,
        condo=CondoStatement.ALLOWS,
    ),
    DemoStay(
        "CV-P102",
        PORTO,
        "litoral",
        "vila",
        ST,
        "Studio na Vila",
        1,
        2,
        31_000,
        ("wifi",),
        beach_m=200,
    ),
    DemoStay(
        "CV-P103",
        PORTO,
        "litoral",
        "cupe",
        HO,
        "Casa no Cupê",
        3,
        8,
        89_000,
        ("pool", "bbq", "wifi"),
        beach_m=150,
    ),
)


def demo_rates(stay: DemoStay, workspace_id: uuid.UUID) -> list[StayRatePeriod]:
    """Base, weekend, high season and the two packages, scaled from the base price."""
    base = stay.nightly
    high = (D(2026, 12, 15), D(2027, 3, 1)) if stay.destination != GRAMADO else WINTER

    def period(**kwargs: Any) -> StayRatePeriod:
        return StayRatePeriod(workspace_id=workspace_id, **kwargs)

    out = [
        period(name="Baixa temporada", kind=RateKind.BASE, nightly_cents=base, min_nights=2),
        period(
            name="Fins de semana e feriados",
            kind=RateKind.WEEKDAYS,
            weekdays=[5, 6],
            nightly_cents=round(base * 1.23 / 1000) * 1000,
            min_nights=2,
        ),
        period(
            name="Alta",
            kind=RateKind.SEASON,
            starts_on=high[0],
            ends_on=high[1],
            nightly_cents=round(base * 1.5 / 1000) * 1000,
            min_nights=3,
        ),
    ]
    if stay.destination == GRAMADO:
        # Natal Luz: the second high season of the serra.
        out.append(
            period(
                name="Natal Luz",
                kind=RateKind.SEASON,
                starts_on=D(2026, 12, 1),
                ends_on=D(2027, 1, 11),
                nightly_cents=round(base * 1.35 / 1000) * 1000,
                min_nights=3,
            )
        )
    if stay.destination != GRAMADO:
        out += [
            period(
                name="Réveillon",
                kind=RateKind.PACKAGE,
                starts_on=REVEILLON[0],
                ends_on=REVEILLON[1],
                package_cents=round(base * 13.3 / 10_000) * 10_000,
                min_nights=6,
            ),
            period(
                name="Carnaval",
                kind=RateKind.PACKAGE,
                starts_on=CARNAVAL[0],
                ends_on=CARNAVAL[1],
                package_cents=round(base * 8.5 / 10_000) * 10_000,
                min_nights=5,
            ),
        ]
    return out


async def seed_travel_stays(session: AsyncSession) -> None:
    """Hosts of every kind and their stays (is_demo). Skips when the demo hosts exist."""
    with cross_tenant(session):
        if await session.scalar(select(Host.id).where(Host.is_demo).limit(1)):
            return
        destinations = {
            (d.state, d.slug): d
            for d in (
                await session.scalars(
                    select(Destination).options(selectinload(Destination.regions))
                )
            ).all()
        }
        hosts: dict[str, Host] = {}
        for spec in HOSTS:
            workspace = Workspace(name=spec.name, is_demo=True)
            session.add(workspace)
            await session.flush()
            broker = None
            # Every demo host can sign in (e-mail link) to see the host side.
            user = User(email=f"{spec.key}@demo.casvitta.invalid", name=spec.name, is_demo=True)
            session.add(user)
            await session.flush()
            session.add(Membership(workspace_id=workspace.id, user_id=user.id, role=Role.OWNER))
            if spec.creci:
                broker = BrokerProfile(
                    workspace_id=workspace.id,
                    is_demo=True,
                    user_id=user.id,
                    display_name=spec.name,
                    slug=f"demo-viagens-{spec.key}",
                    creci_state=spec.creci[0],
                    creci_number=spec.creci[1],
                    creci_verified_at=DEMO_VERIFIED_AT,
                )
                session.add(broker)
                await session.flush()
            valid = CheckStatus.VALID if spec.verified else CheckStatus.IN_REVIEW
            company = spec.kind in (HostKind.INN_HOTEL, HostKind.MANAGER)
            host = Host(
                workspace_id=workspace.id,
                kind=spec.kind,
                display_name=spec.name,
                whatsapp_e164=spec.whatsapp,
                identity_status=valid,
                ownership_status=valid if spec.kind == HostKind.OWNER else CheckStatus.NOT_INFORMED,
                cnpj="00000000000191" if company else None,
                cnpj_status=CheckStatus.VALID if company else CheckStatus.NOT_INFORMED,
                cadastur_number="DEMO-0001" if spec.kind == HostKind.INN_HOTEL else None,
                cadastur_expires_on=D(2028, 6, 30) if spec.kind == HostKind.INN_HOTEL else None,
                cadastur_status=(
                    CheckStatus.VALID
                    if spec.kind == HostKind.INN_HOTEL
                    else CheckStatus.NOT_INFORMED
                ),
                broker_profile_id=broker.id if broker else None,
                is_demo=True,
            )
            session.add(host)
            hosts[spec.key] = host
        await session.flush()

        for index, stay_spec in enumerate(STAYS):
            host = hosts[stay_spec.host]
            destination = destinations[stay_spec.destination]
            region = next(r for r in destination.regions if r.slug == stay_spec.region)
            lat = (destination.latitude or Decimal(0)) + Decimal(index % 5 - 2) / 200
            lng = (destination.longitude or Decimal(0)) + Decimal(index % 3 - 1) / 200
            stay = Stay(
                workspace_id=host.workspace_id,
                code=stay_spec.code,
                host_id=host.id,
                destination_id=destination.id,
                region_id=region.id,
                status=StayStatus.PUBLISHED,
                published_at=DEMO_VERIFIED_AT,
                kind=stay_spec.kind,
                title=stay_spec.title,
                description=_description(stay_spec, region.name),
                capacity=stay_spec.capacity,
                bedrooms=stay_spec.bedrooms,
                bathrooms=max(1, stay_spec.bedrooms - 1),
                parking=1 if stay_spec.kind in (StayKind.HOUSE, StayKind.CHALET) else 0,
                beach_distance_m=stay_spec.beach_m,
                amenities=list(stay_spec.amenities),
                max_pets=stay_spec.pets,
                quiet_from=time(22),
                quiet_to=time(8),
                cleaning_fee_cents=stay_spec.cleaning,
                deposit_cents=stay_spec.deposit,
                deposit_return_days=3 if stay_spec.deposit else None,
                tourism_tax_cents=stay_spec.tourism_tax,
                cancellation_policy=CancellationPolicy.MODERATE,
                condo_statement=stay_spec.condo,
                condo_statement_on=D(2025, 3, 1)
                if stay_spec.condo == CondoStatement.ALLOWS
                else None,
                ical_token=f"demo-{stay_spec.code.lower()}",
                latitude=lat.quantize(Decimal("0.000001")),
                longitude=lng.quantize(Decimal("0.000001")),
                is_demo=True,
            )
            stay.rate_periods = demo_rates(stay_spec, host.workspace_id)
            session.add(stay)
            await session.flush()
            for start, end in stay_spec.blocks:
                session.add(
                    StayCalendarBlock(
                        workspace_id=host.workspace_id,
                        stay_id=stay.id,
                        starts_on=start,
                        ends_on=end,
                        source=BlockSource.ICAL,
                        platform="airbnb",
                    )
                )
        await session.flush()
        await _seed_requests(session, hosts)


def _description(spec: DemoStay, region: str) -> str:
    rooms = f"{spec.bedrooms} quarto" + ("s" if spec.bedrooms > 1 else "")
    return (
        f"{spec.title} em {region}, com {rooms} para até {spec.capacity} hóspedes. "
        "Roupa de cama e banho inclusas. Anúncio demonstrativo."
    )


# TB2 board: Renato's requests (Lucas new, Ana contract sent, Pedro deposit, Carla conflict).
DEMO_REQUESTS = (
    ("VP-DEMO01", "CV-U124", "Lucas Martins", "+5511900000201", D(2026, 12, 27), D(2027, 1, 2), 6,
     715_000, RequestStatus.NEW, None),
    ("VP-DEMO02", "CV-U101", "Ana P.", "+5511900000202", D(2026, 12, 30), D(2027, 1, 3), 9,
     575_000, RequestStatus.CONTRACT_SENT, None),
    ("VP-DEMO03", "CV-U118", "Pedro Alves", "+5511900000203", D(2027, 1, 16), D(2027, 1, 20), 4,
     200_000, RequestStatus.DEPOSIT_REGISTERED, None),
    ("VP-DEMO04", "CV-U124", "Carla Dias", "+5511900000204", D(2026, 12, 19), D(2026, 12, 23), 5,
     0, RequestStatus.CONFLICT, "airbnb"),
)  # fmt: skip


async def _seed_requests(session: AsyncSession, hosts: dict[str, Host]) -> None:
    stays = {
        s.code: s
        for s in (await session.scalars(select(Stay).where(Stay.host_id == hosts["renato"].id)))
    }
    now = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
    for (
        code,
        stay_code,
        name,
        phone,
        checkin,
        checkout,
        guests,
        total,
        status,
        reason,
    ) in DEMO_REQUESTS:
        stay = stays[stay_code]
        person = Person(
            workspace_id=stay.workspace_id,
            name=name,
            phone_e164=phone,
            kind=ContactKind.TENANT,
            source=ContactSource.LISTING_PAGE,
            source_detail=stay_code,
            is_demo=True,
        )
        session.add(person)
        await session.flush()
        request = BookingRequest(
            workspace_id=stay.workspace_id,
            code=code,
            stay_id=stay.id,
            person_id=person.id,
            checkin=checkin,
            checkout=checkout,
            adults=guests,
            total_cents=total,
            deposit_cents=stay.deposit_cents,
            status=status,
            status_reason=reason,
            origin="/viajar/hospedagem/" + stay_code,
            responded_at=None if status == RequestStatus.NEW else now,
            is_demo=True,
        )
        # Answered 38 min after it arrived (TB2's median); new ones arrived 12 min ago.
        request.created_at = now - timedelta(minutes=38 if status != RequestStatus.NEW else 12)
        session.add(request)
        await session.flush()
        if status in (RequestStatus.CONTRACT_SENT, RequestStatus.DEPOSIT_REGISTERED):
            # The demo hold never expires: the boards' dates are fixed.
            session.add(
                StayCalendarBlock(
                    workspace_id=stay.workspace_id,
                    stay_id=stay.id,
                    starts_on=checkin,
                    ends_on=checkout,
                    source=BlockSource.CASVITTA,
                    booking_request_id=request.id,
                )
            )
    await session.flush()
