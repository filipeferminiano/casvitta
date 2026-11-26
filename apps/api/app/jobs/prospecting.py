"""Prospecting background jobs, run as a Cloud Run Job (no always-on worker).

    python -m app.jobs.prospecting nightly [--force]   # 03h and 12h (retry), Cloud Scheduler
    python -m app.jobs.prospecting rescore-all          # backfill: a full score run now
    python -m app.jobs.prospecting rescore <prospect_id>

`nightly` is idempotent and resumable:
1. links sign-ups to their prospect records (e-mail matches; CRECI matches happen at sign-up);
2. enriches new prospects (never enriched) and refreshes the rest monthly, in chunks with a cursor
   saved in job_runs; a failed run continues from its cursor the next time;
3. runs scoring unless a run already succeeded today (São Paulo), or --force.
Two runs never overlap (Postgres advisory lock). See docs/runbooks/prospecting-jobs.md.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import FieldCipher
from app.core.logging import configure_logging, get_logger
from app.core.settings import Settings, get_settings
from app.core.time import TZ, utcnow
from app.domains.prospecting import enrichment, handoff, scorer
from app.domains.prospecting.events import EventType
from app.domains.prospecting.models import (
    JobRun,
    JobRunStatus,
    Prospect,
    ProspectEvent,
    ScoreRun,
    ScoreRunStatus,
)
from app.integrations.places.port import PlacesPort

log = get_logger(__name__)

NIGHTLY = "prospecting_nightly"
LOCK_KEY = 4_250_817_021  # pg advisory lock id for the nightly job
CHUNK = 100
REFRESH_DAYS = 30


def _today_start(now: datetime) -> datetime:
    local = now.astimezone(TZ)
    return local.replace(hour=0, minute=0, second=0, microsecond=0)


async def _resume_cursor(session: AsyncSession, now: datetime) -> str | None:
    """Cursor of today's last failed nightly run, if any."""
    last = (
        await session.execute(
            select(JobRun)
            .where(JobRun.name == NIGHTLY, JobRun.started_at >= _today_start(now))
            .order_by(JobRun.started_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if last is not None and last.status == JobRunStatus.FAILED:
        value = last.cursor.get("after_id")
        return str(value) if value else None
    return None


async def _due_for_enrichment(
    session: AsyncSession, now: datetime, after_id: uuid.UUID | None
) -> list[Prospect]:
    last_enriched = (
        select(ProspectEvent.prospect_id, func.max(ProspectEvent.created_at).label("at"))
        .where(ProspectEvent.type == EventType.ENRICHED.value)
        .group_by(ProspectEvent.prospect_id)
        .subquery()
    )
    query = (
        select(Prospect)
        .outerjoin(last_enriched, last_enriched.c.prospect_id == Prospect.id)
        .where(
            Prospect.suppressed_at.is_(None),
            or_(
                last_enriched.c.at.is_(None),
                last_enriched.c.at < now - timedelta(days=REFRESH_DAYS),
            ),
        )
        .order_by(Prospect.id)
        .limit(CHUNK)
    )
    if after_id is not None:
        query = query.where(Prospect.id > after_id)
    return list((await session.execute(query)).scalars())


async def enrich_due(
    session: AsyncSession, job: JobRun, places: PlacesPort | None, now: datetime
) -> int:
    after = job.cursor.get("after_id")
    after_id = uuid.UUID(after) if after else None
    total = 0
    while True:
        batch = await _due_for_enrichment(session, now, after_id)
        if not batch:
            return total
        for prospect in batch:
            await enrichment.enrich(
                session, prospect, enrichment.sources_for(prospect, places), now
            )
            total += 1
        after_id = batch[-1].id
        job.cursor = {**job.cursor, "after_id": str(after_id)}
        job.details = {**job.details, "enriched": total}
        await session.commit()


async def scored_today(session: AsyncSession, now: datetime) -> bool:
    count = (
        await session.execute(
            select(func.count()).where(
                and_(
                    ScoreRun.status == ScoreRunStatus.SUCCEEDED,
                    ScoreRun.started_at >= _today_start(now),
                )
            )
        )
    ).scalar_one()
    return bool(count)


async def nightly(
    session: AsyncSession,
    settings: Settings,
    places: PlacesPort | None,
    *,
    force: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    now = now or utcnow()
    got = (
        await session.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": LOCK_KEY})
    ).scalar_one()
    if not got:
        log.warning("prospecting_nightly_already_running")
        return {"skipped": "already_running"}
    try:
        cursor = await _resume_cursor(session, now)
        job = JobRun(
            name=NIGHTLY,
            status=JobRunStatus.RUNNING,
            cursor={"after_id": cursor} if cursor else {},
            details={"resumed": cursor is not None},
            started_at=now,
        )
        session.add(job)
        await session.commit()
        job_id = job.id
        try:
            linked = await handoff.reconcile(session, FieldCipher.from_settings(settings))
            job.details = {**job.details, "linked": linked}
            await session.commit()
            await enrich_due(session, job, places, now)
            if force or not await scored_today(session, now):
                run = await scorer.run_scores(session, trigger="nightly", now=now)
                job.details = {
                    **job.details,
                    "score_run_id": str(run.id),
                    "scored": run.scored_count,
                }
            else:
                job.details = {**job.details, "score_run": "already_today"}
            job.status = JobRunStatus.SUCCEEDED
            job.finished_at = utcnow()
            await session.commit()
        except Exception as exc:
            await session.rollback()
            failed = await session.get(JobRun, job_id)
            if failed is not None:
                failed.status = JobRunStatus.FAILED
                failed.error = type(exc).__name__
                failed.finished_at = utcnow()
                await session.commit()
            raise
        return dict(job.details)
    finally:
        await session.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": LOCK_KEY})
        await session.commit()


async def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.jobs.prospecting")
    sub = parser.add_subparsers(dest="command", required=True)
    night = sub.add_parser("nightly")
    night.add_argument("--force", action="store_true")
    sub.add_parser("rescore-all")
    one = sub.add_parser("rescore")
    one.add_argument("prospect_id", type=uuid.UUID)
    args = parser.parse_args(argv)

    from app.core.db import get_sessionmaker  # noqa: PLC0415
    from app.integrations.registry import build_integrations  # noqa: PLC0415

    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    integrations = build_integrations(settings)
    async with get_sessionmaker()() as session:
        if args.command == "nightly":
            result = await nightly(session, settings, integrations.places, force=args.force)
        elif args.command == "rescore-all":
            run = await scorer.run_scores(session, trigger="backfill")
            result = {"score_run_id": str(run.id), "scored": run.scored_count}
        else:
            score = await scorer.rescore_one(session, None, args.prospect_id)
            await session.commit()
            result = {"priority": score.priority if score else None}
    log.info("prospecting_job_done", command=args.command, **result)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1:])))
