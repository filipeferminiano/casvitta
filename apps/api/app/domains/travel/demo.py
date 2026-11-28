"""Demo content for Casvitta Viagens (is_demo=true; the UI shows "Demonstrativo").

Four destinations get curated content here: Gramado, Ubatuba, Florianópolis and Porto de Galinhas.
Regions, events and distances follow the boards (docs/mockups/travel/03-destination) and are
illustrative: they are not checked facts, which is why every row carries is_demo. Never seeded in
production (no demo seeds there).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.travel.models import (
    Destination,
    DestinationEvent,
    DestinationRegion,
    PriceEffect,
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
    """Reference data plus the demo content. Idempotent: replaces demo regions and events."""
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
