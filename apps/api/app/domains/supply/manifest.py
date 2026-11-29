"""The crawl-inbox manifest (version 1): the contract between the crawl host and the API.

tools/scrapers/casvitta_crawl/manifest.py writes the same shape; tests/test_supply_inbox.py parses
the crawler's fixture with this model so the two cannot drift apart.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domains.prospecting.models import ScrapeRunKind


class ManifestFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=300)  # relative to the run folder
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    bytes: int = Field(ge=0)
    kind: Literal["records", "image"]
    records: int | None = Field(default=None, ge=0)  # lines, for records files


class CrawlManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: Literal[1]
    run_id: uuid.UUID
    kind: ScrapeRunKind
    source: str = Field(min_length=1, max_length=40)
    tool: str = Field(min_length=1, max_length=80)
    tool_version: str | None = Field(default=None, max_length=80)
    operator: str = Field(min_length=1, max_length=80)
    scope: dict[str, Any] = Field(default_factory=dict)
    parameters: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime
    finished_at: datetime
    # Why the crawler stopped early: "blocked", "captcha", "budget", or None for a full run.
    stopped_reason: str | None = Field(default=None, max_length=40)
    pages_fetched: int = Field(default=0, ge=0)
    pages_skipped_robots: int = Field(default=0, ge=0)
    files: list[ManifestFile] = Field(default_factory=list)
