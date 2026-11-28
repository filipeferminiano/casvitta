"""Exports the Casvitta Viagens demo payloads as JSON for the web app's mock mode.

    uv run python -m app.scripts.export_travel_demo

Seeds the travel demo inside a transaction on TEST_DATABASE_URL, renders every payload through the
real service (so the JSON has the API's shape), writes apps/web/src/mocks/travel-demo.json and
rolls back. Demo content is flagged is_demo.
"""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import date

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

import app.models  # noqa: F401 - registers every table
from app.core.db import Base, use_schema
from app.core.settings import REPO_ROOT, get_settings
from app.domains.travel import service
from app.domains.travel.demo import seed_travel_demo

OUTPUT = REPO_ROOT / "apps" / "web" / "src" / "mocks" / "travel-demo.json"
# The demo clock (apps/web/src/mocks/clock.ts): Monday 16/11/2026.
DEMO_TODAY = date(2026, 11, 16)


def _dump(value: object) -> object:
    return json.loads(value.model_dump_json())  # type: ignore[attr-defined]


async def export(session: AsyncSession) -> dict[str, object]:
    settings = get_settings()
    await seed_travel_demo(session)
    home = await service.home(session, settings, DEMO_TODAY, include_demo=True)
    return {"home": _dump(home)}


async def main() -> int:
    settings = get_settings()
    engine = create_async_engine(settings.test_database_url)
    use_schema(engine, settings.database_schema)
    async with engine.connect() as conn:
        await conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{settings.database_schema}"'))
        await conn.run_sync(Base.metadata.create_all)
        await conn.commit()
        transaction = await conn.begin()
        async with AsyncSession(
            bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint"
        ) as session:
            payload = await export(session)
        await transaction.rollback()
    await engine.dispose()
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(f"Wrote the travel demo to {OUTPUT.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
