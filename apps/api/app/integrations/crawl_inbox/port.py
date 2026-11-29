"""Where crawl runs arrive from the crawl host (CLAUDE.md §8.3).

A run is a folder ``{run_id}/`` holding JSONL record files, downloaded images and a
``manifest.json`` written last: a folder without a manifest is still being written and is skipped.
The API only reads runs and deletes them after import; the crawl host only writes them.
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from app.integrations.base import IntegrationError

MANIFEST = "manifest.json"


class CrawlInboxError(IntegrationError):
    def __init__(self, detail: str) -> None:
        super().__init__("de coleta", detail)


class CrawlInboxPort(Protocol):
    async def ready_runs(self) -> list[str]:
        """Run folder names that have a manifest, oldest first."""
        ...

    async def read(self, run: str, path: str) -> bytes:
        """A file inside a run folder; paths outside the run are refused."""
        ...

    async def delete(self, run: str) -> None: ...

    async def runs_older_than(self, cutoff: datetime) -> list[str]:
        """Run folders (ready or not) last written before ``cutoff``."""
        ...
