"""Match São Paulo city listings to Casvitta places and price them with the ITBI valuation.

    cd apps/api && uv run --with polars --with pyarrow python ../../research/caixa/match.py

Runs from apps/api so the API settings (.env, DATABASE_URL, schema) load as they do for the app.
Reuses market_data instead of copying it:
- neighborhoods: ``locate.NeighborhoodResolver`` + ``canonical_neighborhood`` over the aliases
  stored on ``market_neighborhoods``;
- streets: ``normalize.street_display_name`` + ``street_slug`` (the same slug the ITBI streets
  carry);
- price: ``tools.valuation`` with ``ValuationIn``, i.e. exactly the "Quanto vale" tool.

Match levels, first that applies:
  building        street + number found among ITBI buildings (gives neighborhood + street)
  hood_street     Bairro resolved and the street exists in that neighborhood
  hood            Bairro resolved, street not found there
  street_unique   Bairro not resolved, street slug exists in exactly one neighborhood
  (unmatched)     with a reason
Output: out/sp_matched_<day>.parquet, out/match_summary_<day>.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import uuid
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

import polars as pl
from sqlalchemy import func, select

API = Path(__file__).resolve().parents[2] / "apps" / "api"
sys.path.insert(0, str(API))

from app.core.db import get_sessionmaker  # noqa: E402
from app.core.settings import get_settings  # noqa: E402
from app.domains.market_data import tools  # noqa: E402
from app.domains.market_data.locate import (  # noqa: E402
    NeighborhoodResolver,
    canonical_neighborhood,
)
from app.domains.market_data.models import (  # noqa: E402
    ItbiTransaction,
    MarketBuilding,
    MarketCity,
    MarketNeighborhood,
    MarketNeighborhoodAdjacency,
    MarketStreet,
)
from app.domains.market_data.normalize import street_display_name, street_slug  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
CITY_SLUG = "sao-paulo"
VALUED_KINDS = {"apartment": "apartment", "house": "house"}


async def load_places(session):  # type: ignore[no-untyped-def]
    city = await session.scalar(select(MarketCity).where(MarketCity.slug == CITY_SLUG))
    hoods = list(
        await session.scalars(
            select(MarketNeighborhood).where(MarketNeighborhood.city_id == city.id)
        )
    )
    aliases: dict[str, str] = {}
    names: dict[str, str] = {}
    by_slug: dict[str, MarketNeighborhood] = {}
    for h in hoods:
        names[h.slug] = h.name
        by_slug[h.slug] = h
        for alias in [h.name, *(h.aliases or [])]:
            aliases.setdefault(canonical_neighborhood(alias), h.slug)
    resolver = NeighborhoodResolver(aliases, names)
    streets = (
        await session.execute(
            select(MarketStreet.id, MarketStreet.neighborhood_id, MarketStreet.slug).where(
                MarketStreet.city_id == city.id
            )
        )
    ).all()
    street_in_hood: dict[tuple[uuid.UUID, str], uuid.UUID] = {}
    hoods_of_street: dict[str, set[uuid.UUID]] = defaultdict(set)
    for sid, nid, slug in streets:
        street_in_hood[(nid, slug)] = sid
        hoods_of_street[slug].add(nid)
    buildings = (
        await session.execute(
            select(
                MarketBuilding.id,
                MarketBuilding.street_id,
                MarketBuilding.street_number,
                MarketBuilding.neighborhood_id,
            ).where(MarketBuilding.city_id == city.id)
        )
    ).all()
    street_slug_of = {sid: slug for sid, _, slug in streets}
    building_at: dict[tuple[str, int], list[tuple[uuid.UUID, uuid.UUID, uuid.UUID]]] = defaultdict(
        list
    )
    for bid, sid, number, nid in buildings:
        building_at[(street_slug_of.get(sid, ""), number)].append((bid, sid, nid))
    id_to_slug = {h.id: h.slug for h in hoods}
    adjacency = {
        (id_to_slug[a], id_to_slug[b])
        for a, b in (
            await session.execute(
                select(
                    MarketNeighborhoodAdjacency.neighborhood_id,
                    MarketNeighborhoodAdjacency.neighbor_id,
                )
            )
        ).all()
        if a in id_to_slug and b in id_to_slug
    }
    return (
        adjacency,
        city,
        resolver,
        by_slug,
        id_to_slug,
        street_in_hood,
        hoods_of_street,
        building_at,
    )


def match_row(row, resolver, id_to_slug, street_in_hood, hoods_of_street, building_at, by_slug):  # type: ignore[no-untyped-def]
    raw_street = row["street_raw"] or ""
    s_slug = street_slug(street_display_name(raw_street)) if raw_street else ""
    hood_slug = resolver.resolve(row["neighborhood_raw"] or "")
    hood_id = by_slug[hood_slug].id if hood_slug else None
    number = row["street_number"]
    result = {
        "street_slug": s_slug,
        "bairro_resolved": hood_slug is not None,
        "bairro_slug": hood_slug,
    }
    # 1. building: street + number among ITBI buildings, preferring the Bairro's neighborhood
    if s_slug and number:
        candidates = building_at.get((s_slug, number), [])
        if hood_id:
            candidates = [c for c in candidates if c[2] == hood_id] or candidates
        if len({c[2] for c in candidates}) == 1:
            bid, sid, nid = candidates[0]
            return {
                **result,
                "level": "building",
                "neighborhood": id_to_slug[nid],
                "street": s_slug,
                "building_id": str(bid),
                "reason": None,
            }
    # 2/3. Bairro
    if hood_id:
        if (hood_id, s_slug) in street_in_hood:
            return {
                **result,
                "level": "hood_street",
                "neighborhood": hood_slug,
                "street": s_slug,
                "building_id": None,
                "reason": None,
            }
        return {
            **result,
            "level": "hood",
            "neighborhood": hood_slug,
            "street": None,
            "building_id": None,
            "reason": None,
        }
    # 4. street unique in the city
    hoods = hoods_of_street.get(s_slug, set())
    if len(hoods) == 1:
        nid = next(iter(hoods))
        return {
            **result,
            "level": "street_unique",
            "neighborhood": id_to_slug[nid],
            "street": s_slug,
            "building_id": None,
            "reason": None,
        }
    if not (row["neighborhood_raw"] or "").strip():
        reason = "no_bairro_street_unknown" if not hoods else "no_bairro_street_ambiguous"
    elif hoods:
        reason = "bairro_unknown_street_ambiguous"
    else:
        reason = "bairro_unknown_street_unknown"
    return {
        **result,
        "level": "unmatched",
        "neighborhood": None,
        "street": None,
        "building_id": None,
        "reason": reason,
    }


async def building_area_ratio(session, building_ids: list[str]) -> dict[str, float]:  # type: ignore[no-untyped-def]
    """Median ITBI built area per building (IPTU area, common areas included)."""
    if not building_ids:
        return {}
    rows = await session.execute(
        select(
            ItbiTransaction.building_id,
            func.percentile_cont(0.5).within_group(ItbiTransaction.built_area_m2),
            func.count(),
        )
        .where(ItbiTransaction.building_id.in_([uuid.UUID(b) for b in building_ids]))
        .group_by(ItbiTransaction.building_id)
    )
    return {str(b): float(a) for b, a, n in rows if n >= 3}


async def run(day: str | None) -> None:
    path = OUT / (f"listings_{day}.parquet" if day else "listings_latest.parquet")
    df = pl.read_parquet(path)
    day = str(df["snapshot_day"][0])
    sp = df.filter((pl.col("uf") == "SP") & (pl.col("city") == "SAO PAULO"))
    settings = get_settings()
    async with get_sessionmaker()() as session:
        (
            adjacency,
            city,
            resolver,
            by_slug,
            id_to_slug,
            street_in_hood,
            hoods_of_street,
            building_at,
        ) = await load_places(session)
        rows = []
        for row in sp.iter_rows(named=True):
            m = match_row(
                row, resolver, id_to_slug, street_in_hood, hoods_of_street, building_at, by_slug
            )
            out = {
                k: row[k]
                for k in (
                    "caixa_id",
                    "neighborhood_raw",
                    "street_raw",
                    "street_number",
                    "property_type",
                    "modality",
                    "price_cents",
                    "appraisal_cents",
                    "discount_pct",
                    "area_total_m2",
                    "area_private_m2",
                    "area_for_valuation_m2",
                    "area_basis",
                    "financing_accepted",
                )
            }
            out.update(m)
            # Does the address-based neighborhood agree with Caixa's Bairro (same or adjacent)?
            if m["bairro_slug"] and m["neighborhood"]:
                same = m["bairro_slug"] == m["neighborhood"]
                out["bairro_agreement"] = (
                    "same"
                    if same
                    else (
                        "adjacent"
                        if (m["bairro_slug"], m["neighborhood"]) in adjacency
                        else "different"
                    )
                )
            else:
                out["bairro_agreement"] = None
            kind = VALUED_KINDS.get(row["property_type"])
            area = row["area_for_valuation_m2"]
            out.update(
                valuation_status="not_valued",
                confidence=None,
                center_cents=None,
                low_cents=None,
                high_cents=None,
                comparables=None,
                basis=None,
                price_m2_cents=None,
            )
            if m["neighborhood"] is None:
                out["valuation_status"] = "unmatched"
            elif kind is None:
                out["valuation_status"] = "kind_not_in_itbi"
            elif area is None or not (10 < area <= 2000):
                out["valuation_status"] = "no_area"
            else:
                payload = tools.ValuationIn(
                    neighborhood=m["neighborhood"],
                    street=m["street"],
                    kind=kind,
                    area_m2=Decimal(str(area)),
                )
                result = await tools.valuation(session, CITY_SLUG, payload, settings)
                if result is None or result.status != "ok":
                    out["valuation_status"] = "outside_coverage"
                    if result is not None and result.groups:
                        out["comparables"] = max(g.sales for g in result.groups)
                else:
                    out.update(
                        valuation_status="ok",
                        confidence=result.confidence,
                        center_cents=result.center_cents,
                        low_cents=result.low_cents,
                        high_cents=result.high_cents,
                        comparables=result.comparables,
                        basis=result.basis,
                        price_m2_cents=result.price_m2_cents,
                    )
            rows.append(out)
        result_df = pl.DataFrame(rows, infer_schema_length=None)
        ratios = await building_area_ratio(
            session, [b for b in result_df["building_id"].drop_nulls().to_list()]
        )
    result_df = result_df.with_columns(
        pl.col("building_id")
        .replace_strict(ratios, default=None, return_dtype=pl.Float64)
        .alias("itbi_building_median_area_m2"),
        (pl.col("price_cents") / pl.col("center_cents")).alias("ratio_price_to_estimate"),
        (pl.col("appraisal_cents") / pl.col("center_cents")).alias("ratio_appraisal_to_estimate"),
    )
    result_df.write_parquet(OUT / f"sp_matched_{day}.parquet")
    n = result_df.height
    levels = Counter(result_df["level"].to_list())
    summary = {
        "day": day,
        "sp_city_rows": n,
        "levels": dict(levels),
        "matched_neighborhood_pct": round(100 * (n - levels.get("unmatched", 0)) / n, 1),
        "bairro_only_resolved_pct": round(100 * result_df["bairro_resolved"].sum() / n, 1),
        "street_level_pct": round(
            100 * sum(levels.get(k, 0) for k in ("building", "hood_street", "street_unique")) / n, 1
        ),
        "bairro_agreement_by_level": {
            lvl: dict(
                Counter(
                    a
                    for a in result_df.filter(pl.col("level") == lvl)["bairro_agreement"].to_list()
                    if a
                )
            )
            for lvl in ("building", "hood_street", "hood")
        },
        "unmatched_reasons": dict(Counter(r for r in result_df["reason"].to_list() if r)),
        "valuation_status": dict(Counter(result_df["valuation_status"].to_list())),
        "confidence": dict(Counter(c for c in result_df["confidence"].to_list() if c)),
        "unmatched_bairro_examples": Counter(
            result_df.filter(pl.col("level") == "unmatched")["neighborhood_raw"].to_list()
        ).most_common(25),
    }
    (OUT / f"match_summary_{day}.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, default=str)
    )
    print(
        json.dumps(
            {k: v for k, v in summary.items() if k != "unmatched_bairro_examples"},
            indent=2,
            ensure_ascii=False,
        )
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--day")
    asyncio.run(run(parser.parse_args().day))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
