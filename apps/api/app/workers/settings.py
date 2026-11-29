"""arq worker entry point: arq app.workers.settings.WorkerSettings

Jobs (AI generation, WhatsApp sends, ad sync, weekly reports) are registered in ``functions``
as they are built.

``indexnow_submit``: enqueue it with the absolute URLs of pages that were published, changed or
unpublished (listing pages on the marketplace and on the broker's landing host).
"""

from __future__ import annotations

from typing import Any, ClassVar

from arq import cron
from arq.connections import RedisSettings

from app.core.logging import configure_logging, get_logger
from app.core.settings import get_settings
from app.domains.seo.service import submit_urls
from app.integrations.registry import Integrations, build_integrations

log = get_logger(__name__)


async def ping(_ctx: dict[str, Any]) -> str:
    return "pong"


async def indexnow_submit(ctx: dict[str, Any], urls: list[str]) -> int:
    integrations: Integrations = ctx["integrations"]
    result = await submit_urls(integrations.search_index, urls, get_settings().indexnow_root_domain)
    if result.skipped:
        log.warning("indexnow_skipped_urls", urls=result.skipped)
    return result.submitted


async def itbi_refresh(ctx: dict[str, Any], city: str = "sao-paulo") -> dict[str, Any]:
    """Monthly ITBI refresh: download (ITBI_HTTP_ENABLED) or read the folder, rebuild, notify."""
    from app.core.db import get_sessionmaker  # noqa: PLC0415 - worker-only imports
    from app.workers.itbi import refresh_city, source_for  # noqa: PLC0415

    settings = get_settings()
    integrations: Integrations = ctx["integrations"]
    async with get_sessionmaker()() as session:
        result = await refresh_city(
            session,
            city,
            source_for(settings, city),
            settings.itbi_persist_raw,
            settings,
            integrations.search_index,
        )
    return {k: v for k, v in result.report.items() if k != "excluded_by_tab"}


async def check_custom_domains(ctx: dict[str, Any]) -> int:
    """Daily DNS and certificate check of every connected custom domain (06h São Paulo)."""
    from app.core.db import get_sessionmaker  # noqa: PLC0415 - worker-only imports
    from app.domains.pages.domains import check_all  # noqa: PLC0415

    integrations: Integrations = ctx["integrations"]
    async with get_sessionmaker()() as session:
        return await check_all(session, integrations.domains, get_settings(), integrations.email)


async def travel_calendar_sync(ctx: dict[str, Any]) -> dict[str, int]:
    """Every 15 min: hosts' iCal calendars (Airbnb, Booking…) and expired 24 h request holds."""
    from app.core.db import get_sessionmaker  # noqa: PLC0415 - worker-only imports
    from app.core.time import today_local, utcnow  # noqa: PLC0415
    from app.domains.travel.calendar import run_sync  # noqa: PLC0415

    integrations: Integrations = ctx["integrations"]
    async with get_sessionmaker()() as session:
        result = await run_sync(session, integrations.ical, today=today_local(), now=utcnow())
    log.info("travel_calendar_sync", **result)
    return result


async def scrape_import_file(
    _ctx: dict[str, Any], path: str, query: str | None = None, kit_job_id: str | None = None
) -> dict[str, Any]:
    """Imports one Google Maps kit CSV from SCRAPE_DIR into prospects (CLAUDE.md §8.5)."""
    from app.core.crypto import FieldCipher  # noqa: PLC0415 - worker-only imports
    from app.core.db import get_sessionmaker  # noqa: PLC0415
    from app.domains.prospecting import scrape_import  # noqa: PLC0415
    from app.integrations.scrapes.maps_kit import MapsKitCsv  # noqa: PLC0415

    settings = get_settings()
    target = scrape_import.in_scrape_dir(settings, path)
    meta = scrape_import.RunMeta(operator="worker", query=query, kit_job_id=kit_job_id)
    async with get_sessionmaker()() as session:
        run = await scrape_import.import_file(
            session, FieldCipher.from_settings(settings), settings, MapsKitCsv(), target, meta
        )
    return {"run": str(run.id), "status": run.status.value, "outcomes": run.outcomes}


