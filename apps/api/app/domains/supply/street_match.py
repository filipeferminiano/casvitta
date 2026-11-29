"""Free-text street and neighborhood (from portals and agency sites) → market_streets.

Names are compared in a canonical form: no accents, upper case, street types and titles expanded
("R." → "RUA", "Av" → "AVENIDA", "Dr." → "DOUTOR"), punctuation dropped. Confidence:

- 1.0   same canonical name in the matched neighborhood
- 0.9   same name without the street type (the source wrote "Domingos de Morais")
- ≤ 0.85 close spelling in the neighborhood (similarity × 0.9, at least 0.9 similar)
- 0.8   neighborhood unknown, but the name is unique in the city
- 0.5   neighborhood unknown and the name exists in several neighborhoods (first kept)

Below 0.8 a listing goes to staff review (CLAUDE.md §8.5); neighborhood-only stays internal.
"""

from __future__ import annotations

import re
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.market_data.models import MarketCity, MarketNeighborhood, MarketStreet
from app.domains.market_data.normalize import STREET_TYPES, TITLE_ABBREVIATIONS
from app.integrations.itbi.layouts import normalize_text

REVIEW_BELOW = 0.8
_TYPES = {k: normalize_text(v) for k, v in STREET_TYPES.items()}
_TYPE_WORDS = set(_TYPES.values())
_TITLES = {k: normalize_text(v) for k, v in TITLE_ABBREVIATIONS.items() if k != "S"}


def canonical(name: str | None) -> str:
    """'R. Dr. Arnaldo, 1200 - ap 41' → 'RUA DOUTOR ARNALDO'."""
    text = normalize_text(name)
    text = re.split(r",|\s-\s|\bN[º°O]?\.?\s*\d", text)[0]
    words = re.sub(r"[^A-Z0-9 ]", " ", text).split()
    out: list[str] = []
    for i, word in enumerate(words):
        if i == 0 and word in _TYPES:
            out.append(_TYPES[word])
        elif word in _TITLES:
            out.append(_TITLES[word])
        else:
            out.append(word)
    while out and out[-1].isdigit():  # a trailing house number
        out.pop()
    return " ".join(out)


def without_type(name: str) -> str:
    words = name.split()
    return " ".join(words[1:]) if words and words[0] in _TYPE_WORDS else name


@dataclass(frozen=True, slots=True)
class StreetMatch:
    street_id: uuid.UUID | None
    neighborhood_id: uuid.UUID | None
    confidence: float
    how: str  # exact, no_type, similar, unique_in_city, ambiguous_in_city, neighborhood_only, none


@dataclass(slots=True)
class StreetIndex:
    """Every neighborhood and street of a city, by canonical name (loaded once per import)."""

    hoods: dict[str, uuid.UUID] = field(default_factory=dict)
    by_hood: dict[uuid.UUID, dict[str, uuid.UUID]] = field(default_factory=dict)
    by_hood_no_type: dict[uuid.UUID, dict[str, uuid.UUID]] = field(default_factory=dict)
    in_city: dict[str, list[tuple[uuid.UUID, uuid.UUID]]] = field(default_factory=dict)

    @classmethod
    async def load(cls, session: AsyncSession, city_slug: str = "sao-paulo") -> StreetIndex:
        index = cls()
        city_id = await session.scalar(select(MarketCity.id).where(MarketCity.slug == city_slug))
        if city_id is None:
            return index
        for hood_id, slug, name, aliases in await session.execute(
            select(
                MarketNeighborhood.id,
                MarketNeighborhood.slug,
                MarketNeighborhood.name,
                MarketNeighborhood.aliases,
            ).where(MarketNeighborhood.city_id == city_id)
        ):
            for key in (
                canonical(name),
                canonical(slug.replace("-", " ")),
                *map(canonical, aliases or []),
            ):
                if key:
                    index.hoods.setdefault(key, hood_id)
        city: dict[str, list[tuple[uuid.UUID, uuid.UUID]]] = defaultdict(list)
        for street_id, hood_id, name in await session.execute(
            select(MarketStreet.id, MarketStreet.neighborhood_id, MarketStreet.name).where(
                MarketStreet.city_id == city_id
            )
        ):
            key = canonical(name)
            index.by_hood.setdefault(hood_id, {})[key] = street_id
            index.by_hood_no_type.setdefault(hood_id, {}).setdefault(without_type(key), street_id)
            city[without_type(key)].append((street_id, hood_id))
        index.in_city = dict(city)
        return index

    def neighborhood(self, raw: str | None) -> uuid.UUID | None:
        return self.hoods.get(canonical(raw)) if raw else None

    def match(  # noqa: PLR0911 - one exit per confidence level, in order
        self, street_raw: str | None, neighborhood_raw: str | None
    ) -> StreetMatch:
        hood_id = self.neighborhood(neighborhood_raw)
        key = canonical(street_raw)
        if not key:
            how = "neighborhood_only" if hood_id else "none"
            return StreetMatch(None, hood_id, 0.0, how)
        bare = without_type(key)
        if hood_id is not None:
            streets = self.by_hood.get(hood_id, {})
            if key in streets:
                return StreetMatch(streets[key], hood_id, 1.0, "exact")
            no_type = self.by_hood_no_type.get(hood_id, {})
            if bare in no_type:
                return StreetMatch(no_type[bare], hood_id, 0.9, "no_type")
            best, score = None, 0.0
            for name, street_id in no_type.items():
                ratio = SequenceMatcher(None, bare, name).ratio()
                if ratio > score:
                    best, score = street_id, ratio
            if best is not None and score >= 0.9:
                return StreetMatch(best, hood_id, round(score * 0.9, 3), "similar")
        found = self.in_city.get(bare, [])
        if len(found) == 1:
            street_id, found_hood = found[0]
            return StreetMatch(
                street_id, found_hood, 0.8 if hood_id is None else 0.6, "unique_in_city"
            )
        if found:
            street_id, found_hood = found[0]
            return StreetMatch(street_id, found_hood, 0.5, "ambiguous_in_city")
        return StreetMatch(None, hood_id, 0.0, "neighborhood_only" if hood_id else "none")
