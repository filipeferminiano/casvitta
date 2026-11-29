"""Fixed rows for dev and CI: no file, no crawl."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from app.integrations.scrapes.port import ScrapedPlace


class FakeScrapeSource:
    source = "google_maps"
    tool = "fake"

    def __init__(self, places: list[ScrapedPlace]) -> None:
        self.places = places

    def read(self, path: Path) -> Iterator[ScrapedPlace]:
        yield from self.places
