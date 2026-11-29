"""Imports a crawl file into prospects, and deletes old raw files (CLAUDE.md §8.5).

    python -m app.jobs.scrape_import maps ../../data/scrapes/<run>.csv \
        --query "imobiliária São Paulo" --area "São Paulo, SP" --kit-job-id <id> \
        [--operator claude_code] [--keep-file]
    python -m app.jobs.scrape_import purge

The kit runs separately (tools/google-maps-scraper-kit, see docs/runbooks/scraping.md); this job
only reads its CSV. Prints counts, never rows.
"""

from __future__ import annotations

import argparse
import asyncio
import subprocess
import sys
from pathlib import Path

import app.models  # noqa: F401 - every table, for foreign keys across domains
from app.core.crypto import FieldCipher
from app.core.logging import configure_logging, get_logger
from app.core.settings import get_settings
from app.domains.prospecting import scrape_import
from app.integrations.scrapes.maps_kit import MapsKitCsv

log = get_logger(__name__)

KIT = Path(__file__).resolve().parents[4] / "tools" / "google-maps-scraper-kit"


def kit_version() -> str | None:
    """Tag and commit of the pinned kit, e.g. "v2.3.2 e370d0c"."""
    try:
        out = subprocess.run(  # noqa: S603 - fixed git arguments
            ["git", "-C", str(KIT), "describe", "--tags", "--always", "--long"],  # noqa: S607
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip()[:80] or None


async def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.jobs.scrape_import")
    sub = parser.add_subparsers(dest="command", required=True)
    maps = sub.add_parser("maps", help="import a google-maps-scraper-kit CSV")
    maps.add_argument("file", type=Path)
    maps.add_argument("--query")
    maps.add_argument("--area", default="São Paulo, SP")
    maps.add_argument("--kit-job-id")
    maps.add_argument("--operator", default="claude_code")
    maps.add_argument("--param", action="append", default=[], help="key=value, kept on the run")
    maps.add_argument("--keep-file", action="store_true")
    sub.add_parser("purge", help="delete raw files past the retention period")
    args = parser.parse_args(argv)
    from app.core.db import get_sessionmaker  # noqa: PLC0415

    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    async with get_sessionmaker()() as session:
        if args.command == "purge":
            deleted = await scrape_import.purge_files(session, settings, Path(settings.scrape_dir))
            print(f"{deleted} raw files deleted")
            return 0
        meta = scrape_import.RunMeta(
            operator=args.operator,
            query=args.query,
            area=args.area,
            parameters=dict(p.split("=", 1) for p in args.param if "=" in p),
            tool_version=kit_version(),
            kit_job_id=args.kit_job_id,
        )
        run = await scrape_import.import_file(
            session,
            FieldCipher.from_settings(settings),
            settings,
            MapsKitCsv(),
            args.file,
            meta,
            delete_file=not args.keep_file,
        )
    log.info("scrape_imported", run=str(run.id), status=run.status.value, outcomes=run.outcomes)
    print(
        f"run {run.id} {run.status.value}: {run.rows_read} read, {run.rows_created} created, "
        f"{run.rows_matched} matched, {run.rows_review} to review, {run.rows_skipped} skipped"
    )
    print(f"outcomes {run.outcomes} fill {run.fill_rates}")
    if run.error:
        print(f"reason: {run.error}")
    return 0 if run.status.value == "ok" else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1:])))
