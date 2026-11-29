"""Persists neighborhoods, streets and buildings with stable slugs, and the cleaned transactions.

Entities are never deleted by a refresh: a slug, once published, keeps resolving. When a building's
display name (and so its slug) or its neighborhood changes, the old slug is kept as a redirect.
"""

from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.market_data.clean import CleanRow
from app.domains.market_data.locate import (
    NeighborhoodResolver,
    canonical_neighborhood,
    looks_like_building,
)
from app.domains.market_data.models import (
    ItbiLocationReview,
    ItbiTransaction,
    MarketBuilding,
    MarketNeighborhood,
    MarketNeighborhoodAdjacency,
    MarketSlugRedirect,
    MarketStreet,
    PropertyKind,
    SlugEntity,
)
from app.domains.market_data.normalize import (
    building_display_name,
    building_key,
    building_slug,
    canonical_building_key,
    display_preference,
    has_numeric_suffix,
    mode,
    street_display_name,
    street_identity,
    street_slug,
    unique_slug,
)
from app.domains.market_data.seeds import NeighborhoodSeed, guess_preposition

Place = MarketStreet | MarketBuilding
BUILDING_KINDS = frozenset({PropertyKind.APARTMENT, PropertyKind.FLAT})
INSERT_BATCH = 1_000


@dataclass(slots=True)
class LocatedRow:
    row: CleanRow
    neighborhood_slug: str | None
    neighborhood_id: uuid.UUID | None = None
    street_id: uuid.UUID | None = None
    building_id: uuid.UUID | None = None


@dataclass(slots=True)
class PlaceIndex:
    neighborhoods: dict[str, MarketNeighborhood] = field(default_factory=dict)
    streets: dict[tuple[uuid.UUID, str], MarketStreet] = field(default_factory=dict)
    buildings: dict[str, MarketBuilding] = field(default_factory=dict)


async def sync_neighborhoods(
    session: AsyncSession,
    city_id: uuid.UUID,
    seeds: Sequence[NeighborhoodSeed],
    resolver: NeighborhoodResolver,
    used_slugs: set[str],
) -> dict[str, MarketNeighborhood]:
    """Curated seeds always; learned neighborhoods once they have cleaned rows."""
    existing = {
        n.slug: n
        for n in await session.scalars(
            select(MarketNeighborhood).where(MarketNeighborhood.city_id == city_id)
        )
    }
    aliases_by_slug: dict[str, set[str]] = defaultdict(set)
    for alias, slug in resolver.alias_to_slug.items():
        aliases_by_slug[slug].add(alias)
    seeded = {s.slug: s for s in seeds}
    for slug in sorted(set(seeded) | (used_slugs & resolver.learned)):
        seed = seeded.get(slug)
        neighborhood = existing.get(slug)
        if neighborhood is None:
            neighborhood = MarketNeighborhood(
                city_id=city_id,
                slug=slug,
                name=seed.name if seed else resolver.names[slug],
                zone=seed.zone if seed else None,
                wave=seed.wave if seed else None,
                # Wave 1 starts indexable; everything else waits for a person to flip it.
                is_indexable=bool(seed and seed.wave == 1),
                preposition=(seed.preposition if seed else None)
                or guess_preposition(seed.name if seed else resolver.names[slug]),
                is_auto=seed is None,
                aliases=[],
            )
            session.add(neighborhood)
            existing[slug] = neighborhood
        elif seed:  # keep curated fields current; never touch is_indexable after creation
            neighborhood.name = seed.name
            neighborhood.preposition = seed.preposition or guess_preposition(seed.name)
            neighborhood.zone = seed.zone
            neighborhood.wave = seed.wave
        neighborhood.aliases = sorted(aliases_by_slug.get(slug, set()))
    await session.flush()

    for seed in seeds:
        for neighbor in seed.neighbors:
            a, b = existing[seed.slug].id, existing[neighbor].id
            for left, right in ((a, b), (b, a)):
                await session.execute(
                    insert(MarketNeighborhoodAdjacency)
                    .values(neighborhood_id=left, neighbor_id=right)
                    .on_conflict_do_nothing()
                )
    return existing


