"""Fake iCal source for dev and tests: URLs map to calendar texts; anything else fails."""

from __future__ import annotations

from app.integrations.ical.port import IcalFetchError

EMPTY_CALENDAR = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Fake//EN\r\nEND:VCALENDAR\r\n"


class FakeIcal:
    def __init__(self, calendars: dict[str, str] | None = None) -> None:
        self.calendars: dict[str, str] = dict(calendars or {})
        self.reads: list[str] = []

    async def fetch(self, url: str) -> str:
        self.reads.append(url)
        if url in self.calendars:
            return self.calendars[url]
        # Demo feeds (seeded hosts) answer an empty calendar so the page shows "Sincronizado".
        if ".invalid/" in url or url.startswith("https://demo."):
            return EMPTY_CALENDAR
        raise IcalFetchError("http_404")
