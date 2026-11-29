"""Search Console demand and supply targets (SUP-1).

    python -m app.jobs.supply_demand sync        # API (GSC_ENABLED) or the fixture, then targets
    python -m app.jobs.supply_demand targets     # recompute targets only
    python -m app.jobs.supply_demand status

The worker runs `sync` daily. The CSV export is uploaded in the backoffice (BO32).
"""

from __future__ import annotations

import argparse
import asyncio
import sys

import app.models  # noqa: F401 - every table, for foreign keys across domains
from app.core.logging import configure_logging
from app.core.settings import get_settings
from app.domains.supply import demand, targets
from app.integrations.registry import build_search_console


async def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.jobs.supply_demand")
    parser.add_argument("command", choices=["sync", "targets", "status"])
    args = parser.parse_args(argv)
    from app.core.db import get_sessionmaker  # noqa: PLC0415

    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    async with get_sessionmaker()() as session:
        if args.command == "status":
            print((await targets.demand_status(session, settings)).model_dump_json(indent=2))
            return 0
        if args.command == "sync" and not demand.should_sync(settings):
            print("GSC_ENABLED is off in production: no sync (the fixture never runs there)")
        elif args.command == "sync":
            synced = await demand.sync(session, build_search_console(settings), settings)
            print(
                f"demand {synced.start}..{synced.end}: {synced.page_rows} page rows, "
                f"{synced.query_rows} query rows" + (" (backfill)" if synced.backfill else "")
            )
        result = await targets.recompute(session, settings)
    print(
        f"targets {result.window_start}..{result.window_end}: {result.pages} pages "
        f"({result.unresolved_pages} street pages unresolved), {result.created} created, "
        f"{result.updated} updated, {result.dropped} dropped"
    )
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1:])))
