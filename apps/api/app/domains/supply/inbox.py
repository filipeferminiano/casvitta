"""Imports crawl runs from the crawl inbox (CLAUDE.md §8.3-8.4).

Per run: the manifest is hashed (a run arriving twice is imported once), every file is checked
against its manifest hash, records go to the importer registered for the run's source, and the
degradation check runs before anything is written. Ok runs are deleted from the inbox at once;
degraded and failed runs stay for inspection until the retention period ends.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Protocol

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.settings import Settings
from app.core.time import utcnow
from app.domains.prospecting.models import ScrapeRun, ScrapeRunKind, ScrapeRunStatus
from app.domains.supply.manifest import CrawlManifest
from app.integrations.crawl_inbox.port import MANIFEST, CrawlInboxError, CrawlInboxPort

log = get_logger(__name__)

DEGRADED_DROP = 0.30  # §8.4: 30 points below the trailing average
HISTORY_RUNS = 10
MIN_ROWS_FOR_CHECK = 10

Record = dict[str, Any]


class RecordImporter(Protocol):
    """Writes one source's records. Registered by source name in ``importers``."""

    # Key fields for the degradation check (share of records where each is filled).
    fill_fields: tuple[str, ...]

    async def import_records(
        self, session: AsyncSession, run: ScrapeRun, records: list[Record]
    ) -> dict[str, int]:
        """Outcome counts; ``created``, ``matched``, ``review`` and ``skipped`` fill the run."""
        ...


@dataclass(frozen=True, slots=True)
class RunResult:
    run_id: str
    status: ScrapeRunStatus
    reason: str | None = None


def fill_rates(records: list[Record], fields: tuple[str, ...]) -> dict[str, float]:
    if not records:
        return dict.fromkeys(fields, 0.0)
    total = len(records)
    return {f: round(sum(_filled(r.get(f)) for r in records) / total, 3) for f in fields}


def _filled(value: object) -> bool:
    return value is not None and value not in ("", [], {})


def degradation(
    rates: Mapping[str, float], history: list[dict[str, float]], rows: int
) -> str | None:
    """Why a run looks broken, or None. Parsers fail silently into rows without key fields."""
    if rows < MIN_ROWS_FOR_CHECK or not rates:
        return None
    if all(v == 0.0 for v in rates.values()):
        return "nenhuma linha com os campos principais"
    for key, value in rates.items():
        past = [h[key] for h in history if key in h]
        if past:
            average = sum(past) / len(past)
            if average - value > DEGRADED_DROP:
                return f"{key}: {value:.0%} contra média de {average:.0%}"
    return None


async def _history(session: AsyncSession, source: str) -> list[dict[str, float]]:
    rows = await session.execute(
        select(ScrapeRun.fill_rates)
        .where(ScrapeRun.source == source, ScrapeRun.status == ScrapeRunStatus.OK)
        .order_by(ScrapeRun.started_at.desc())
        .limit(HISTORY_RUNS)
    )
    return [r for (r,) in rows if r]


def _legal_basis(settings: Settings, kind: ScrapeRunKind) -> str:
    if kind is ScrapeRunKind.PROSPECTING:
        return settings.scrape_legal_basis
    return settings.supply_legal_basis