async def sync_streets(
    session: AsyncSession,
    city_id: uuid.UUID,
    neighborhoods: dict[str, MarketNeighborhood],
    rows: Sequence[LocatedRow],
) -> dict[tuple[uuid.UUID, str], MarketStreet]:
    """One street per neighborhood × street identity; every source spelling maps to it.

    The returned dict is keyed by (neighborhood id, source spelling). Streets stored before
    identities existed ('avenida-sao-luis' and 'avenida-sao-luis-2') are merged into the one
    without the suffix; the other slug becomes a redirect.
    """
    groups: dict[tuple[uuid.UUID, str], list[MarketStreet]] = defaultdict(list)
    for s in await session.scalars(select(MarketStreet).where(MarketStreet.city_id == city_id)):
        groups[(s.neighborhood_id, street_identity(s.name_key))].append(s)
    existing: dict[tuple[uuid.UUID, str], MarketStreet] = {}
    canonical: dict[tuple[uuid.UUID, str], MarketStreet] = {}
    retired: list[tuple[Place, Place]] = []
    taken: dict[uuid.UUID, set[str]] = defaultdict(set)
    for (neighborhood_id, identity), group in groups.items():
        survivor = min(group, key=_survivor_rank)
        survivor.name = min((s.name for s in group), key=display_preference)
        canonical[(neighborhood_id, identity)] = survivor
        for s in group:
            existing[(neighborhood_id, s.name_key)] = survivor
            taken[neighborhood_id].add(s.slug)  # retired slugs stay reserved as redirects
            if s is not survivor:
                retired.append((s, survivor))
    if retired:
        await _retire(session, city_id, SlugEntity.STREET, retired)
    needed = sorted(
        {
            (neighborhoods[r.neighborhood_slug].id, r.row.street_key)
            for r in rows
            if r.neighborhood_slug and r.row.street_key
        },
        key=lambda pair: (str(pair[0]), pair[1]),
    )
    for neighborhood_id, key in needed:
        if (neighborhood_id, key) in existing:
            continue
        identity = street_identity(key)
        if (neighborhood_id, identity) in canonical:  # a new spelling of a known street
            existing[(neighborhood_id, key)] = canonical[(neighborhood_id, identity)]
            continue
        name = street_display_name(key)
        street = MarketStreet(
            city_id=city_id,
            neighborhood_id=neighborhood_id,
            name_key=key,
            name=name,
            slug=unique_slug(street_slug(name), taken[neighborhood_id]),
        )
        session.add(street)
        existing[(neighborhood_id, key)] = street
        canonical[(neighborhood_id, identity)] = street
    await session.flush()
    return existing


def _survivor_rank(entity: MarketStreet | MarketBuilding) -> tuple[bool, int, str]:
    """Of duplicates, keep the slug without a collision suffix, then the shortest."""
    return (has_numeric_suffix(entity.slug, entity.name), len(entity.slug), entity.slug)


async def _retire(
    session: AsyncSession,
    city_id: uuid.UUID,
    entity_type: SlugEntity,
    retired: Sequence[tuple[Place, Place]],
) -> None:
    """Merge each (duplicate, survivor): the duplicate's slug (and any redirect that pointed at
    it) now 301s to the survivor; buildings move to the surviving street; then it is deleted.

    Transactions and stats are derived and rebuilt later in the same run.
    """
    for old, survivor in retired:
        await session.execute(
            update(MarketSlugRedirect)
            .where(MarketSlugRedirect.entity_type == entity_type)
            .where(MarketSlugRedirect.entity_id == old.id)
            .values(entity_id=survivor.id)
        )
        if entity_type == SlugEntity.STREET:
            await session.execute(
                update(MarketBuilding)
                .where(MarketBuilding.street_id == old.id)
                .values(street_id=survivor.id)
                .execution_options(synchronize_session=False)
            )
        await _redirect(session, city_id, entity_type, survivor.id, old.neighborhood_id, old.slug)
        await session.delete(old)
    await session.flush()


async def _redirect(  # noqa: PLR0917
    session: AsyncSession,
    city_id: uuid.UUID,
    entity_type: SlugEntity,
    entity_id: uuid.UUID,
    parent_id: uuid.UUID,
    old_slug: str,
) -> None:
    """old_slug under parent now resolves to entity_id (an older redirect of it is repointed)."""
    await session.execute(
        insert(MarketSlugRedirect)
        .values(
            city_id=city_id,
            entity_type=entity_type,
            entity_id=entity_id,
            parent_id=parent_id,
            old_slug=old_slug,
        )
        .on_conflict_do_update(
            index_elements=["entity_type", "parent_id", "old_slug"],
            set_={"entity_id": entity_id},
        )
    )


