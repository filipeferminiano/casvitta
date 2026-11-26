"""Finds the CRECI that companies with "CRECI pendente" publish on their own websites.

    python -m app.jobs.creci_websites [--limit 500] [--concurrency 8]

For each prospect without a CRECI number that has a website record (the domain of its Receita
e-mail) and no `creci_candidate` record yet: reads the site (see
app/domains/prospecting/creci_finder.py) and stores a candidate for staff review, or a "not found"
record so the site is not read again. Real websites only with PROSPECT_WEB_FETCH_ENABLED=true;
otherwise the sandbox fixture answers. Resumable: re-running skips what was already looked up.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import dataclass

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

import app.models  # noqa: F401 - every table, for foreign keys across domains
from app.core.logging import configure_logging, get_logger
from app.core.settings import get_settings
from app.core.time import utcnow
from app.domains.prospecting import creci_finder
from app.domains.prospecting.models import EnrichmentRecord, EnrichmentReview, Prospect
from app.integrations.registry import build_web_pages
from app.integrations.web_pages.port import WebPage, WebPagesPort

log = get_logger(__name__)

BATCH = 50


@dataclass(frozen=True, slots=True)
class Pending:
    prospect: Prospect
    domain: str


async def pending(session: AsyncSession, limit: int) -> list[Pending]:
    website = EnrichmentRecord.__table__.alias("website")
    looked = select(EnrichmentRecord.id).where(
        EnrichmentRecord.prospect_id == Prospect.id,
        EnrichmentRecord.field == creci_finder.FIELD,
    )
    rows = await session.execute(
        select(Prospect, website.c.value)
        .join(website, website.c.prospect_id == Prospect.id)
        .where(
            Prospect.creci_number.is_(None),
            Prospect.suppressed_at.is_(None),
            website.c.field == "website",
            website.c.review_status != EnrichmentReview.REJECTED.value,
            ~exists(looked),
        )
        .order_by(Prospect.created_at)
        .limit(limit)
    )
    seen: set[str] = set()
    out: list[Pending] = []
    for prospect, value in rows:
        domain = str(value).strip().lower().removeprefix("https://").removeprefix("http://")
        domain = domain.removeprefix("www.").split("/")[0]
        if prospect.id in seen or not domain:
            continue
        seen.add(prospect.id)
        out.append(Pending(prospect, domain))
    return out


async def _look(
    web: WebPagesPort, item: Pending, gate: asyncio.Semaphore
) -> tuple[Pending, list[WebPage], list[str]]:
    async with gate:
        pages, tried = await creci_finder.look_up(web, item.domain)
    return item, pages, tried


async def run(
    session: AsyncSession, web: WebPagesPort, *, limit: int, concurrency: int
) -> dict[str, int]:
    counts = {"looked_up": 0, "found": 0, "unreachable": 0}
    gate = asyncio.Semaphore(concurrency)
    remaining = limit
    while remaining > 0:
        items = await pending(session, min(BATCH, remaining))
        if not items:
            break
        results = await asyncio.gather(*(_look(web, item, gate) for item in items))
        now = utcnow()
        for item, pages, tried in results:
            rec = creci_finder.record_for(item.prospect, pages, tried, now)
            session.add(rec)
            counts["looked_up"] += 1
            counts["found"] += bool(rec.value.get("found"))
            counts["unreachable"] += not pages
        await session.commit()
        remaining -= len(items)
        log.info("creci_websites_progress", **counts)
    return counts


async def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.jobs.creci_websites")
    parser.add_argument("--limit", type=int, default=100_000)
    parser.add_argument("--concurrency", type=int, default=8)
    args = parser.parse_args(argv)
    from app.core.db import get_sessionmaker  # noqa: PLC0415

    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    web = build_web_pages(settings)
    async with get_sessionmaker()() as session:
        counts = await run(session, web, limit=args.limit, concurrency=args.concurrency)
    close = getattr(web, "aclose", None)
    if close is not None:
        await close()
    log.info("creci_websites_done", internet=web.calls_internet, **counts)
    print(
        f"{counts['looked_up']} sites, {counts['found']} with a CRECI, "
        f"{counts['unreachable']} unreachable"
    )
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1:])))
