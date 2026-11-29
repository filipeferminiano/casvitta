"""Our page URLs (from Search Console) → the street or neighborhood they are about.

Routes, matching apps/web/src/app/(marketplace):
  /imoveis/{venda|aluguel}/{cidade}/{bairro}/{rua}   street, sale or rent
  /imoveis/{venda|aluguel}/{cidade}/{bairro}         neighborhood, sale or rent
  /rua/{cidade}/{bairro}/{rua}                       street, both
  /preco-m2/{cidade}/{bairro}[/{rua}]                neighborhood (or street), both
Old slugs follow market_slug_redirects. The resolver is an interface, so street segments
(SEO-2) replace market_streets in one adapter.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Literal, Protocol
from urllib.parse import unquote, urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.market_data.models import (
    MarketCity,
    MarketNeighborhood,
    MarketSlugRedirect,
    MarketStreet,
    SlugEntity,
)
from app.domains.supply.models import TargetTransaction

TRANSACTIONS = {"venda": TargetTransaction.SALE, "aluguel": TargetTransaction.RENT}


@dataclass(frozen=True, slots=True)
class PageRef:
    kind: Literal["street", "neighborhood"]
    transaction: TargetTransaction
    city: str
    neighborhood: str
    street: str | None = None


def normalize_path(url: str) -> str:
    """Path only, decoded, lowercase, without a trailing slash ("/" for the home page)."""
    path = unquote(urlsplit(url).path).lower().rstrip("/")
    return path or "/"


def parse_page(url_or_path: str) -> PageRef | None:
    parts = [p for p in normalize_path(url_or_path).split("/") if p]
    match parts:
        case ["imoveis", t, city, hood, street] if t in TRANSACTIONS:
            return PageRef("street", TRANSACTIONS[t], city, hood, street)
        case ["imoveis", t, city, hood] if t in TRANSACTIONS:
            return PageRef("neighborhood", TRANSACTIONS[t], city, hood)
        case ["rua", city, hood, street] | ["preco-m2", city, hood, street]:
            return PageRef("street", TargetTransaction.BOTH, city, hood, street)
        case ["preco-m2", city, hood]:
            return PageRef("neighborhood", TargetTransaction.BOTH, city, hood)
    return None


class PlaceResolver(Protocol):
    def street_id(self, ref: PageRef) -> uuid.UUID | None: ...

    def neighborhood_id(self, ref: PageRef) -> uuid.UUID | None: ...


class MarketStreetResolver:
    """market_cities / market_neighborhoods / market_streets, loaded once per recompute."""

    def __init__(
        self,
        cities: dict[str, uuid.UUID],
        neighborhoods: dict[tuple[uuid.UUID, str], uuid.UUID],
        streets: dict[tuple[uuid.UUID, str], uuid.UUID],
        redirects: dict[tuple[SlugEntity, uuid.UUID, str], uuid.UUID],
    ) -> None:
        self.cities = cities
        self.neighborhoods = neighborhoods
        self.streets = streets
        self.redirects = redirects

    @classmethod
    async def load(cls, session: AsyncSession) -> MarketStreetResolver:
        cities = {
            slug: id_ for id_, slug in await session.execute(select(MarketCity.id, MarketCity.slug))
        }
        hoods = {
            (city_id, slug): id_
            for id_, city_id, slug in await session.execute(
                select(MarketNeighborhood.id, MarketNeighborhood.city_id, MarketNeighborhood.slug)
            )
        }
        streets = {
            (hood_id, slug): id_
            for id_, hood_id, slug in await session.execute(
                select(MarketStreet.id, MarketStreet.neighborhood_id, MarketStreet.slug)
            )
        }
        redirects = {
            (entity, parent, old): entity_id
            for entity, parent, old, entity_id in await session.execute(
                select(
                    MarketSlugRedirect.entity_type,
                    MarketSlugRedirect.parent_id,
                    MarketSlugRedirect.old_slug,
                    MarketSlugRedirect.entity_id,
                ).where(
                    MarketSlugRedirect.entity_type.in_([SlugEntity.NEIGHBORHOOD, SlugEntity.STREET])
                )
            )
        }
        return cls(cities, hoods, streets, redirects)

    def neighborhood_id(self, ref: PageRef) -> uuid.UUID | None:
        city_id = self.cities.get(ref.city)
        if city_id is None:
            return None
        return self.neighborhoods.get((city_id, ref.neighborhood)) or self.redirects.get(
            (SlugEntity.NEIGHBORHOOD, city_id, ref.neighborhood)
        )

    def street_id(self, ref: PageRef) -> uuid.UUID | None:
        if ref.street is None:
            return None
        hood_id = self.neighborhood_id(ref)
        if hood_id is None:
            return None
        return self.streets.get((hood_id, ref.street)) or self.redirects.get(
            (SlugEntity.STREET, hood_id, ref.street)
        )
