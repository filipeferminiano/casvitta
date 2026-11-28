"""Daily sync of Caixa's sale list (bank-owned properties).

    python -m app.jobs.caixa daily [--details N]

Cloud Run Job, daily at 07h São Paulo (the list is regenerated around 22h). Downloads one file
(``Lista_imoveis_geral.csv``, ~8 MB), applies it (diff events, delistings), locates new listings,
reads up to CAIXA_DETAIL_BUDGET detail pages and values listings in covered cities. Without
CAIXA_HTTP_ENABLED it reads the fictitious fixture (listings flagged is_demo).

Two runs never overlap (Postgres advisory lock). A block from the portal (403, 429, captcha,
robots.txt) stops the run: what was read is kept and nothing is retried. See
docs/runbooks/bank-listings.md.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

import app.models  # noqa: F401 - every table, for foreign keys across domains
from app.core.logging import configure_logging, get_logger
from app.core.settings import Settings, get_settings
from app.core.time import TZ, utcnow
from app.domains.bank_listings import sync
from app.domains.bank_listings.models import BankSource
from app.domains.bank_listings.service import JOB_NAME
from app.domains.market_data.valuation import ValuationRules
from app.domains.prospecting.models import JobRun, JobRunStatus
from app.integrations.caixa.parse import CaixaFormatError, parse_list
from app.integrations.caixa.port import CaixaBlocked, CaixaSource

log = get_logger(__name__)
LOCK_KEY = 4_250_817_031  # pg advisory lock id for the Caixa daily job


async def daily(
    session: AsyncSession,
    settings: Settings,
    source: CaixaSource,
    *,
    detail_budget: int | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    now = now or utcnow()
    got = (
        await session.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": LOCK_KEY})
    ).scalar_one()
    if not got:
        log.warning("caixa_daily_already_running")
        return {"skipped": "already_running"}
    job = JobRun(name=JOB_NAME, status=JobRunStatus.RUNNING, details={}, started_at=now)
    session.add(job)
    await session.commit()
    job_id = job.id
    report = sync.DailyReport()
    try:
        raw = await source.sale_list()
        parsed = parse_list(raw.data)
        report.list = await sync.apply_list(
            session,
            parsed,
            source=BankSource.CAIXA,
            day=now.astimezone(TZ).date(),
            is_demo=source.is_demo,
            last_modified=raw.last_modified,
            max_change_pct=settings.caixa_max_count_change_pct,
        )
        await session.commit()
        if not report.list.applied:
            log.error("caixa_list_not_applied", **report.list.as_dict())
        report.located = await sync.locate_pending(session)
        await session.commit()
        budget = settings.caixa_detail_budget if detail_budget is None else detail_budget
        report.details = await sync.fetch_details(session, source, budget)
        await session.commit()
        report.valued = await sync.value_pending(session, ValuationRules.from_settings(settings))
        job.details = report.as_dict()
        job.status = JobRunStatus.SUCCEEDED if report.list.applied else JobRunStatus.FAILED
        job.error = None if report.list.applied else report.list.reason
        job.finished_at = utcnow()
        await session.commit()
    except Exception as exc:
        await session.rollback()
        failed = await session.get(JobRun, job_id)
        if failed is not None:
            failed.status = JobRunStatus.FAILED
            detail = getattr(exc, "detail", "") or str(exc)
            failed.error = f"{type(exc).__name__}: {detail}"[:300]
            failed.details = report.as_dict()
            failed.finished_at = utcnow()
            await session.commit()
        if isinstance(exc, CaixaFormatError):
            log.error("caixa_format_changed", detail=str(exc))
        if isinstance(exc, CaixaBlocked):
            log.error("caixa_blocked", detail=exc.detail)
        raise
    finally:
        await session.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": LOCK_KEY})
        await session.commit()
        await source.aclose()
    return report.as_dict()


async def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.jobs.caixa")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("daily")
    run.add_argument("--details", type=int, default=None, help="detail pages (default: budget)")
    args = parser.parse_args(argv)

    from app.core.db import get_sessionmaker  # noqa: PLC0415
    from app.integrations.registry import build_caixa  # noqa: PLC0415

    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    async with get_sessionmaker()() as session:
        result = await daily(session, settings, build_caixa(settings), detail_budget=args.details)
    log.info("caixa_job_done", command=args.command, **result)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1:])))
