"""Crawl-inbox import (CLAUDE.md §8.3-8.4) on run folders written by the tests; no crawling."""

from __future__ import annotations

import hashlib
import json
import os
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings import Settings
from app.core.time import utcnow
from app.domains.prospecting.models import ScrapeRun, ScrapeRunKind, ScrapeRunStatus
from app.domains.supply import inbox
from app.domains.supply.manifest import CrawlManifest
from app.integrations.crawl_inbox.filesystem import FilesystemCrawlInbox
from app.integrations.crawl_inbox.port import CrawlInboxError

SETTINGS = Settings()
REPO = Path(__file__).resolve().parents[3]
CRAWLER_FIXTURE = REPO / "tools" / "scrapers" / "tests" / "fixtures" / "manifest_v1.json"


class RecordingImporter:
    fill_fields = ("price_cents", "area_m2", "street_raw")

    def __init__(self) -> None:
        self.calls: list[list[dict[str, Any]]] = []

    async def import_records(
        self, session: AsyncSession, run: ScrapeRun, records: list[dict[str, Any]]
    ) -> dict[str, int]:
        self.calls.append(records)
        return {"created": len(records) - 1, "skipped": 1}


def _record(i: int, *, full: bool = True) -> dict[str, Any]:
    return {
        "source_url": f"https://imobiliaria-ficticia.example/imovel/{i}",
        "price_cents": 69_000_000 + i if full else None,
        "area_m2": 68 if full else None,
        "street_raw": "R. Domingos de Morais" if full else "",
    }


def write_run(
    root: Path,
    records: list[dict[str, Any]],
    *,
    source: str = "agency_site",
    run_id: uuid.UUID | None = None,
    tamper: bool = False,
) -> str:
    run_id = run_id or uuid.uuid4()
    folder = root / str(run_id)
    folder.mkdir(parents=True)
    body = "".join(json.dumps(r) + "\n" for r in records).encode()
    (folder / "records-0001.jsonl").write_bytes(body + (b"\n" if tamper else b""))
    now = datetime.now(UTC)
    manifest = {
        "version": 1,
        "run_id": str(run_id),
        "kind": "supply",
        "source": source,
        "tool": "casvitta_crawl",
        "tool_version": "0.1.0 test",
        "operator": "claude_code",
        "scope": {"domains": ["imobiliaria-ficticia.example"]},
        "parameters": {},
        "started_at": (now - timedelta(minutes=5)).isoformat(),
        "finished_at": now.isoformat(),
        "stopped_reason": None,
        "pages_fetched": len(records),
        "pages_skipped_robots": 0,
        "files": [
            {
                "path": "records-0001.jsonl",
                "sha256": hashlib.sha256(body).hexdigest(),
                "bytes": len(body),
                "kind": "records",
                "records": len(records),
            }
        ],
    }
    (folder / "manifest.json").write_text(json.dumps(manifest))
    return str(run_id)


@pytest.fixture
def box(tmp_path: Path) -> FilesystemCrawlInbox:
    return FilesystemCrawlInbox(tmp_path)


async def test_an_ok_run_is_imported_once_and_its_folder_deleted(
    session: AsyncSession, box: FilesystemCrawlInbox, tmp_path: Path
) -> None:
    importer = RecordingImporter()
    name = write_run(tmp_path, [_record(i) for i in range(3)])
    manifest_bytes = (tmp_path / name / "manifest.json").read_bytes()

    [result] = await inbox.import_ready(session, box, {"agency_site": importer}, SETTINGS)

    assert result.status is ScrapeRunStatus.OK
    run = await session.get(ScrapeRun, uuid.UUID(name))
    assert run is not None
    assert run.kind is ScrapeRunKind.SUPPLY
    assert (run.rows_read, run.rows_created, run.rows_skipped) == (3, 2, 1)
    assert run.fill_rates == {"price_cents": 1.0, "area_m2": 1.0, "street_raw": 1.0}
    assert run.legal_basis == SETTINGS.supply_legal_basis
    assert run.scope == {"domains": ["imobiliaria-ficticia.example"]}
    assert run.manifest_sha256 == hashlib.sha256(manifest_bytes).hexdigest()
    assert run.file_deleted_at is not None
    assert not (tmp_path / name).exists()
    assert len(importer.calls) == 1

    # The same run arriving again is not imported twice.
    write_run(tmp_path, [_record(i) for i in range(3)], run_id=uuid.UUID(name))
    (tmp_path / name / "manifest.json").write_bytes(manifest_bytes)
    [again] = await inbox.import_ready(session, box, {"agency_site": importer}, SETTINGS)
    assert again.reason == "já importado"
    assert len(importer.calls) == 1


