"""python -m casvitta_crawl <command> — Casvitta's crawlers (CLAUDE.md §8.3).

    selfcheck                                   isolation check for this host
    probe --frontier FILE [--limit N]           agency homepages: robots, platform, sitemaps
    discover --portal NAME --frontier FILE      portal stock counts for target streets

Every live run needs the owner's go; CI never crawls. Runs are written to CRAWL_INBOX_DIR.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

from casvitta_crawl import __version__
from casvitta_crawl.agency_sites.probe import probe_sites
from casvitta_crawl.frontier import read_frontier
from casvitta_crawl.isolation import allowed_to_run
from casvitta_crawl.manifest import RunWriter
from casvitta_crawl.politeness import USER_AGENT, PoliteClient
from casvitta_crawl.portals import PORTALS, enabled, run_discovery


def _selfcheck() -> int:
    ok, found = allowed_to_run(os.environ)
    print(f"casvitta_crawl {__version__} · {USER_AGENT}")
    print(f"crawl inbox: {os.environ.get('CRAWL_INBOX_DIR', '(CRAWL_INBOX_DIR not set)')}")
    if found:
        print("API secrets on this host: " + ", ".join(found))
        if not ok:
            print("refusing to crawl here; run on the crawl host or set CRAWL_ALLOW_SHARED_HOST=1")
            return 2
        print("CRAWL_ALLOW_SHARED_HOST=1: continuing on a shared host")
    else:
        print("isolation ok: no API secrets in the environment")
    return 0


def _inbox() -> Path:
    return Path(os.environ.get("CRAWL_INBOX_DIR", "../../data/scrapes/crawl-inbox")).resolve()


def _caps() -> tuple[int, int]:
    return (
        int(os.environ.get("CRAWL_PAGES_PER_HOST_PER_DAY", "300")),
        int(os.environ.get("CRAWL_PAGES_PER_DAY", "5000")),
    )


async def _probe(args: argparse.Namespace) -> int:
    rows = read_frontier(args.frontier, args.limit)
    writer = RunWriter(
        _inbox(),
        source="agency_site_probe",
        kind="discovery",
        operator=args.operator,
        scope={"frontier": args.frontier.name, "sites": len(rows)},
    )
    per_host, total = _caps()
    async with PoliteClient(host_daily_cap=per_host, total_daily_cap=total) as client:
        stats = await probe_sites(rows, client, writer)
        writer.finish(
            pages_fetched=client.pages_total,
            pages_skipped_robots=client.skipped_robots,
            stopped_reason=stats.stopped_reason,
        )
    print(f"run {writer.run_id}: {stats.probed} sites {stats.statuses} -> {writer.folder}")
    return 0


async def _discover(args: argparse.Namespace) -> int:
    portal = PORTALS.get(args.portal)
    if portal is None:
        print(f"no parser for portal {args.portal!r} yet (built from saved fixture pages first)")
        return 2
    if not enabled(args.portal, os.environ):
        print(f"SCRAPER_PORTAL_{args.portal.upper()}_ENABLED=false: not running")
        return 2
    targets = read_frontier(args.frontier, args.limit)
    writer = RunWriter(
        _inbox(),
        source=f"portal_{args.portal}",
        kind="discovery",
        operator=args.operator,
        scope={"frontier": args.frontier.name, "streets": len(targets)},
    )
    per_host, total = _caps()
    async with PoliteClient(
        host_daily_cap=per_host, total_daily_cap=total, rules={portal.host: portal.rules}
    ) as client:
        stats = await run_discovery(portal, targets, client, writer)
        writer.finish(pages_fetched=client.pages_total, stopped_reason=stats.stopped_reason)
    print(f"run {writer.run_id}: {stats.pages} pages, {stats.observations} listings")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m casvitta_crawl")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("selfcheck")
    for name in ("probe", "discover"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--frontier", type=Path, required=True)
        cmd.add_argument("--limit", type=int)
        cmd.add_argument("--operator", default="claude_code")
        if name == "discover":
            cmd.add_argument("--portal", required=True)
    args = parser.parse_args(argv)
    if args.command == "selfcheck":
        return _selfcheck()
    ok, found = allowed_to_run(os.environ)
    if not ok:
        print("API secrets on this host (" + ", ".join(found) + "); see `selfcheck`")
        return 2
    return asyncio.run(_probe(args) if args.command == "probe" else _discover(args))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
