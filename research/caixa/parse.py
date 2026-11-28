"""Parse Caixa's raw lists into one typed table, profile it and flag inconsistencies.

    uv run --project ../../apps/api --with polars --with pyarrow python parse.py [--day YYYY-MM-DD]

Input  raw/<day>/Lista_imoveis_<UF>.csv (+ lista_corretores.zip when present)
Output out/listings_<day>.parquet, out/listings_latest.parquet (latest day),
       out/profile_<day>.json, out/brokers_<day>.parquet (no personal data)

File format (documented in research/caixa/SOURCES.md):
- ISO-8859-1 (no 0x80-0x9F bytes seen, so identical to Windows-1252); CRLF; ";" separator;
  no quoting; every value padded with spaces.
- one empty line, then a preamble (" Lista de Imóveis da Caixa;;Data de geração:;26/11/2026;;…"),
  then the header, an empty line and the data.
- money in Brazilian format ("136.584,86"); the discount uses a dot decimal ("37.06").
- "Descrição" is free text holding type, areas, bedrooms, parking.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import zipfile
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
OUT = HERE / "out"
UFS = "AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO".split()

EXPECTED_HEADER = [
    "N° do imóvel",
    "UF",
    "Cidade",
    "Bairro",
    "Endereço",
    "Preço",
    "Valor de avaliação",
    "Desconto",
    "Financiamento",
    "Descrição",
    "Modalidade de venda",
    "Link de acesso",
]
MODALITY = {
    "Venda Direta Online": "direct_online",
    "Venda Online": "online",
    "Licitação Aberta": "open_bid",
    "Leilão SFI - Edital Único": "auction_sfi",
    "1º Leilão SFI": "auction_sfi_1",
    "2º Leilão SFI": "auction_sfi_2",
    "Venda Direta": "direct",
}
PROPERTY_TYPE = {
    "Apartamento": "apartment",
    "Casa": "house",
    "Sobrado": "house",
    "Terreno": "land",
    "Prédio": "building",
    "Comercial": "commercial",
    "Loja": "shop",
    "Sala": "office",
    "Galpão": "warehouse",
    "Imóvel rural": "rural",
    "Gleba": "land_plot",
    "Gleba Urbana": "land_plot",
    "Outros": "other",
}
RE_AREA = {
    "area_total_m2": re.compile(r"([\d.]+)\s+de área total", re.I),
    "area_private_m2": re.compile(r"([\d.]+)\s+de área privativa", re.I),
    "area_land_m2": re.compile(r"([\d.]+)\s+de área do terreno", re.I),
}
RE_BEDROOMS = re.compile(r"(\d+)\s+qto\(s\)", re.I)
RE_PARKING = re.compile(r"(\d+)\s+vaga\(s\)", re.I)
RE_ROOMS = re.compile(r"(\d+)\s+sala\(s\)", re.I)
RE_NUMBER = re.compile(r",\s*N\.?\s*([0-9]+)", re.I)
# Personal-data patterns; matches are counted and the field is dropped/redacted at ingestion.
RE_CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")
RE_CNPJ = re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")
RE_PII_WORDS = re.compile(r"\b(CPF|CNPJ|MUTUARI[OA]|DEVEDOR|OCUPANTE|SR\.|SRA\.)\b", re.I)


def money_cents(text: str) -> int | None:
    text = text.strip()
    if not text:
        return None
    try:
        return int(Decimal(text.replace(".", "").replace(",", ".")) * 100)
    except InvalidOperation:
        return None


def dot_decimal(text: str) -> float | None:
    try:
        return float(Decimal(text.strip())) if text.strip() else None
    except InvalidOperation:
        return None


def area(desc: str, key: str) -> float | None:
    match = RE_AREA[key].search(desc)
    if not match:
        return None
    try:
        value = float(Decimal(match.group(1).rstrip(".")))
    except InvalidOperation:
        return None
    return value if value > 0 else None  # "0.00" means not informed


def first_int(pattern: re.Pattern[str], text: str) -> int | None:
    match = pattern.search(text)
    return int(match.group(1)) if match else None


def read_list(path: Path) -> tuple[date | None, list[dict[str, object]], dict[str, int]]:
    text = path.read_bytes().decode("latin-1")
    lines = text.splitlines()
    # Leading blank lines vary; find the preamble and header by content.
    start = next(i for i, ln in enumerate(lines) if "Lista de Im" in ln)
    lines = lines[start:]
    preamble = [c.strip() for c in lines[0].split(";")]
    generated = None
    if len(preamble) > 3 and preamble[3]:
        generated = datetime.strptime(preamble[3], "%d/%m/%Y").date()  # noqa: DTZ007
    header = [c.strip() for c in lines[1].split(";")]
    if header != EXPECTED_HEADER:
        raise ValueError(f"{path.name}: unexpected header {header}")
    rows: list[dict[str, object]] = []
    stats = {"lines": 0, "short_lines": 0, "pii_hits": 0}
    for line in lines[2:]:
        if not line.strip():
            continue
        stats["lines"] += 1
        cells = [c.strip() for c in line.split(";")]
        if len(cells) != len(EXPECTED_HEADER):
            stats["short_lines"] += 1
            continue
        (cid, uf, city, hood, address, price, appraisal, discount, fin, desc, modality, link) = (
            cells
        )
        free_text = " ".join((hood, address, desc))
        if RE_CPF.search(free_text) or RE_CNPJ.search(free_text) or RE_PII_WORDS.search(free_text):
            stats["pii_hits"] += 1
        type_raw = desc.split(",")[0].strip()
        rows.append(
            {
                "caixa_id": cid,
                "uf": uf,
                "city": city,
                "neighborhood_raw": hood or None,
                "address_raw": address or None,
                "street_raw": address.split(",")[0].strip() or None,
                "street_number": first_int(RE_NUMBER, address),
                "price_cents": money_cents(price),
                "appraisal_cents": money_cents(appraisal),
                "discount_pct": dot_decimal(discount),
                "financing_accepted": {"Sim": True, "Não": False}.get(fin),
                "description_raw": desc or None,
                "property_type_raw": type_raw or None,
                "property_type": PROPERTY_TYPE.get(type_raw, "unknown"),
                "modality_raw": modality or None,
                "modality": MODALITY.get(modality, "unknown"),
                "area_total_m2": area(desc, "area_total_m2"),
                "area_private_m2": area(desc, "area_private_m2"),
                "area_land_m2": area(desc, "area_land_m2"),
                "bedrooms": first_int(RE_BEDROOMS, desc),
                "parking": first_int(RE_PARKING, desc),
                "living_rooms": first_int(RE_ROOMS, desc),
                "detail_url": link or None,
                "source_file": path.name,
            }
        )
    return generated, rows, stats


AREA_RATIO_RANGE = (1.0, 2.5)  # apartment total ÷ private outside this: area not trusted


def add_derived(df: pl.DataFrame) -> pl.DataFrame:
    computed = (1 - pl.col("price_cents") / pl.col("appraisal_cents")) * 100
    ratio = pl.col("area_total_m2") / pl.col("area_private_m2")
    df = df.with_columns(
        (
            (pl.col("property_type") == "apartment")
            & ratio.is_not_null()
            & ((ratio < AREA_RATIO_RANGE[0]) | (ratio > AREA_RATIO_RANGE[1]))
        ).alias("flag_area_suspect")
    )
    return df.with_columns(
        # Area the ITBI valuation would use: IPTU built area includes common areas, so for
        # apartments "área total" (private + common share) is the closer measure.
        pl.when(pl.col("flag_area_suspect"))
        .then(None)
        .when(pl.col("property_type") == "apartment")
        .then(pl.coalesce("area_total_m2", "area_private_m2"))
        .otherwise(pl.max_horizontal("area_total_m2", "area_private_m2"))
        .alias("area_for_valuation_m2"),
        pl.when(pl.col("property_type") == "apartment")
        .then(
            pl.when(pl.col("area_total_m2").is_not_null())
            .then(pl.lit("total"))
            .otherwise(pl.lit("private"))
        )
        .otherwise(pl.lit("max_total_private"))
        .alias("area_basis"),
        computed.alias("discount_computed_pct"),
        (pl.col("price_cents") > pl.col("appraisal_cents")).alias("flag_price_above_appraisal"),
        ((computed - pl.col("discount_pct")).abs() > 0.5).alias("flag_discount_inconsistent"),
        pl.col("detail_url").str.extract(r"hdnimovel=(\d+)").alias("detail_id"),
    )


def profile(df: pl.DataFrame) -> dict[str, object]:
    out: dict[str, object] = {"rows": df.height, "columns": {}}
    cols: dict[str, object] = {}
    for name in df.columns:
        s = df[name]
        info: dict[str, object] = {
            "dtype": str(s.dtype),
            "null_pct": round(100 * s.null_count() / max(df.height, 1), 2),
            "distinct": s.n_unique(),
        }
        non_null = s.drop_nulls()
        info["examples"] = [
            str(v)[:80] for v in non_null.unique(maintain_order=True).head(3).to_list()
        ]
        if s.dtype.is_numeric() and non_null.len():
            q = non_null.cast(pl.Float64)
            info.update(
                min=q.min(),
                p01=q.quantile(0.01),
                median=q.median(),
                p99=q.quantile(0.99),
                max=q.max(),
            )
            iqr = (q.quantile(0.75) or 0) - (q.quantile(0.25) or 0)
            hi = (q.quantile(0.75) or 0) + 3 * iqr
            lo = (q.quantile(0.25) or 0) - 3 * iqr
            info["outliers_3iqr"] = int(((q > hi) | (q < lo)).sum())
        cols[name] = info
    out["columns"] = cols
    return out


BROKER_KEEP = {
    "UF CRECI": "uf_creci",
    "Nota da imobiliária": "rating_raw",
    "CRECI": "creci_raw",
    "Serviço(s)": "services",
    "Tipo Pessoa": "person_type",
    "UF Endereço": "uf_address",
    "Cidade": "city",
}
BROKER_DROP = ["Nome", "CPF/CNPJ", "E-Mail", "Telefone 1", "Telefone 2", "Bairro", "Endereço"]


def parse_brokers(zip_path: Path) -> tuple[pl.DataFrame, dict[str, object]]:
    """Broker list without personal data: names, CPF/CNPJ, e-mail, phones, address are dropped.

    The CRECI number itself is reduced to format checks (it identifies a person)."""
    with zipfile.ZipFile(zip_path) as archive:
        name = archive.namelist()[0]
        text = archive.read(name).decode("latin-1")
    rows = re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", text)

    def cells(row: str) -> list[str]:
        raw = re.findall(r"(?is)<t[dh][^>]*>(.*?)</t[dh]>", row)
        return [html.unescape(re.sub(r"<[^>]+>", "", c)).replace("\xa0", " ").strip() for c in raw]

    header = cells(rows[0])
    records = []
    for row in rows[1:]:
        values = cells(row)
        if len(values) != len(header):
            continue
        rec = dict(zip(header, values, strict=True))
        creci = rec.get("CRECI", "")
        digits = re.sub(r"\D", "", creci)
        kept = {BROKER_KEEP[k]: rec.get(k) or None for k in BROKER_KEEP if k != "CRECI"}
        kept.update(
            creci_present=bool(creci.strip()),
            creci_digits=len(digits),
            creci_only_digits=bool(creci) and creci.isdigit(),
            creci_has_suffix=bool(re.search(r"[-\s]?[FJ]$", creci.strip(), re.I)),
            uf_creci_valid=(rec.get("UF CRECI") or "").upper() in UFS,
            rating=_stars(rec.get("Nota da imobiliária") or ""),
        )
        records.append(kept)
    meta = {
        "source_file": name,
        "columns_in_source": header,
        "dropped_personal_columns": [c for c in BROKER_DROP if c in header],
        "rows": len(records),
    }
    df = pl.DataFrame(records).drop("rating_raw")
    return df, meta


def _stars(text: str) -> float | None:
    match = re.search(r"(\d+(?:[.,]\d+)?)", text)
    return float(match.group(1).replace(",", ".")) if match else None


def parse_day(day: str) -> None:
    day_dir = RAW / day
    frames = []
    file_meta: dict[str, object] = {}
    for uf in UFS:
        path = day_dir / f"Lista_imoveis_{uf}.csv"
        if not path.exists():
            continue
        generated, rows, stats = read_list(path)
        file_meta[uf] = {"generated": str(generated), **stats, "rows": len(rows)}
        if rows:
            frames.append(pl.DataFrame(rows, infer_schema_length=None))
    df = add_derived(pl.concat(frames, how="diagonal_relaxed")).with_columns(
        pl.lit(day).str.to_date().alias("snapshot_day")
    )
    geral = day_dir / "Lista_imoveis_geral.csv"
    if geral.exists():
        _, grows, _ = read_list(geral)
        gids = {str(r["caixa_id"]) for r in grows}
        ids = set(df["caixa_id"].to_list())
        file_meta["geral"] = {
            "rows": len(grows),
            "only_in_geral": len(gids - ids),
            "only_in_uf_files": len(ids - gids),
        }
    OUT.mkdir(parents=True, exist_ok=True)
    # Free text stays out of the shareable table only if it carried personal data; it did not
    # (pii_hits per file in profile), so it is kept for the matcher and the report examples.
    df.write_parquet(OUT / f"listings_{day}.parquet")
    prof = profile(df)
    prof["files"] = file_meta
    prof["duplicate_ids"] = int(df.height - df["caixa_id"].n_unique())
    (OUT / f"profile_{day}.json").write_text(
        json.dumps(prof, indent=2, ensure_ascii=False, default=str)
    )
    brokers_zip = day_dir / "lista_corretores.zip"
    if brokers_zip.exists():
        bdf, bmeta = parse_brokers(brokers_zip)
        bdf.write_parquet(OUT / f"brokers_{day}.parquet")
        (OUT / f"brokers_meta_{day}.json").write_text(
            json.dumps(bmeta, indent=2, ensure_ascii=False)
        )
    print(f"{day}: {df.height} rows, {prof['duplicate_ids']} duplicate ids")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--day", action="append", help="snapshot day (default: every day in raw/)")
    args = parser.parse_args()
    days = args.day or sorted(
        p.name for p in RAW.iterdir() if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.name)
    )
    for day in days:
        parse_day(day)
    latest = OUT / f"listings_{days[-1]}.parquet"
    (OUT / "listings_latest.parquet").write_bytes(latest.read_bytes())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
