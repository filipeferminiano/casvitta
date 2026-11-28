"""Where a bank listing sits in Casvitta's places (market data), from the bank's own text.

Reuses market_data's resolver and street normalization. Levels, first that applies:
  building             street + number among ITBI buildings, one neighborhood
  neighborhood_street  Bairro resolved and the street exists in that neighborhood
  street_unique        Bairro not resolved, the street exists in exactly one neighborhood
  neighborhood         Bairro resolved, street not found there
  unmatched            nothing above
Caixa's Bairro is often the district; the building level wins because it is the neighborhood the
"Quanto vale" tool would use for the same address. São Paulo city: 92,6 % matched
(docs/research/CAIXA_DATA_EVALUATION.md).
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.bank_listings.models import MatchLevel
from app.domains.market_data.locate import NeighborhoodResolver, canonical_neighborhood, slugify
from app.domains.market_data.models import (
    MarketBuilding,
    MarketCity,
    MarketNeighborhood,
    MarketStreet,
)
from app.domains.market_data.normalize import street_display_name, street_slug


@dataclass(frozen=True, slots=True)
class Place:
    level: MatchLevel
    neighborhood_id: uuid.UUID | None = None
    street_id: uuid.UUID | None = None
    building_id: uuid.UUID | None = None


@dataclass(slots=True)
class CityPlaces:
    city_id: uuid.UUID
    resolver: NeighborhoodResolver
    hood_ids: dict[str, uuid.UUID]  # slug -> id
    street_in_hood: dict[tuple[uuid.UUID, str], uuid.UUID] = field(default_factory=dict)
    hoods_of_street: dict[str, set[uuid.UUID]] = field(default_factory=lambda: defaultdict(set))
    # (street slug, number) -> [(building, street, neighborhood)]
    buildings: dict[tuple[str, int], list[tuple[uuid.UUID, uuid.UUID, uuid.UUID]]] = field(
        default_factory=lambda: defaultdict(list)
    )

    def locate(
        self, neighborhood_raw: str | None, street_raw: str | None, number: int | None
    ) -> Place:
        s_slug = street_slug(street_display_name(street_raw)) if street_raw else ""
        hood_slug = self.resolver.resolve(neighborhood_raw or "")
        hood_id = self.hood_ids.get(hood_slug) if hood_slug else None
        if s_slug and number:
            candidates = self.buildings.get((s_slug, number), [])
            if hood_id:
                candidates = [c for c in candidates if c[2] == hood_id] or candidates
            if len({c[2] for c in candidates}) == 1:
                building, street, hood = candidates[0]
                return Place(MatchLevel.BUILDING, hood, street, building)
        if hood_id:
            street_id = self.street_in_hood.get((hood_id, s_slug))
            if street_id:
                return Place(MatchLevel.NEIGHBORHOOD_STREET, hood_id, street_id)
            return Place(MatchLevel.NEIGHBORHOOD, hood_id)
        hoods = self.hoods_of_street.get(s_slug, set())
        if len(hoods) == 1:
            hood = next(iter(hoods))
            return Place(MatchLevel.STREET_UNIQUE, hood, self.street_in_hood[(hood, s_slug)])
        return Place(MatchLevel.UNMATCHED)


class PlaceIndex:
    """Loads a city's places once per run, on first use."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self._cities: dict[tuple[str, str], MarketCity | None] | None = None
        self._places: dict[uuid.UUID, CityPlaces] = {}

    async def city_for(self, state: str, city_name: str) -> MarketCity | None:
        if self._cities is None:
            cities = await self.session.scalars(select(MarketCity))
            self._cities = {(c.uf.upper(), slugify(c.name)): c for c in cities}
        return self._cities.get((state.upper(), slugify(city_name)))

    async def places(self, city: MarketCity) -> CityPlaces:
        if city.id not in self._places:
            self._places[city.id] = await _load(self.session, city.id)
        return self._places[city.id]

    async def locate(
        self,
        state: str,
        city_name: str,
        neighborhood_raw: str | None,
        street_raw: str | None,
        number: int | None,
    ) -> tuple[uuid.UUID | None, Place]:
        city = await self.city_for(state, city_name)
        if city is None:
            return None, Place(MatchLevel.NOT_COVERED)
        places = await self.places(city)
        return city.id, places.locate(neighborhood_raw, street_raw, number)


async def _load(session: AsyncSession, city_id: uuid.UUID) -> CityPlaces:
    hoods = list(
        await session.scalars(
            select(MarketNeighborhood).where(MarketNeighborhood.city_id == city_id)
        )
    )
    aliases: dict[str, str] = {}
    for hood in hoods:
        for alias in [hood.name, *(hood.aliases or [])]:
            aliases.setdefault(canonical_neighborhood(alias), hood.slug)
    out = CityPlaces(
        city_id=city_id,
        resolver=NeighborhoodResolver(aliases, {h.slug: h.name for h in hoods}),
        hood_ids={h.slug: h.id for h in hoods},
    )
    streets = await session.execute(
        select(MarketStreet.id, MarketStreet.neighborhood_id, MarketStreet.slug).where(
            MarketStreet.city_id == city_id
        )
    )
    street_slugs: dict[uuid.UUID, str] = {}
    for sid, hood_id, slug in streets:
        out.street_in_hood[(hood_id, slug)] = sid
        out.hoods_of_street[slug].add(hood_id)
        street_slugs[sid] = slug
    buildings = await session.execute(
        select(
            MarketBuilding.id,
            MarketBuilding.street_id,
            MarketBuilding.street_number,
            MarketBuilding.neighborhood_id,
        ).where(MarketBuilding.city_id == city_id)
    )
    for bid, sid, number, hood_id in buildings:
        out.buildings[(street_slugs.get(sid, ""), number)].append((bid, sid, hood_id))
    return out
