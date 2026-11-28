"""Numbers and charts for docs/research/CAIXA_DATA_EVALUATION.md.

    uv run --project ../../apps/api --with polars --with pyarrow --with matplotlib python analyze.py

Reads out/ (parse.py, match.py, details.py) and writes out/numbers.json plus PNG charts in
docs/research/img/. Groups below the publication gate (``market_min_price_group``, 10) show
their count only, as gates.py does.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import polars as pl  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
IMG = HERE.parents[1] / "docs" / "research" / "img"
MIN_GROUP = 10  # Settings.market_min_price_group (gates.py)
SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]  # validated default palette, fixed order
MODALITY_PT = {
    "auction_sfi": "Leilão SFI",
    "open_bid": "Licitação Aberta",
    "direct_online": "Venda Direta Online",
    "online": "Venda Online",
}


def style(ax: plt.Axes) -> None:
    ax.set_facecolor(SURFACE)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def fig(w: float = 8, h: float = 4.2) -> tuple[plt.Figure, plt.Axes]:
    f, ax = plt.subplots(figsize=(w, h), dpi=150)
    f.patch.set_facecolor(SURFACE)
    style(ax)
    return f, ax


def latest_day() -> str:
    days = sorted(
        re.findall(
            r"listings_(\d{4}-\d{2}-\d{2})\.parquet", " ".join(p.name for p in OUT.iterdir())
        )
    )
    return days[-1]


def counts(df: pl.DataFrame, col: str) -> list[dict[str, object]]:
    return df.group_by(col).len().sort("len", descending=True).rename({"len": "n"}).to_dicts()


def coverage(df: pl.DataFrame) -> dict[str, float]:
    n = df.height

    def pct(expr: pl.Expr) -> float:
        return round(100 * df.select(expr.sum()).item() / n, 1)

    return {
        "address": pct(pl.col("address_raw").is_not_null()),
        "street_number": pct(pl.col("street_number").is_not_null()),
        "neighborhood": pct(pl.col("neighborhood_raw").is_not_null()),
        "area_any": pct(pl.col("area_for_valuation_m2").is_not_null()),
        "area_total": pct(pl.col("area_total_m2").is_not_null()),
        "area_private": pct(pl.col("area_private_m2").is_not_null()),
        "area_land": pct(pl.col("area_land_m2").is_not_null()),
        "bedrooms": pct(pl.col("bedrooms").is_not_null()),
        "parking": pct(pl.col("parking").is_not_null()),
        "appraisal": pct(pl.col("appraisal_cents").is_not_null()),
        "price": pct(pl.col("price_cents").is_not_null()),
        "discount": pct(pl.col("discount_pct").is_not_null()),
        "modality": pct(pl.col("modality") != "unknown"),
        "financing_flag": pct(pl.col("financing_accepted").is_not_null()),
        "detail_link": pct(pl.col("detail_url").is_not_null()),
        "address_area_price_modality": pct(
            pl.col("address_raw").is_not_null()
            & pl.col("area_for_valuation_m2").is_not_null()
            & pl.col("price_cents").is_not_null()
            & (pl.col("modality") != "unknown")
        ),
    }


def ratio_groups(ok: pl.DataFrame, by: list[str]) -> list[dict[str, object]]:
    rows = []
    for key, g in ok.group_by(by):
        r = g["ratio_price_to_estimate"]
        item: dict[str, object] = dict(zip(by, key, strict=True)) | {"n": g.height}
        if g.height >= MIN_GROUP:
            item.update(
                p25=round(r.quantile(0.25), 2),
                median=round(r.median(), 2),
                p75=round(r.quantile(0.75), 2),
                below_range_pct=round(100 * (g["price_cents"] < g["low_cents"]).mean(), 0),
                appraisal_ratio_median=round(g["ratio_appraisal_to_estimate"].median(), 2),
            )
        rows.append(item)
    return sorted(rows, key=lambda x: -int(x["n"]))


def churn() -> list[dict[str, object]]:
    days = sorted(
        re.findall(
            r"listings_(\d{4}-\d{2}-\d{2})\.parquet", " ".join(p.name for p in OUT.iterdir())
        )
    )
    out = []
    for prev, cur in zip(days, days[1:], strict=False):
        a = pl.read_parquet(OUT / f"listings_{prev}.parquet").filter(pl.col("uf") == "SP")
        b = pl.read_parquet(OUT / f"listings_{cur}.parquet").filter(pl.col("uf") == "SP")
        ida, idb = set(a["caixa_id"]), set(b["caixa_id"])
        both = a.join(b, on="caixa_id", suffix="_new")
        out.append(
            {
                "from": prev,
                "to": cur,
                "sp_prev": a.height,
                "sp_cur": b.height,
                "new": len(idb - ida),
                "removed": len(ida - idb),
                "price_changed": int((both["price_cents"] != both["price_cents_new"]).sum()),
                "modality_changed": int((both["modality"] != both["modality_new"]).sum()),
            }
        )
    return out


def main() -> None:
    IMG.mkdir(parents=True, exist_ok=True)
    day = latest_day()
    df = pl.read_parquet(OUT / f"listings_{day}.parquet")
    sp = df.filter(pl.col("uf") == "SP")
    m = pl.read_parquet(OUT / f"sp_matched_{day}.parquet")
    summary = json.loads((OUT / f"match_summary_{day}.json").read_text())
    ok = m.filter(pl.col("valuation_status") == "ok")
    ok_mh = ok.filter(pl.col("confidence").is_in(["media", "alta"]))
    matched = m.filter(pl.col("level") != "unmatched")

    numbers: dict[str, object] = {
        "day": day,
        "national_rows": df.height,
        "sp_rows": sp.height,
        "sp_city_rows": m.height,
        "by_uf": counts(df, "uf"),
        "sp_cities_top": counts(sp, "city")[:15],
        "sp_cities_distinct": sp["city"].n_unique(),
        "by_type_national": counts(df, "property_type_raw"),
        "by_type_sp": counts(sp, "property_type_raw"),
        "by_modality_national": counts(df, "modality_raw"),
        "by_modality_sp": counts(sp, "modality_raw"),
        "sp_city_type_modality": m.group_by("property_type", "modality")
        .len()
        .sort("len", descending=True)
        .to_dicts(),
        "coverage_national": coverage(df),
        "coverage_sp": coverage(sp),
        "financing_yes_pct_national": round(100 * df["financing_accepted"].mean(), 1),
        "flags": {
            "price_above_appraisal": int(df["flag_price_above_appraisal"].sum()),
            "discount_inconsistent": int(df["flag_discount_inconsistent"].sum()),
            "zero_discount": int((df["discount_pct"] == 0).sum()),
            "area_total_lt_private": int((df["area_total_m2"] < df["area_private_m2"]).sum()),
            "apartment_area_suspect": int(df["flag_area_suspect"].sum()),
            "apartment_without_bedrooms": int(
                df.filter(
                    (pl.col("property_type") == "apartment") & pl.col("bedrooms").is_null()
                ).height
            ),
            "street_number_missing_or_sn": int(df["street_number"].is_null().sum()),
            "duplicate_addresses": int(df.height - df["address_raw"].n_unique()),
        },
        "price_cents_quantiles_sp_city_apartment": {
            q: int(m.filter(pl.col("property_type") == "apartment")["price_cents"].quantile(q) or 0)
            for q in (0.1, 0.5, 0.9)
        },
        "match": summary,
        "valuation": {
            "matched": matched.height,
            "ok": ok.height,
            "ok_media_or_better": ok_mh.height,
            "ok_media_or_better_pct_of_matched": round(100 * ok_mh.height / matched.height, 1),
            "valued_kinds_matched": matched.filter(
                pl.col("property_type").is_in(["apartment", "house"])
            ).height,
            "basis": dict(ok["basis"].value_counts().iter_rows()),
        },
        "ratio_overall_media_or_better": ratio_groups(
            ok_mh.with_columns(pl.lit("all").alias("all")), ["all"]
        ),
        "ratio_by_modality_type": ratio_groups(ok_mh, ["modality", "property_type"]),
        "ratio_by_modality": ratio_groups(ok_mh, ["modality"]),
        "ratio_by_confidence": ratio_groups(ok, ["confidence"]),
        "ratio_by_level": ratio_groups(ok_mh, ["level"]),
        "churn": churn(),
    }
    # Area basis check: ITBI building median area ÷ Caixa area (apartments matched to a building)
    a = m.filter(
        pl.col("itbi_building_median_area_m2").is_not_null()
        & (pl.col("property_type") == "apartment")
    )
    numbers["area_calibration"] = {
        "n": a.height,
        "itbi_over_total_p25_p50_p75": [
            round(
                float((a["itbi_building_median_area_m2"] / a["area_total_m2"]).quantile(q) or 0), 2
            )
            for q in (0.25, 0.5, 0.75)
        ],
        "itbi_over_private_p25_p50_p75": [
            round(
                float((a["itbi_building_median_area_m2"] / a["area_private_m2"]).quantile(q) or 0),
                2,
            )
            for q in (0.25, 0.5, 0.75)
        ],
    }
    brokers_path = OUT / f"brokers_{day}.parquet"
    if brokers_path.exists():
        b = pl.read_parquet(brokers_path)
        bsp = b.filter(pl.col("uf_creci") == "SP")
        numbers["brokers"] = {
            "rows": b.height,
            "by_uf_creci": counts(b, "uf_creci")[:10],
            "sp_rows": bsp.height,
            "sp_city_top": counts(bsp, "city")[:10],
            "person_type": counts(b, "person_type"),
            "services": counts(b, "services"),
            "creci_present_pct": round(100 * b["creci_present"].mean(), 1),
            "creci_only_digits_pct": round(100 * b["creci_only_digits"].mean(), 1),
            "creci_digits_len": counts(b, "creci_digits"),
            "creci_has_fj_suffix_pct": round(100 * b["creci_has_suffix"].mean(), 1),
            "uf_creci_valid_pct": round(100 * b["uf_creci_valid"].mean(), 1),
            "rating": counts(b, "rating"),
            "meta": json.loads((OUT / f"brokers_meta_{day}.json").read_text()),
        }
    details_path = OUT / "details_fields.json"
    if details_path.exists():
        numbers["details"] = json.loads(details_path.read_text())
    (OUT / "numbers.json").write_text(
        json.dumps(numbers, indent=2, ensure_ascii=False, default=str)
    )
    charts(df, m, ok_mh)
    print(
        json.dumps(
            {
                k: numbers[k]
                for k in (
                    "national_rows",
                    "sp_rows",
                    "sp_city_rows",
                    "valuation",
                    "ratio_overall_media_or_better",
                    "churn",
                )
            },
            indent=2,
            default=str,
        )
    )


def charts(df: pl.DataFrame, m: pl.DataFrame, ok_mh: pl.DataFrame) -> None:
    # 1. Properties by UF
    by_uf = df.group_by("uf").len().sort("len")
    f, ax = fig(8, 6)
    ax.barh(by_uf["uf"], by_uf["len"], color=SERIES[0], height=0.7)
    for y, v in zip(by_uf["uf"], by_uf["len"], strict=True):
        ax.text(v + 30, y, f"{v:,}".replace(",", "."), va="center", fontsize=8, color=INK2)
    ax.set_title(
        f"Caixa properties for sale by UF ({df.height:,} total)".replace(",", "."),
        loc="left",
        color=INK,
        fontsize=11,
    )
    ax.set_xlabel("properties", color=INK2)
    f.tight_layout()
    f.savefig(IMG / "caixa_by_uf.png", facecolor=SURFACE)
    plt.close(f)

    # 2. Match levels, São Paulo city
    order = ["building", "hood_street", "street_unique", "hood", "unmatched"]
    labels = {
        "building": "Building (street + number)",
        "hood_street": "Bairro + street",
        "street_unique": "Street unique in city",
        "hood": "Bairro only",
        "unmatched": "Not matched",
    }
    lv = dict(m["level"].value_counts().iter_rows())
    f, ax = fig(8, 3.4)
    ys = [labels[k] for k in order][::-1]
    vs = [lv.get(k, 0) for k in order][::-1]
    colors = [GRID if k == "unmatched" else SERIES[0] for k in order][::-1]
    ax.barh(ys, vs, color=colors, height=0.65)
    for y, v in zip(ys, vs, strict=True):
        ax.text(v + 5, y, f"{v} ({100 * v / m.height:.0f} %)", va="center", fontsize=8, color=INK2)
    ax.set_title(
        f"São Paulo city: match level of {m.height} Caixa properties to Casvitta places",
        loc="left",
        color=INK,
        fontsize=11,
    )
    f.tight_layout()
    f.savefig(IMG / "caixa_sp_match_levels.png", facecolor=SURFACE)
    plt.close(f)

    # 3. Distribution of Caixa price ÷ estimate (confidence média or alta), split by modality group
    bins = [i / 20 for i in range(0, 41)]
    auction = [
        min(x, 2.0)
        for x in ok_mh.filter(pl.col("modality") == "auction_sfi")[
            "ratio_price_to_estimate"
        ].to_list()
    ]
    others = [
        min(x, 2.0)
        for x in ok_mh.filter(pl.col("modality") != "auction_sfi")[
            "ratio_price_to_estimate"
        ].to_list()
    ]
    f, ax = fig(8, 4)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.grid(axis="x", visible=False)
    ax.hist(
        [auction, others],
        bins=bins,
        stacked=True,
        color=[SERIES[0], SERIES[1]],
        edgecolor=SURFACE,
        linewidth=1,
        label=[
            f"Leilão SFI (1st-auction price), n = {len(auction)}",
            f"Licitação Aberta, Venda Direta / Online, n = {len(others)}",
        ],
    )
    ax.axvline(1.0, color=INK2, linewidth=1, linestyle="--")
    top = ax.get_ylim()[1]
    ax.text(1.02, top * 0.97, "price = estimate", color=INK2, fontsize=8, va="top")
    ax.legend(loc="upper left", frameon=False, fontsize=8, labelcolor=INK2)
    ax.set_xlabel("Caixa price ÷ Casvitta ITBI estimate (values > 2 shown at 2)", color=INK2)
    ax.set_ylabel("properties", color=INK2)
    ax.set_title(
        f"São Paulo city, estimate confidence média or alta (n = {ok_mh.height})",
        loc="left",
        color=INK,
        fontsize=11,
    )
    f.tight_layout()
    f.savefig(IMG / "caixa_sp_price_ratio_hist.png", facecolor=SURFACE)
    plt.close(f)

    # 4. Ratio by modality (gated groups only): median with p25–p75 bar
    groups = [g for g in ratio_groups(ok_mh, ["modality"]) if "median" in g]
    f, ax = fig(8, 3)
    for i, g in enumerate(groups):
        y = len(groups) - 1 - i
        ax.plot(
            [g["p25"], g["p75"]],
            [y, y],
            color=SERIES[0],
            linewidth=6,
            solid_capstyle="round",
            alpha=0.35,
        )
        ax.plot(
            [g["median"]],
            [y],
            "o",
            color=SERIES[0],
            markersize=8,
            markeredgecolor=SURFACE,
            markeredgewidth=2,
        )
        ax.text(
            float(g["p75"]) + 0.02,
            y,
            f"median {g['median']:.2f} · n = {g['n']}",
            va="center",
            fontsize=8,
            color=INK2,
        )
    ax.set_yticks(
        range(len(groups)),
        [MODALITY_PT.get(str(g["modality"]), str(g["modality"])) for g in groups][::-1],
    )
    ax.axvline(1.0, color=INK2, linewidth=1, linestyle="--")
    ax.set_xlim(0.2, 1.8)
    ax.set_xlabel(
        "Caixa price ÷ estimate (dot = median, bar = p25–p75; groups with ≥ 10 only)", color=INK2
    )
    ax.set_title("Price ratio by sale modality, São Paulo city", loc="left", color=INK, fontsize=11)
    f.tight_layout()
    f.savefig(IMG / "caixa_sp_price_ratio_by_modality.png", facecolor=SURFACE)
    plt.close(f)


if __name__ == "__main__":
    main()