async def test_a_file_that_does_not_match_its_hash_fails_the_run(
    session: AsyncSession, box: FilesystemCrawlInbox, tmp_path: Path
) -> None:
    importer = RecordingImporter()
    name = write_run(tmp_path, [_record(1)], tamper=True)

    [result] = await inbox.import_ready(session, box, {"agency_site": importer}, SETTINGS)

    assert result.status is ScrapeRunStatus.FAILED
    assert result.reason == "arquivo não confere com o manifesto: records-0001.jsonl"
    assert importer.calls == []
    assert (tmp_path / name).exists()  # kept for inspection until the retention period


async def test_a_source_without_importer_fails_clearly(
    session: AsyncSession, box: FilesystemCrawlInbox, tmp_path: Path
) -> None:
    write_run(tmp_path, [_record(1)], source="portal_ficticio")

    [result] = await inbox.import_ready(session, box, {}, SETTINGS)

    assert result.status is ScrapeRunStatus.FAILED
    assert result.reason == "sem importador para a fonte portal_ficticio"


async def test_an_invalid_manifest_is_recorded_as_a_failed_run(
    session: AsyncSession, box: FilesystemCrawlInbox, tmp_path: Path
) -> None:
    folder = tmp_path / "broken"
    folder.mkdir()
    (folder / "manifest.json").write_text(json.dumps({"version": 2}))

    [result] = await inbox.import_ready(session, box, {}, SETTINGS)

    assert result.status is ScrapeRunStatus.FAILED
    assert result.reason is not None and result.reason.startswith("manifesto inválido")
    run = await session.scalar(select(ScrapeRun).where(ScrapeRun.file_name == "broken"))
    assert run is not None and run.source == "unknown"


async def test_a_run_with_empty_key_fields_is_degraded_and_imports_nothing(
    session: AsyncSession, box: FilesystemCrawlInbox, tmp_path: Path
) -> None:
    importer = RecordingImporter()
    for _ in range(3):
        write_run(tmp_path, [_record(i) for i in range(12)])
        await inbox.import_ready(session, box, {"agency_site": importer}, SETTINGS)
    healthy_calls = len(importer.calls)
    rows = [_record(i, full=i < 4) for i in range(12)]  # 33 % filled vs 100 % before
    write_run(tmp_path, rows)

    [result] = await inbox.import_ready(session, box, {"agency_site": importer}, SETTINGS)

    assert result.status is ScrapeRunStatus.DEGRADED
    assert result.reason == "price_cents: 33% contra média de 100%"
    assert len(importer.calls) == healthy_calls


async def test_a_folder_without_manifest_is_still_being_written(
    session: AsyncSession, box: FilesystemCrawlInbox, tmp_path: Path
) -> None:
    (tmp_path / "in-progress").mkdir()
    (tmp_path / "in-progress" / "records-0001.jsonl").write_text("{}\n")

    assert await inbox.import_ready(session, box, {}, SETTINGS) == []


async def test_paths_outside_the_run_are_refused(box: FilesystemCrawlInbox, tmp_path: Path) -> None:
    (tmp_path / "secret.txt").write_text("x")
    (tmp_path / "run").mkdir()
    for path in ("../secret.txt", "/etc/passwd", ""):
        with pytest.raises(CrawlInboxError):
            await box.read("run", path)
    with pytest.raises(CrawlInboxError):
        await box.read("..", "secret.txt")


async def test_purge_deletes_old_runs_and_records_it(
    session: AsyncSession, box: FilesystemCrawlInbox, tmp_path: Path
) -> None:
    name = write_run(tmp_path, [_record(1)], tamper=True)
    await inbox.import_ready(session, box, {"agency_site": RecordingImporter()}, SETTINGS)
    fresh = write_run(tmp_path, [_record(2)])
    old = time.time() - (SETTINGS.scrape_retention_days + 1) * 86_400
    os.utime(tmp_path / name, (old, old))

    assert await inbox.purge(session, box, SETTINGS) == 1

    assert not (tmp_path / name).exists()
    assert (tmp_path / fresh).exists()
    run = await session.get(ScrapeRun, uuid.UUID(name))
    assert run is not None and run.file_deleted_at is not None
    assert run.file_deleted_at <= utcnow()


def test_degradation_needs_enough_rows_and_a_history() -> None:
    low = {"price_cents": 0.2}
    assert inbox.degradation(low, [{"price_cents": 0.9}], rows=5) is None
    assert inbox.degradation(low, [], rows=50) is None
    assert inbox.degradation(low, [{"price_cents": 0.9}], rows=50) is not None
    assert inbox.degradation({"price_cents": 0.0}, [], rows=50) == (
        "nenhuma linha com os campos principais"
    )


def test_the_crawler_manifest_fixture_matches_the_api_contract() -> None:
    manifest = CrawlManifest.model_validate_json(CRAWLER_FIXTURE.read_text())
    assert manifest.version == 1
    assert manifest.files
