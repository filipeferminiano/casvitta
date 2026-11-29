from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.integrations.search_console.port import DemandRow

FIXTURE = Path(__file__).parent / "fixtures" / "sample.json"


class FakeSearchConsole:
    """The same fictitious demand every day (fixtures/sample.json), or the pages given."""

    def __init__(self, fixture: dict[str, Any] | None = None) -> None:
        self.data = fixture or json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.calls: list[tuple[date, date, bool]] = []

    async def page_demand(self, start: date, end: date, *, with_query: bool) -> list[DemandRow]:
        self.calls.append((start, end, with_query))
        origin = self.data["origin"]
        rows: list[DemandRow] = []
        day = start
        while day <= end:
            for page in self.data["pages"]:
                url = origin + page["path"]
                if with_query:
                    for query, impressions, clicks in page["queries"]:
                        rows.append(_row(url, day, clicks, impressions, page["position"], query))
                else:
                    rows.append(
                        _row(url, day, page["clicks"], page["impressions"], page["position"])
                    )
            day += timedelta(days=1)
        return rows


def _row(  # noqa: PLR0917 - mirrors DemandRow
    url: str, day: date, clicks: int, impressions: int, position: float, query: str = ""
) -> DemandRow:
    ctr = clicks / impressions if impressions else 0.0
    return DemandRow(url, day, clicks, impressions, round(ctr, 4), position, query)
