"""Search Console demand into seo_page_demand (SUP-1).

Daily: the last 3 complete days (newest = today − GSC_LAG_DAYS), page totals and page+query rows.
First run: page totals backfilled GSC_BACKFILL_MONTHS (the API keeps 16 months), queries for the
last 28 days only. Query-level rows are kept SEO_QUERY_DEMAND_RETENTION_DAYS (they grow fast);
page totals are kept. The CSV import (the "Pages" export) is the fallback while the API is off.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.logging import get_logger
from app.core.settings import Settings
from app.core.time import today_local, utcnow
from app.domains.staff.audit import Actor, record
from app.domains.supply.models import DemandSource, SeoPageDemand
from app.domains.supply.pages import normalize_path
from app.integrations.search_console.port import DemandRow, SearchConsolePort

log = get_logger(__name__)

DAILY_DAYS = 3
QUERY_BACKFILL_DAYS = 28
CHUNK_DAYS = 31


@dataclass(frozen=True, slots=True)
class SyncResult:
    start: date
    end: date
    page_rows: int
    query_rows: int
    backfill: bool
    deleted_query_rows: int


def _months_back(day: date, months: int) -> date:
    month = day.month - months
    year = day.year + (month - 1) // 12
    month = (month - 1) % 12 + 1
    return date(year, month, 1)


def _chunks(start: date, end: date) -> list[tuple[date, date]]:
    out: list[tuple[date, date]] = []
    while start <= end:
        stop = min(end, start + timedelta(days=CHUNK_DAYS - 1))
        out.append((start, stop))
        start = stop + timedelta(days=1)
    return out


async def _replace(
    session: AsyncSession, rows: list[DemandRow], start: date, end: date, *, with_query: bool
) -> int:
    """API rows for [start, end] replace what was stored for those days (idempotent)."""
    kind = SeoPageDemand.query != "" if with_query else SeoPageDemand.query == ""
    await session.execute(
        delete(SeoPageDemand).where(
            SeoPageDemand.source == DemandSource.API,
            SeoPageDemand.day >= start,
            SeoPageDemand.day <= end,
            kind,
        )
    )
    now = utcnow()
    values = [
        {
            "source": DemandSource.API,
            "day": r.day,
            "period_days": 1,
            "page_url": r.page_url[:600],
            "page_path": normalize_path(r.page_url)[:500],
            "query": r.query[:300],
            "clicks": r.clicks,
            "impressions": r.impressions,
            "ctr": r.ctr,
            "position": r.position,
            "imported_at": now,
        }
        for r in rows
        if start <= r.day <= end and (bool(r.query) == with_query)
    ]
    # Two URLs can normalize to one row key only if Search Console sends duplicates; keep the first.
    seen: set[tuple[object, object, object]] = set()
    unique = []
    for v in values:
        key = (v["day"], v["page_url"], v["query"])
        if key not in seen:
            seen.add(key)
            unique.append(v)
    if unique:
        await session.execute(insert(SeoPageDemand), unique)
    return len(unique)


def should_sync(settings: Settings) -> bool:
    """The real API when switched on; the fictitious fixture only outside production."""
    return settings.gsc_enabled or settings.app_env != "production"


async def sync(
    session: AsyncSession, gsc: SearchConsolePort, settings: Settings, today: date | None = None
) -> SyncResult:
    end = (today or today_local()) - timedelta(days=settings.gsc_lag_days)
    has_history = await session.scalar(
        select(func.count())
        .select_from(SeoPageDemand)
        .where(SeoPageDemand.source == DemandSource.API, SeoPageDemand.query == "")
    )
    backfill = not has_history
    start = (
        _months_back(end, settings.gsc_backfill_months)
        if backfill
        else end - timedelta(days=DAILY_DAYS - 1)
    )
    page_rows = 0
    for chunk_start, chunk_end in _chunks(start, end):
        rows = await gsc.page_demand(chunk_start, chunk_end, with_query=False)
        page_rows += await _replace(session, rows, chunk_start, chunk_end, with_query=False)
    query_start = end - timedelta(days=(QUERY_BACKFILL_DAYS if backfill else DAILY_DAYS) - 1)
    rows = await gsc.page_demand(query_start, end, with_query=True)
    query_rows = await _replace(session, rows, query_start, end, with_query=True)
    cutoff = end - timedelta(days=settings.seo_query_demand_retention_days)
    deleted = await session.execute(
        delete(SeoPageDemand).where(SeoPageDemand.query != "", SeoPageDemand.day < cutoff)
    )
    await session.commit()
    result = SyncResult(
        start, end, page_rows, query_rows, backfill, int(getattr(deleted, "rowcount", 0) or 0)
    )
    log.info(
        "seo_demand_synced",
        start=start.isoformat(),
        end=end.isoformat(),
        page_rows=page_rows,
        query_rows=query_rows,
        backfill=backfill,
    )
    return result


# ------------------------------------------------------------------ CSV ("Páginas" export)

PAGE_HEADERS = {"top pages", "principais páginas", "páginas principais", "page", "página"}
CLICK_HEADERS = {"clicks", "cliques"}
IMPRESSION_HEADERS = {"impressions", "impressões"}
CTR_HEADERS = {"ctr"}
POSITION_HEADERS = {"position", "posição"}


@dataclass(frozen=True, slots=True)
class CsvImportResult:
    rows: int
    skipped: int
    period_end: date
    period_days: int


def _number(text: str) -> float:
    """'1.234' / '1,234' / '2,5%' / '4.3' → float (Search Console exports either locale)."""
    value = text.strip().replace("%", "").replace(" ", "")
    if not value:
        return 0.0
    if "," in value and "." in value:
        # The last separator is the decimal one.
        if value.rfind(",") > value.rfind("."):
            value = value.replace(".", "").replace(",", ".")
        else:
            value = value.replace(",", "")
    elif "," in value:
        whole, _, frac = value.rpartition(",")
        thousands = len(frac) == 3 and whole not in {"", "0", "-0"}
        value = value.replace(",", "") if thousands else value.replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", value):
        value = value.replace(".", "")
    return float(value)


def _column(header: list[str], names: set[str]) -> int | None:
    for index, name in enumerate(header):
        if name.strip().lstrip("﻿").lower() in names:
            return index
    return None


def parse_pages_csv(data: bytes) -> list[tuple[str, int, int, float, float]]:
    """(page_url, clicks, impressions, ctr 0–1, position) per row of the Pages export."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppError("supply_demand_csv_invalid", status_code=422) from exc
    sample = text[:4096]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    header = next(reader, None)
    if header is None:
        raise AppError("supply_demand_csv_invalid", status_code=422)
    cols = [
        _column(header, names)
        for names in (
            PAGE_HEADERS,
            CLICK_HEADERS,
            IMPRESSION_HEADERS,
            CTR_HEADERS,
            POSITION_HEADERS,
        )
    ]
    page, clicks, impressions, ctr, position = cols
    if page is None or impressions is None or clicks is None:
        raise AppError("supply_demand_csv_invalid", status_code=422)
    out: list[tuple[str, int, int, float, float]] = []
    for row in reader:
        if len(row) <= max(c for c in cols if c is not None) or not row[page].strip():
            continue
        try:
            imp = int(_number(row[impressions]))
            clk = int(_number(row[clicks]))
            rate = _number(row[ctr]) / 100 if ctr is not None else (clk / imp if imp else 0.0)
            pos = _number(row[position]) if position is not None else 0.0
        except ValueError:
            continue
        out.append((row[page].strip(), clk, imp, round(rate, 4), pos))
    return out