def _parse_jsonl(data: bytes, path: str) -> list[Record]:
    out: list[Record] = []
    for number, line in enumerate(data.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise CrawlInboxError(f"{path}:{number} is not JSON") from exc
        if not isinstance(value, dict):
            raise CrawlInboxError(f"{path}:{number} is not an object")
        out.append(value)
    return out


def _fail(run: ScrapeRun, reason: str) -> None:
    run.status = ScrapeRunStatus.FAILED
    run.error = reason[:300]
    run.finished_at = utcnow()


class _RunFailed(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


async def _load_records(inbox: CrawlInboxPort, name: str, manifest: CrawlManifest) -> list[Record]:
    """Every records file of the run, each checked against its manifest hash."""
    records: list[Record] = []
    for item in manifest.files:
        try:
            data = await inbox.read(name, item.path)
        except CrawlInboxError as exc:
            raise _RunFailed(f"arquivo ausente: {item.path}") from exc
        if hashlib.sha256(data).hexdigest() != item.sha256:
            raise _RunFailed(f"arquivo não confere com o manifesto: {item.path}")
        if item.kind == "records":
            try:
                records.extend(_parse_jsonl(data, item.path))
            except CrawlInboxError as exc:
                raise _RunFailed(exc.detail) from exc
    return records


async def import_run(
    session: AsyncSession,
    inbox: CrawlInboxPort,
    name: str,
    importers: Mapping[str, RecordImporter],
    settings: Settings,
) -> RunResult:
    raw = await inbox.read(name, MANIFEST)
    digest = hashlib.sha256(raw).hexdigest()
    existing = await session.scalar(select(ScrapeRun).where(ScrapeRun.manifest_sha256 == digest))
    if existing is not None:
        return RunResult(str(existing.id), existing.status, "já importado")

    try:
        manifest = CrawlManifest.model_validate_json(raw)
    except ValidationError as exc:
        run = ScrapeRun(
            source="unknown",
            kind=ScrapeRunKind.SUPPLY,
            tool="unknown",
            operator="unknown",
            legal_basis=settings.supply_legal_basis,
            file_name=name,
            manifest_sha256=digest,
            started_at=utcnow(),
        )
        _fail(run, f"manifesto inválido: {exc.error_count()} erro(s)")
        session.add(run)
        await session.commit()
        return RunResult(str(run.id), run.status, run.error)

    run = ScrapeRun(
        id=manifest.run_id,
        source=manifest.source,
        kind=manifest.kind,
        tool=manifest.tool,
        tool_version=manifest.tool_version,
        operator=manifest.operator,
        scope=manifest.scope,
        parameters={
            **manifest.parameters,
            "pages_fetched": manifest.pages_fetched,
            "pages_skipped_robots": manifest.pages_skipped_robots,
            "stopped_reason": manifest.stopped_reason,
            "crawl_finished_at": manifest.finished_at.isoformat(),
        },
        legal_basis=_legal_basis(settings, manifest.kind),
        file_name=name,
        manifest_sha256=digest,
        started_at=manifest.started_at,
        status=ScrapeRunStatus.RUNNING,
    )
    if await session.get(ScrapeRun, manifest.run_id) is not None:
        return RunResult(str(manifest.run_id), ScrapeRunStatus.FAILED, "run_id repetido")
    session.add(run)

    importer = importers.get(manifest.source)
    try:
        if importer is None:
            raise _RunFailed(f"sem importador para a fonte {manifest.source}")
        records = await _load_records(inbox, name, manifest)
    except _RunFailed as failure:
        _fail(run, failure.reason)
        await session.commit()
        return RunResult(str(run.id), run.status, run.error)

    run.rows_read = len(records)
    run.fill_rates = fill_rates(records, importer.fill_fields)
    reason = degradation(run.fill_rates, await _history(session, run.source), len(records))
    if reason is not None:
        run.status = ScrapeRunStatus.DEGRADED
        run.error = reason
        run.finished_at = utcnow()
        await session.commit()
        log.warning("crawl_run_degraded", run=name, source=run.source, reason=reason)
        return RunResult(str(run.id), run.status, reason)

    outcomes = await importer.import_records(session, run, records)
    run.outcomes = dict(outcomes)
    run.rows_created = outcomes.get("created", 0)
    run.rows_matched = outcomes.get("matched", 0)
    run.rows_review = outcomes.get("review", 0)
    run.rows_skipped = outcomes.get("skipped", 0)
    run.status = ScrapeRunStatus.OK
    run.finished_at = utcnow()
    await session.commit()
    await inbox.delete(name)
    run.file_deleted_at = utcnow()
    await session.commit()
    log.info("crawl_run_imported", run=name, source=run.source, rows=run.rows_read)
    return RunResult(str(run.id), run.status)


async def import_ready(
    session: AsyncSession,
    inbox: CrawlInboxPort,
    importers: Mapping[str, RecordImporter],
    settings: Settings,
) -> list[RunResult]:
    """Every run with a manifest, oldest first. A broken run never stops the others."""
    results: list[RunResult] = []
    for name in await inbox.ready_runs():
        try:
            results.append(await import_run(session, inbox, name, importers, settings))
        except CrawlInboxError as exc:
            await session.rollback()
            log.warning("crawl_run_unreadable", run=name, detail=exc.detail)
            results.append(RunResult(name, ScrapeRunStatus.FAILED, exc.detail))
    return results


async def purge(session: AsyncSession, inbox: CrawlInboxPort, settings: Settings) -> int:
    """Deletes run folders past the retention period and records it on their runs."""
    cutoff = utcnow() - timedelta(days=settings.scrape_retention_days)
    old = await inbox.runs_older_than(cutoff)
    for name in old:
        await inbox.delete(name)
        runs = await session.execute(
            select(ScrapeRun).where(
                ScrapeRun.file_name == name, ScrapeRun.file_deleted_at.is_(None)
            )
        )
        for run in runs.scalars():
            run.file_deleted_at = utcnow()
    await session.commit()
    return len(old)
