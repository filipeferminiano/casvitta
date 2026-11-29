"""Discovery (SUP-2): work lists for the crawl host and the platform ranking.

    python -m app.jobs.supply_discovery portals-frontier   # target streets for portal counts
    python -m app.jobs.supply_discovery probe-frontier [--limit 500]  # agency sites to probe
    python -m app.jobs.supply_discovery platforms          # ranking, 70 % coverage cut

Frontier files go to CRAWL_OUTBOX_DIR/frontier/. Results come back through the crawl inbox
(python -m app.jobs.supply_inbox import). Prints counts, never contacts.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

import app.models  # noqa: F401 - every table, for foreign keys across domains
from app.core.logging import configure_logging
from app.core.settings import get_settings
from app.domains.supply.discovery import frontier


async def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.jobs.supply_discovery")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("portals-frontier")
    probe = sub.add_parser("probe-frontier")
    probe.add_argument("--limit", type=int, default=500)
    sub.add_parser("platforms")
    args = parser.parse_args(argv)
    from app.core.db import get_sessionmaker  # noqa: PLC0415

    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    async with get_sessionmaker()() as session:
        if args.command == "portals-frontier":
            rows = await frontier.target_streets(session)
            path = frontier.write_frontier(settings, "portals", rows)
            print(f"{len(rows)} target streets -> {path}")
        elif args.command == "probe-frontier":
            rows = await frontier.probe_list(session, settings, limit=args.limit)
            path = frontier.write_frontier(settings, "probe", rows)
            with_stock = sum(1 for r in rows if r["est_listings"])
            print(f"{len(rows)} agency sites ({with_stock} with portal stock) -> {path}")
        else:
            ranking = await frontier.platform_ranking(session, settings)
            if not ranking:
                print("no agency sites probed yet: run probe-frontier, the crawler, then import")
                return 0
            print(
                f"{'platform':<28} {'agencies':>8} {'listings':>8} {'share':>7} {'cum':>7}  build"
            )
            for r in ranking:
                print(
                    f"{r.platform:<28} {r.agencies:>8} {r.est_listings:>8} "
                    f"{r.share:>7.1%} {r.cumulative:>7.1%}  {'yes' if r.build_parser else ''}"
                )
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1:])))