async def import_pages_csv(
    session: AsyncSession,
    actor: Actor,
    data: bytes,
    *,
    period_end: date,
    period_days: int = 28,
) -> CsvImportResult:
    """One row per page for the whole period, dated period_end; replaces an earlier upload for
    the same period end. Used only for pages without API rows in the window."""
    rows = parse_pages_csv(data)
    if not rows:
        raise AppError("supply_demand_csv_empty", status_code=422)
    await session.execute(
        delete(SeoPageDemand).where(
            SeoPageDemand.source == DemandSource.CSV, SeoPageDemand.day == period_end
        )
    )
    now = utcnow()
    seen: set[str] = set()
    values = []
    for url, clicks, impressions, ctr, position in rows:
        key = url[:600]
        if key in seen:
            continue
        seen.add(key)
        values.append(
            {
                "source": DemandSource.CSV,
                "day": period_end,
                "period_days": period_days,
                "page_url": key,
                "page_path": normalize_path(url)[:500],
                "query": "",
                "clicks": clicks,
                "impressions": impressions,
                "ctr": ctr,
                "position": position,
                "imported_at": now,
            }
        )
    await session.execute(insert(SeoPageDemand), values)
    record(
        session,
        actor,
        "supply.demand_csv_imported",
        "seo_page_demand",
        None,
        rows=len(values),
        period_end=period_end.isoformat(),
        period_days=period_days,
    )
    await session.commit()
    return CsvImportResult(len(values), len(rows) - len(values), period_end, period_days)
