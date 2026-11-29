"""CSV of every street and building slug that now redirects: old_url, action, new_url, reason.

    uv run python -m app.scripts.slug_redirect_report > slug-redirects.csv

Reads DATABASE_URL (read-only). Run it after the first ITBI refresh with street identities: that
run merges the duplicates stored before (one record per source spelling) and gives named
buildings with a bare '-2' a descriptive slug, writing each change to market_slug_redirects.
"""

from __future__ import annotations

import asyncio
import csv
import re
import sys

from sqlalchemy import select

import app.models  # noqa: F401 - registers every table
from app.core.db import get_engine, get_sessionmaker
from app.core.settings import get_settings
from app.domains.market_data.models import (
    MarketBuilding,
    MarketCity,
    MarketNeighborhood,
    MarketSlugRedirect,
    MarketStreet,
    SlugEntity,
)
from app.domains.market_data.normalize import street_slug
from app.domains.market_data.service import building_path, street_path

SITE = "https://casvitta.com.br"


def action_and_reason(
    entity_type: SlugEntity, old_slug: str, current: MarketStreet | MarketBuilding
) -> tuple[str, str]:
    """A rename keeps the record (a namesake: the slug gains the address); a merge removes it."""
    base = street_slug(current.name)
    if (
        entity_type == SlugEntity.BUILDING
        and re.fullmatch(rf"{re.escape(base)}-\d+", old_slug)
        and current.slug.startswith(f"{base}-")
        and not re.fullmatch(rf"{re.escape(base)}-\d+", current.slug)
    ):
        return "rename", "different building sharing a name: slug now carries its address"
    if entity_type == SlugEntity.STREET:
        return "merge", "same street under another spelling in the ITBI source"
    return "merge", "same building: another spelling of its street, or another number of its block"


async def main() -> None:
    get_settings()
    factory = get_sessionmaker()
    writer = csv.writer(sys.stdout)
    writer.writerow(["old_url", "action", "new_url", "reason"])
    async with factory() as session:
        cities = {c.id: c.slug for c in await session.scalars(select(MarketCity))}
        neighborhoods = {
            n.id: (cities[n.city_id], n.slug)
            for n in await session.scalars(select(MarketNeighborhood))
        }
        redirects = (
            await session.scalars(
                select(MarketSlugRedirect)
                .where(MarketSlugRedirect.entity_type.in_([SlugEntity.STREET, SlugEntity.BUILDING]))
                .order_by(MarketSlugRedirect.entity_type, MarketSlugRedirect.old_slug)
            )
        ).all()
        for r in redirects:
            current: MarketStreet | MarketBuilding | None = (
                await session.get(MarketStreet, r.entity_id)
                if r.entity_type == SlugEntity.STREET
                else await session.get(MarketBuilding, r.entity_id)
            )
            if current is None:
                continue
            city, old_parent = neighborhoods[r.parent_id]
            _, parent = neighborhoods[current.neighborhood_id]
            path = street_path if r.entity_type == SlugEntity.STREET else building_path
            action, reason = action_and_reason(r.entity_type, r.old_slug, current)
            writer.writerow(
                [
                    f"{SITE}{path(city, old_parent, r.old_slug)}",
                    action,
                    f"{SITE}{path(city, parent, current.slug)}",
                    reason,
                ]
            )
    await get_engine().dispose()


if __name__ == "__main__":
    asyncio.run(main())
