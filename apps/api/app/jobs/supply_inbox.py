"""Imports crawl runs from the crawl inbox, and deletes old ones (CLAUDE.md §8.3-8.4).

    python -m app.jobs.supply_inbox list
    python -m app.jobs.supply_inbox import
    python -m app.jobs.supply_inbox purge

The worker runs the import every 30 minutes and the purge daily; this is for manual runs.
Prints counts and statuses, never records.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

import app.models  # noqa: F401 - every table, for foreign keys across domains
from app.core.logging import configure_logging
from app.core.settings import get_settings
from app.domains.supply import inbox
from app.domains.supply.importers import IMPORTERS
from app.integrations.registry import build_crawl_inbox


async def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.jobs.supply_inbox")
    parser.add_argument("command", choices=["list", "import", "purge"])
    args = parser.parse_args(argv)
    from app.core.db import get_sessionmaker  # noqa: PLC0415

    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    source = build_crawl_inbox(settings)
    if args.command == "list":
        runs = await source.ready_runs()
        print(f"{len(runs)} runs ready in {settings.crawl_inbox_dir}")
        for name in runs:
            print(name)
        return 0
    async with get_sessionmaker()() as session:
        if args.command == "purge":
            print(f"{await inbox.purge(session, source, settings)} runs deleted")
            return 0
        results = await inbox.import_ready(session, source, IMPORTERS, settings)
    for r in results:
        print(f"{r.run_id} {r.status.value}" + (f": {r.reason}" if r.reason else ""))
    return 0 if all(r.status.value == "ok" for r in results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1:])))
