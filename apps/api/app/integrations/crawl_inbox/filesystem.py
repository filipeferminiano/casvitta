"""Crawl inbox on a local folder: development, tests and crawls run on this machine."""

from __future__ import annotations

import shutil
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from app.integrations.crawl_inbox.port import MANIFEST, CrawlInboxError


class FilesystemCrawlInbox:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).resolve()

    def _run_dir(self, run: str) -> Path:
        if not run or run != Path(run).name or run.startswith("."):
            raise CrawlInboxError(f"invalid run name {run!r}")
        return self.root / run

    def _runs(self) -> list[Path]:
        if not self.root.is_dir():
            return []
        return sorted(
            (p for p in self.root.iterdir() if p.is_dir() and not p.name.startswith(".")),
            key=lambda p: p.stat().st_mtime,
        )

    async def ready_runs(self) -> list[str]:
        return [p.name for p in self._runs() if (p / MANIFEST).is_file()]

    async def read(self, run: str, path: str) -> bytes:
        relative = PurePosixPath(path)
        if relative.is_absolute() or ".." in relative.parts or not relative.parts:
            raise CrawlInboxError(f"path outside the run: {path!r}")
        target = self._run_dir(run).joinpath(*relative.parts)
        try:
            return target.read_bytes()
        except OSError as exc:
            raise CrawlInboxError(f"missing {run}/{path}") from exc

    async def delete(self, run: str) -> None:
        shutil.rmtree(self._run_dir(run), ignore_errors=True)

    async def runs_older_than(self, cutoff: datetime) -> list[str]:
        limit = cutoff.astimezone(UTC).timestamp()
        return [p.name for p in self._runs() if p.stat().st_mtime < limit]
