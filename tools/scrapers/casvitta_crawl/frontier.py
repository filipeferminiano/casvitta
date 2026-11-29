"""Reads a frontier file written by the API (crawl-outbox/frontier/*.jsonl)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def read_frontier(path: Path, limit: int | None = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        value = json.loads(line)
        if isinstance(value, dict):
            rows.append(value)
        if limit is not None and len(rows) >= limit:
            break
    return rows
