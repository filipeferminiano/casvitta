"""Crawled business listings (CLAUDE.md §8): one adapter per source, read from a run's raw file.

An adapter turns the file into `ScrapedPlace` rows and does nothing else: no network, no
matching. Every value is third-party text, so it is data and never instructions.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ScrapedPlace:
    line: int  # 2 = first data line (1 is the header)
    name: str
    category: str | None = None
    categories: tuple[str, ...] = ()
    phone: str | None = None  # as written in the source
    website: str | None = None
    street: str | None = None
    neighborhood: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    rating: float | None = None
    review_count: int | None = None
    place_id: str | None = None
    permanently_closed: bool = False
    extra: dict[str, str] = field(default_factory=dict)


class ScrapeFileError(ValueError):
    """The file is not in the source's format (missing columns, wrong encoding)."""


class ScrapeSourcePort(Protocol):
    source: str  # "google_maps"
    tool: str  # "google-maps-scraper-kit"

    def read(self, path: Path) -> Iterator[ScrapedPlace]: ...