async def sync_buildings(
    session: AsyncSession,
    city_id: uuid.UUID,
    neighborhoods: dict[str, MarketNeighborhood],
    streets: dict[tuple[uuid.UUID, str], MarketStreet],
    rows: Sequence[LocatedRow],
) -> dict[str, MarketBuilding]:
    """Group apartment/flat rows by block + street identity + number; name, neighborhood and
    year by vote. One named condominium listed under several numbers of the same block (same name,
    same construction year) is one building.

    The returned dict maps every grouping key of this run to its building. Duplicates stored
    before (one per source spelling) are merged into the survivor and their slugs redirect.
    """
    groups: dict[str, list[LocatedRow]] = defaultdict(list)
    for located in rows:
        r = located.row
        if r.kind in BUILDING_KINDS and r.street_number and r.street_key:
            groups[building_key(r.block, r.street_key, r.street_number)].append(located)

    taken: dict[uuid.UUID, set[str]] = defaultdict(set)
    existing = await _stored_buildings(session, city_id, taken)
    retired: list[tuple[Place, Place]] = []

    resolved = [g for g in (_resolve(k, m, neighborhoods, streets) for k, m in groups.items()) if g]
    # Several numbers of one named condominium: the group with most sales leads.
    clusters: dict[tuple[Any, ...], list[_Group]] = defaultdict(list)
    for g in resolved:
        cluster = (
            (g.neighborhood.id, g.block, g.name, g.year)
            if g.named and g.year is not None
            else (g.key,)
        )
        clusters[cluster].append(g)

    out: dict[str, MarketBuilding] = {}
    for members in (clusters[c] for c in sorted(clusters, key=str)):
        members.sort(key=lambda g: (-len(g.rows), g.key))
        known = [existing[g.key] for g in members if g.key in existing]
        building = min(known, key=_survivor_rank) if known else None
        # The page keeps the address of the building that survives (Copan stays on Ipiranga).
        lead = next((g for g in members if existing.get(g.key) is building), members[0])
        if building is None:
            building = MarketBuilding(
                city_id=city_id,
                neighborhood_id=lead.neighborhood.id,
                street_id=lead.street.id,
                building_key=lead.key,
                street_number=lead.number,
                name=lead.name,
                has_named_reference=lead.named,
                slug=_new_slug(lead, taken),
                construction_year=lead.year,
            )
            session.add(building)
        else:
            for other in known:
                if other is not building:
                    retired.append((other, building))
            await _update_building(session, city_id, building, lead, taken)
        for g in members:
            out[g.key] = building
    if retired:
        await _retire(session, city_id, SlugEntity.BUILDING, retired)
    await session.flush()
    return out


async def _stored_buildings(
    session: AsyncSession, city_id: uuid.UUID, taken: dict[uuid.UUID, set[str]]
) -> dict[str, MarketBuilding]:
    """Stored buildings by canonical key. Several under one key (one per source spelling, from
    before street identities) are merged first, before any survivor takes over a canonical key
    that a duplicate still holds. Every stored slug stays reserved in ``taken``."""
    stored: dict[str, list[MarketBuilding]] = defaultdict(list)
    for b in await session.scalars(select(MarketBuilding).where(MarketBuilding.city_id == city_id)):
        stored[canonical_building_key(b.building_key)].append(b)
    existing: dict[str, MarketBuilding] = {}
    retired: list[tuple[Place, Place]] = []
    for key, same in stored.items():
        survivor = min(same, key=_survivor_rank)
        existing[key] = survivor
        for b in same:
            taken[b.neighborhood_id].add(b.slug)
            if b is not survivor:
                retired.append((b, survivor))
    if retired:
        await _retire(session, city_id, SlugEntity.BUILDING, retired)
    return existing


@dataclass(slots=True)
class _Group:
    key: str
    rows: list[LocatedRow]
    neighborhood: MarketNeighborhood
    street: MarketStreet
    block: str
    number: int
    name: str
    named: bool
    year: int | None


