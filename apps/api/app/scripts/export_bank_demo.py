"""Exports the fictitious bank listings (Caixa fake adapter) as JSON for the web app's mock mode.

    uv run python -m app.scripts.export_bank_demo

Seeds the demo market inside a transaction on TEST_DATABASE_URL, runs the Caixa daily job twice
against the fake adapter (a first day with other prices and modalities, so the history has
changes; the second day drops the Rio listing, so one page shows the removed state), renders every
payload through the real service, writes apps/web/src/mocks/bank-listings-demo.json and rolls back.
Every listing is flagged is_demo.
"""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

import app.models  # noqa: F401 - registers every table
from app.core.db import Base, use_schema
from app.core.settings import REPO_ROOT, get_settings
from app.domains.bank_listings import service
from app.domains.bank_listings.models import BankListing, BankSource
from app.integrations.caixa.fake import FIXTURES, FakeCaixa
from app.jobs.caixa import daily
from app.scripts.seed_market_demo import seed_demo

OUTPUT = REPO_ROOT / "apps" / "web" / "src" / "mocks" / "bank-listings-demo.json"
FIRST_DAY = datetime(2026, 10, 14, 10, 0, tzinfo=UTC)
SECOND_DAY = datetime(2026, 11, 27, 10, 0, tzinfo=UTC)
LIST = (FIXTURES / "lista_demonstrativa.csv").read_bytes()


def _edited(edit: dict[str, tuple[str, str]], drop: frozenset[str] = frozenset()) -> bytes:
    out = []
    for raw in LIST.decode("latin-1").split("\r\n"):
        ext_id = raw.split(";")[0].strip()
        if ext_id in drop:
            continue
        old, new = edit.get(ext_id, ("", ""))
        out.append(raw.replace(old, new) if old else raw)
    return "\r\n".join(out).encode("latin-1")


def _dump(value: object) -> object:
    return json.loads(value.model_dump_json())  # type: ignore[attr-defined]


async def export(session: AsyncSession) -> dict[str, object]:
    settings = get_settings()
    await seed_demo(session)
    first = _edited(
        {
            "9000000000001": ("450.000,00", "470.000,00"),
            "9000000000004": ("Venda Direta Online", "Leilão SFI - Edital Único"),
        }
    )
    await daily(session, settings, FakeCaixa(list_data=first), now=FIRST_DAY)
    second = _edited({}, drop=frozenset({"9000000000007"}))
    await daily(session, settings, FakeCaixa(list_data=second), now=SECOND_DAY)

    cities = await service.list_cities(session)
    lists: dict[str, object] = {}
    for city in cities:
        page = await service.list_public(
            session, state=city.state, city_slug=city.slug, limit=60, now=SECOND_DAY
        )
        if page is not None:
            lists[f"{city.state}/{city.slug}"] = _dump(page)
    details: dict[str, object] = {}
    for listing in (await session.scalars(select(BankListing))).all():
        detail = await service.get_public(
            session, BankSource.CAIXA, listing.external_id, now=SECOND_DAY
        )
        if detail is not None:
            details[f"caixa/{listing.external_id}"] = _dump(detail)
    return {"cities": [_dump(c) for c in cities], "lists": lists, "details": details}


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
    print(f"Wrote the bank listings demo to {OUTPUT.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
