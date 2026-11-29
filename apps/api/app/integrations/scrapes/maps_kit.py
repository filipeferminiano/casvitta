"""google-maps-scraper-kit CSV (tools/google-maps-scraper-kit, pinned v2.3.2) -> ScrapedPlace.

Columns are the kit's `--full` set (checked on a run of 28/11/2026). We read the file only: the
kit's code is never imported (CLAUDE.md §8.3). Its `status` column is the opening-hours line
("Aberto · Fecha 13:00"); a permanently closed place says so there.
"""

from __future__ import annotations

import csv
import json
import re
from collections.abc import Iterator
from pathlib import Path

from app.integrations.scrapes.port import ScrapedPlace, ScrapeFileError

REQUIRED = frozenset({"title", "phone", "website", "category", "address", "place_id"})
_CLOSED = re.compile(
    r"(permanentemente|definitivamente)\s+fechad"
    r"|fechad[oa]\s+(permanentemente|definitivamente)"
    r"|permanently closed",
    re.I,
)
_MAX_FIELD = 2_000


def _text(value: str | None, limit: int = 200) -> str | None:
    text = " ".join((value or "").split())
    return text[:limit] or None


def _float(value: str | None) -> float | None:
    try:
        return float((value or "").replace(",", "."))
    except ValueError:
        return None


def _int(value: str | None) -> int | None:
    digits = re.sub(r"\D", "", value or "")
    return int(digits) if digits and len(digits) <= 9 else None


def _address(raw: str | None) -> dict[str, str]:
    if not raw or not raw.startswith("{"):
        return {}
    try:
        data = json.loads(raw[:_MAX_FIELD])
    except json.JSONDecodeError:
        return {}
    return (
        {k: str(v) for k, v in data.items() if isinstance(v, str | int)}
        if isinstance(data, dict)
        else {}
    )


def _categories(raw: str | None) -> tuple[str, ...]:
    text = raw or ""
    if text.startswith("["):
        try:
            items = json.loads(text[:_MAX_FIELD])
        except json.JSONDecodeError:
            items = []
        return tuple(t for i in items if isinstance(i, str) and (t := _text(i, 80)))
    return tuple(t for part in text.split(",") if (t := _text(part, 80)))


def parse_row(line: int, row: dict[str, str]) -> ScrapedPlace | None:
    name = _text(row.get("title"))
    if not name:
        return None
    address = _address(row.get("complete_address"))
    return ScrapedPlace(
        line=line,
        name=name,
        category=_text(row.get("category"), 80),
        categories=_categories(row.get("categories")),
        phone=_text(row.get("phone"), 40),
        website=_text(row.get("website"), 300),
        street=_text(address.get("street")),
        neighborhood=_text(address.get("borough"), 120),
        city=_text(address.get("city"), 120),
        state=_text(address.get("state"), 60),
        postal_code=_text(address.get("postal_code"), 12),
        latitude=_float(row.get("latitude")),
        longitude=_float(row.get("longitude")),
        rating=_float(row.get("review_rating")),
        review_count=_int(row.get("review_count")),
        place_id=_text(row.get("place_id"), 120),
        permanently_closed=bool(_CLOSED.search(row.get("status") or "")),
    )


class MapsKitCsv:
    source = "google_maps"
    tool = "google-maps-scraper-kit"

    def read(self, path: Path) -> Iterator[ScrapedPlace]:
        try:
            handle = path.open(encoding="utf-8-sig", newline="")
        except OSError as exc:
            raise ScrapeFileError(str(exc)) from exc
        with handle:
            reader = csv.DictReader(handle)
            missing = REQUIRED - set(reader.fieldnames or [])
            if missing:
                raise ScrapeFileError(f"colunas ausentes: {', '.join(sorted(missing))}")
            try:
                for index, row in enumerate(reader, start=2):
                    if (place := parse_row(index, row)) is not None:
                        yield place
            except (UnicodeDecodeError, csv.Error) as exc:
                raise ScrapeFileError(str(exc)) from exc
