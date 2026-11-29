"""iCal (RFC 5545) for stay calendars: read busy dates from other platforms, write ours.

Only dates travel: no prices, no guest names, no messages. All-day events
(DTSTART;VALUE=DATE:20261219, DTEND exclusive) and timed events (their date) are read; an event
without DTEND takes one night; cancelled events are skipped.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta


class NotACalendar(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class BusyRange:
    uid: str
    starts_on: date
    ends_on: date  # check-out day (exclusive)


def _unfold(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        elif raw:
            lines.append(raw)
    return lines


def _date(value: str) -> date:
    digits = value.strip()[:8]
    return date(int(digits[:4]), int(digits[4:6]), int(digits[6:8]))


def parse_busy(text: str) -> list[BusyRange]:
    lines = _unfold(text)
    if not lines or lines[0].strip().upper() != "BEGIN:VCALENDAR":
        raise NotACalendar("not an iCalendar file")
    out: list[BusyRange] = []
    event: dict[str, str] | None = None
    for line in lines:
        name, _, value = line.partition(":")
        key = name.split(";")[0].strip().upper()
        if key == "BEGIN" and value.strip().upper() == "VEVENT":
            event = {}
        elif key == "END" and value.strip().upper() == "VEVENT" and event is not None:
            if "DTSTART" in event and event.get("STATUS", "").upper() != "CANCELLED":
                try:
                    start = _date(event["DTSTART"])
                    end = _date(event["DTEND"]) if "DTEND" in event else start + timedelta(days=1)
                except ValueError:
                    event = None
                    continue
                if end <= start:
                    end = start + timedelta(days=1)
                out.append(BusyRange(event.get("UID", f"{start}-{end}"), start, end))
            event = None
        elif event is not None and key in ("DTSTART", "DTEND", "UID", "STATUS"):
            event[key] = value
    return out


def _stamp(value: date) -> str:
    return value.strftime("%Y%m%d")


def export_calendar(code: str, ranges: Iterable[tuple[str, date, date]], *, now: datetime) -> str:
    """Busy nights of a stay as all-day events (`ranges`: uid, first night, check-out day)."""
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Casvitta//Viagens//PT-BR",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:Casvitta {code}",
    ]
    for uid, start, end in ranges:
        lines += [
            "BEGIN:VEVENT",
            f"UID:{uid}@casvitta.com.br",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{_stamp(start)}",
            f"DTEND;VALUE=DATE:{_stamp(end)}",
            "SUMMARY:Reservado (Casvitta)",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