async def scrape_purge(ctx: dict[str, Any]) -> int:
    """Daily: deletes raw crawl files past SCRAPE_RETENTION_DAYS."""
    from pathlib import Path  # noqa: PLC0415 - worker-only imports

    from app.core.db import get_sessionmaker  # noqa: PLC0415
    from app.domains.prospecting import scrape_import  # noqa: PLC0415

    settings = get_settings()
    async with get_sessionmaker()() as session:
        return await scrape_import.purge_files(session, settings, Path(settings.scrape_dir))


async def supply_inbox_import(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    """Every 30 minutes: imports crawl runs that arrived in the crawl inbox (CLAUDE.md §8.3)."""
    from app.core.db import get_sessionmaker  # noqa: PLC0415 - worker-only imports
    from app.domains.supply import inbox  # noqa: PLC0415
    from app.domains.supply.importers import IMPORTERS  # noqa: PLC0415
    from app.integrations.registry import build_crawl_inbox  # noqa: PLC0415

    settings = get_settings()
    async with get_sessionmaker()() as session:
        results = await inbox.import_ready(
            session, build_crawl_inbox(settings), IMPORTERS, settings
        )
    return [{"run": r.run_id, "status": r.status.value, "reason": r.reason} for r in results]


async def supply_inbox_purge(ctx: dict[str, Any]) -> int:
    """Daily: deletes crawl-inbox runs past SCRAPE_RETENTION_DAYS."""
    from app.core.db import get_sessionmaker  # noqa: PLC0415 - worker-only imports
    from app.domains.supply import inbox  # noqa: PLC0415
    from app.integrations.registry import build_crawl_inbox  # noqa: PLC0415

    settings = get_settings()
    async with get_sessionmaker()() as session:
        return await inbox.purge(session, build_crawl_inbox(settings), settings)


async def supply_demand_sync(ctx: dict[str, Any]) -> dict[str, Any]:
    """Daily: Search Console demand (GSC_ENABLED; fixture otherwise), then the targets."""
    from app.core.db import get_sessionmaker  # noqa: PLC0415 - worker-only imports
    from app.domains.supply import demand, targets  # noqa: PLC0415
    from app.integrations.registry import build_search_console  # noqa: PLC0415

    settings = get_settings()
    async with get_sessionmaker()() as session:
        if not demand.should_sync(settings):
            # Production without GSC_ENABLED: never the fixture; targets from the uploaded CSV.
            result = await targets.recompute(session, settings)
            return {"synced": False, "targets_created": result.created}
        synced = await demand.sync(session, build_search_console(settings), settings)
        result = await targets.recompute(session, settings)
    return {
        "synced": True,
        "end": synced.end.isoformat(),
        "page_rows": synced.page_rows,
        "query_rows": synced.query_rows,
        "targets_created": result.created,
        "targets_dropped": result.dropped,
    }


async def startup(ctx: dict[str, Any]) -> None:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    ctx["integrations"] = build_integrations(settings)
    log.info("worker_started")


class WorkerSettings:
    functions: ClassVar[list[Any]] = [
        ping,
        indexnow_submit,
        itbi_refresh,
        check_custom_domains,
        scrape_import_file,
        scrape_purge,
        supply_inbox_import,
        supply_inbox_purge,
        supply_demand_sync,
        travel_calendar_sync,
    ]
    cron_jobs: ClassVar[list[Any]] = [
        cron(check_custom_domains, hour={9}, minute={0}),
        cron(scrape_purge, hour={7}, minute={30}),
        cron(supply_inbox_import, minute={5, 35}),
        cron(supply_inbox_purge, hour={7}, minute={40}),
        cron(supply_demand_sync, hour={9}, minute={20}),  # 06h20 in São Paulo
        cron(travel_calendar_sync, minute={0, 15, 30, 45}),
    ]
    on_startup = startup
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
