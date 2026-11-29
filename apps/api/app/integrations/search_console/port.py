"""Google Search Console search analytics: clicks and impressions per page (and query) per day.

Only our own property (GSC_PROPERTY). The real adapter reads with a service account that has
read access to it; the fake serves a fictitious fixture in dev and tests.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Protocol

from app.integrations.base import IntegrationError


class SearchConsoleError(IntegrationError):
    def __init__(self, detail: str) -> None:
        super().__init__("do Search Console", detail)


@dataclass(frozen=True, slots=True)
class DemandRow:
    page_url: str
    day: date
    clicks: int
    impressions: int
    ctr: float
    position: float
    query: str = ""  # "" for page totals


class SearchConsolePort(Protocol):
    async def page_demand(self, start: date, end: date, *, with_query: bool) -> list[DemandRow]:
        """Rows for every day in [start, end]: page+date totals, or page+query+date."""
        ...
