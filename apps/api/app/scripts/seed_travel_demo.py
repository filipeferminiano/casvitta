"""Seeds the Casvitta Viagens demo (all is_demo) into the local database:

    uv run python -m app.scripts.seed_travel_demo

Destinations and peak dates, the demo content of Gramado, Ubatuba, Florianópolis and Porto de
Galinhas, and hosts of every kind with their stays. Refuses to run in production (rule 7).
"""

from __future__ import annotations

import asyncio
import sys

import app.models  # noqa: F401 - registers every table
from app.core.db import get_sessionmaker
from app.core.settings import get_settings
from app.domains.travel.demo import seed_travel_demo


async def main() -> int:
    if get_settings().app_env == "production":
        print("The travel demo never goes to production.", file=sys.stderr)
        return 1
    async with get_sessionmaker()() as session:
        await seed_travel_demo(session)
        await session.commit()
    print("Travel demo seeded.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
