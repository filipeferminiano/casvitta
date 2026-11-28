"""Reference data for Casvitta Viagens: destinations (real geography only) and national peak dates.

    uv run python -m app.domains.travel.reference

`sync_reference` is idempotent (upsert by natural key) and runs on every deploy, in the demo seed
and in tests. It never touches curated content (access, regions, events) or is_demo. Destination
content is added by the demo seed (is_demo) or curated later; pages without content stay noindex.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.travel.models import Destination, DestinationKind, MacroRegion, PeakDate

K = DestinationKind
R = MacroRegion


@dataclass(frozen=True, slots=True)
class DestinationRef:
    state: str
    slug: str
    name: str
    kind: DestinationKind
    macro_region: MacroRegion
    timezone: str = "America/Sao_Paulo"


# The "Destinos por região" list on /viajar (VG2), in the board's order.
DESTINATIONS: tuple[DestinationRef, ...] = (
    DestinationRef("SP", "ubatuba", "Ubatuba", K.BEACH, R.SOUTHEAST),
    DestinationRef("SP", "ilhabela", "Ilhabela", K.BEACH, R.SOUTHEAST),
    DestinationRef("RJ", "paraty", "Paraty", K.BEACH, R.SOUTHEAST),
    DestinationRef("SP", "campos-do-jordao", "Campos do Jordão", K.MOUNTAIN, R.SOUTHEAST),
    DestinationRef("RJ", "buzios", "Búzios", K.BEACH, R.SOUTHEAST),
    DestinationRef("RS", "gramado", "Gramado", K.MOUNTAIN, R.SOUTH),
    DestinationRef("SC", "florianopolis", "Florianópolis", K.BEACH, R.SOUTH),
    DestinationRef("SC", "bombinhas", "Bombinhas", K.BEACH, R.SOUTH),
    DestinationRef("SC", "balneario-camboriu", "Balneário Camboriú", K.BEACH, R.SOUTH),
    DestinationRef(
        "PE", "porto-de-galinhas", "Porto de Galinhas", K.BEACH, R.NORTHEAST, "America/Recife"
    ),
    DestinationRef("AL", "maragogi", "Maragogi", K.BEACH, R.NORTHEAST, "America/Maceio"),
    DestinationRef("CE", "jericoacoara", "Jericoacoara", K.BEACH, R.NORTHEAST, "America/Fortaleza"),
    DestinationRef("BA", "trancoso", "Trancoso", K.BEACH, R.NORTHEAST, "America/Bahia"),
    DestinationRef("CE", "fortaleza", "Fortaleza", K.BEACH, R.NORTHEAST, "America/Fortaleza"),
    DestinationRef(
        "MS", "bonito", "Bonito", K.COUNTRYSIDE, R.MIDWEST_NORTH, "America/Campo_Grande"
    ),
    DestinationRef(
        "GO", "chapada-dos-veadeiros", "Chapada dos Veadeiros", K.COUNTRYSIDE, R.MIDWEST_NORTH
    ),
    DestinationRef("GO", "pirenopolis", "Pirenópolis", K.COUNTRYSIDE, R.MIDWEST_NORTH),
    DestinationRef(
        "PA", "alter-do-chao", "Alter do Chão", K.BEACH, R.MIDWEST_NORTH, "America/Santarem"
    ),
)


@dataclass(frozen=True, slots=True)
class PeakRef:
    key: str
    name: str
    year: int
    starts_on: date
    ends_on: date
    featured: bool = False


# 2026/27 and 2027 (VG2). Carnaval 2027: Tuesday 09/02; Semana Santa: Easter on 28/03/2027.
# Long weekends only where the holiday makes one (Tiradentes 2027 is a Wednesday: none).
PEAK_DATES: tuple[PeakRef, ...] = (
    PeakRef("reveillon", "Réveillon", 2027, date(2026, 12, 27), date(2027, 1, 2), featured=True),
    PeakRef("carnaval", "Carnaval", 2027, date(2027, 2, 5), date(2027, 2, 10), featured=True),
    PeakRef(
        "semana-santa", "Semana Santa", 2027, date(2027, 3, 26), date(2027, 3, 29), featured=True
    ),
    PeakRef(
        "ferias-de-julho",
        "Férias de julho",
        2027,
        date(2027, 7, 3),
        date(2027, 8, 1),
        featured=True,
    ),
    PeakRef("corpus-christi", "Corpus Christi", 2027, date(2027, 5, 27), date(2027, 5, 30)),
    PeakRef("independencia", "Independência", 2027, date(2027, 9, 4), date(2027, 9, 7)),
    PeakRef(
        "nossa-senhora-aparecida",
        "Nossa Senhora Aparecida",
        2027,
        date(2027, 10, 9),
        date(2027, 10, 12),
    ),
    PeakRef("finados", "Finados", 2027, date(2027, 10, 30), date(2027, 11, 2)),
    PeakRef(
        "proclamacao-da-republica",
        "Proclamação da República",
        2027,
        date(2027, 11, 13),
        date(2027, 11, 15),
    ),
)


async def sync_reference(session: AsyncSession) -> tuple[int, int]:
    """Upserts destinations and peak dates. Returns (destinations created, peak dates created)."""
    existing = {(d.state, d.slug): d for d in (await session.scalars(select(Destination))).all()}
    created_destinations = 0
    for position, ref in enumerate(DESTINATIONS):
        row = existing.get((ref.state, ref.slug))
        if row is None:
            row = Destination(state=ref.state, slug=ref.slug)
            session.add(row)
            created_destinations += 1
        row.name = ref.name
        row.kind = ref.kind
        row.macro_region = ref.macro_region
        row.timezone = ref.timezone
        row.position = position

    peaks = {(p.key, p.year): p for p in (await session.scalars(select(PeakDate))).all()}
    created_peaks = 0
    for peak_ref in PEAK_DATES:
        peak = peaks.get((peak_ref.key, peak_ref.year))
        if peak is None:
            peak = PeakDate(key=peak_ref.key, year=peak_ref.year)
            session.add(peak)
            created_peaks += 1
        peak.name = peak_ref.name
        peak.starts_on = peak_ref.starts_on
        peak.ends_on = peak_ref.ends_on
        peak.featured = peak_ref.featured
    await session.flush()
    return created_destinations, created_peaks


async def _main() -> int:
    import app.models  # noqa: F401, PLC0415 - registers every table
    from app.core.db import get_sessionmaker  # noqa: PLC0415

    async with get_sessionmaker()() as session:
        destinations, peaks = await sync_reference(session)
        await session.commit()
    print(f"travel reference: {destinations} destinations and {peaks} peak dates created")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