def _resolve(
    key: str,
    members: list[LocatedRow],
    neighborhoods: dict[str, MarketNeighborhood],
    streets: dict[tuple[uuid.UUID, str], MarketStreet],
) -> _Group | None:
    votes = Counter(m.neighborhood_slug for m in members if m.neighborhood_slug)
    if not votes:
        return None
    slug_vote = sorted(votes.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    neighborhood = neighborhoods[slug_vote]
    first = members[0].row
    if first.street_number is None:  # grouped only rows with a number; keeps mypy honest
        return None
    street = streets[(neighborhood.id, first.street_key)]
    references = Counter(m.row.reference_raw for m in members if m.row.reference_raw)
    # Building names that spilled over into the Bairro column count as references too.
    references.update(
        m.row.neighborhood_raw
        for m in members
        if m.row.neighborhood_raw
        and looks_like_building(canonical_neighborhood(m.row.neighborhood_raw))
    )
    name, named = building_display_name(references, street.name, first.street_number)
    return _Group(
        key=key,
        rows=members,
        neighborhood=neighborhood,
        street=street,
        block=first.block,
        number=first.street_number,
        name=name,
        named=named,
        year=mode(m.row.construction_year for m in members),
    )


def _new_slug(group: _Group, taken: dict[uuid.UUID, set[str]]) -> str:
    return building_slug(
        group.name,
        named=group.named,
        street_name=group.street.name,
        street_number=group.number,
        taken=taken[group.neighborhood.id],
    )


async def _update_building(
    session: AsyncSession,
    city_id: uuid.UUID,
    building: MarketBuilding,
    lead: _Group,
    taken: dict[uuid.UUID, set[str]],
) -> None:
    moved = building.neighborhood_id != lead.neighborhood.id
    renamed = building.name != lead.name
    # A bare collision suffix ('edificio-ana-maria-2') becomes a descriptive slug.
    suffixed = lead.named and has_numeric_suffix(building.slug, lead.name)
    if moved or renamed or suffixed:
        await _redirect(
            session,
            city_id,
            SlugEntity.BUILDING,
            building.id,
            building.neighborhood_id,
            building.slug,
        )
        building.neighborhood_id = lead.neighborhood.id
        building.name = lead.name
        building.has_named_reference = lead.named
        building.slug = _new_slug(lead, taken)
    building.building_key = lead.key
    building.street_id = lead.street.id
    building.street_number = lead.number
    building.construction_year = lead.year


def attach_ids(
    rows: Sequence[LocatedRow],
    neighborhoods: dict[str, MarketNeighborhood],
    streets: dict[tuple[uuid.UUID, str], MarketStreet],
    buildings: dict[str, MarketBuilding],
) -> None:
    for located in rows:
        r = located.row
        if not located.neighborhood_slug:
            continue
        neighborhood = neighborhoods[located.neighborhood_slug]
        located.neighborhood_id = neighborhood.id
        street = streets.get((neighborhood.id, r.street_key))
        located.street_id = street.id if street else None
        if r.kind in BUILDING_KINDS and r.street_number:
            building = buildings.get(building_key(r.block, r.street_key, r.street_number))
            located.building_id = building.id if building else None


async def replace_transactions(
    session: AsyncSession, city_id: uuid.UUID, rows: Sequence[LocatedRow]
) -> None:
    """Derived table: rebuilt on every run."""
    await session.execute(delete(ItbiTransaction).where(ItbiTransaction.city_id == city_id))
    for start in range(0, len(rows), INSERT_BATCH):
        batch = rows[start : start + INSERT_BATCH]
        await session.execute(
            insert(ItbiTransaction).values(
                [
                    {
                        "city_id": city_id,
                        "row_hash": located.row.row_hash,
                        "neighborhood_id": located.neighborhood_id,
                        "street_id": located.street_id,
                        "building_id": located.building_id,
                        "kind": located.row.kind,
                        "transaction_date": located.row.transaction_date,
                        "payment_month": located.row.payment_month,
                        "value_cents": located.row.value_cents,
                        "tax_base_cents": located.row.tax_base_cents,
                        "built_area_m2": located.row.built_area_m2,
                        "price_m2_cents": located.row.price_m2_cents,
                        "financing_type_code": located.row.financing_type_code,
                        "financed_value_cents": located.row.financed_value_cents,
                        "construction_year": located.row.construction_year,
                        "under_declared": located.row.under_declared,
                        "price_outlier": located.row.price_outlier,
                        "bundled_parking": located.row.bundled_parking,
                    }
                    for located in batch
                ]
            )
        )


async def store_review(
    session: AsyncSession, run_id: uuid.UUID, rows: Sequence[LocatedRow]
) -> list[tuple[str, str, int]]:
    counts = Counter((r.row.cep, r.row.street_key) for r in rows if not r.neighborhood_slug)
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    for (cep, street), count in ranked:
        session.add(
            ItbiLocationReview(run_id=run_id, cep=cep, street=street[:120], row_count=count)
        )
    await session.flush()
    return [(cep, street, count) for (cep, street), count in ranked]
