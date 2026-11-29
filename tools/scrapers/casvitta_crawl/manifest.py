"""Writes one run folder for the crawl inbox: JSONL records, images, then manifest.json last.

The API reads the same shape (apps/api/app/domains/supply/manifest.py, version 1) and imports a
folder only once its manifest exists, so a run is never read half-written.
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from casvitta_crawl import __version__

MANIFEST = "manifest.json"
RECORDS_PER_FILE = 5_000
Kind = Literal["prospecting", "supply", "discovery"]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


class RunWriter:
    def __init__(
        self,
        inbox: Path,
        *,
        source: str,
        kind: Kind,
        operator: str,
        scope: dict[str, Any] | None = None,
        parameters: dict[str, Any] | None = None,
        tool: str = "casvitta_crawl",
        tool_version: str | None = None,
        run_id: uuid.UUID | None = None,
    ) -> None:
        self.run_id = run_id or uuid.uuid4()
        self.folder = Path(inbox) / str(self.run_id)
        self.folder.mkdir(parents=True, exist_ok=False)
        self.source = source
        self.kind = kind
        self.operator = operator
        self.scope = scope or {}
        self.parameters = parameters or {}
        self.tool = tool
        self.tool_version = tool_version or __version__
        self.started_at = datetime.now(UTC)
        self._records: list[tuple[str, int]] = []  # (file, lines)
        self._images: list[str] = []
        self._current: tuple[str, int] | None = None
        self._finished = False

    def add_record(self, record: dict[str, Any]) -> None:
        if self._current is None or self._current[1] >= RECORDS_PER_FILE:
            name = f"records-{len(self._records) + 1:04d}.jsonl"
            self._records.append((name, 0))
            self._current = self._records[-1]
        name, lines = self._records[-1]
        with (self.folder / name).open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        self._records[-1] = (name, lines + 1)
        self._current = self._records[-1]

    def add_image(self, name: str, data: bytes) -> str:
        """Stores an image under images/; returns its path relative to the run."""
        safe = PurePosixPath(name).name
        if not safe or safe.startswith("."):
            raise ValueError(f"invalid image name {name!r}")
        relative = f"images/{safe}"
        target = self.folder / "images" / safe
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(data)
        self._images.append(relative)
        return relative

    def finish(
        self,
        *,
        pages_fetched: int = 0,
        pages_skipped_robots: int = 0,
        stopped_reason: str | None = None,
    ) -> Path:
        if self._finished:
            raise RuntimeError("run already finished")
        files: list[dict[str, Any]] = []
        for name, lines in self._records:
            path = self.folder / name
            files.append(
                {
                    "path": name,
                    "sha256": _sha256(path),
                    "bytes": path.stat().st_size,
                    "kind": "records",
                    "records": lines,
                }
            )
        for relative in self._images:
            path = self.folder / relative
            files.append(
                {
                    "path": relative,
                    "sha256": _sha256(path),
                    "bytes": path.stat().st_size,
                    "kind": "image",
                    "records": None,
                }
            )
        manifest = {
            "version": 1,
            "run_id": str(self.run_id),
            "kind": self.kind,
            "source": self.source,
            "tool": self.tool,
            "tool_version": self.tool_version,
            "operator": self.operator,
            "scope": self.scope,
            "parameters": self.parameters,
            "started_at": self.started_at.isoformat(),
            "finished_at": datetime.now(UTC).isoformat(),
            "stopped_reason": stopped_reason,
            "pages_fetched": pages_fetched,
            "pages_skipped_robots": pages_skipped_robots,
            "files": files,
        }
        partial = self.folder / f".{MANIFEST}.partial"
        partial.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(partial, self.folder / MANIFEST)  # atomic: the API never sees half a manifest
        self._finished = True
        return self.folder / MANIFEST
