"""Extract the fields of the detail-page sample that the lists do not carry.

    uv run --project ../../apps/api --with polars --with pyarrow python details.py

Input raw/details/*.html (fetch.py --details, at most 200 pages, UTF-8).
Output out/details_<day>.parquet (no personal data) and out/details_fields.json (coverage by
modality). The auctioneer's name ("Leiloeiro(a)") is a person's name: it is counted, then
dropped. Photo URLs are only counted (photos are never downloaded).
"""

from __future__ import annotations

import html
import json
import re
from collections import Counter
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw" / "details"
OUT = HERE / "out"

LABELS = {
    "Matrícula(s)": "registry_numbers",
    "Comarca": "comarca",
    "Ofício": "registry_office",
    "Inscrição imobiliária": "municipal_registration",
    "Averbação dos leilões negativos": "failed_auctions_registered",
    "Valor mínimo de venda": "min_price_raw",
    "Valor mínimo de venda 1º Leilão": "min_price_1st_raw",
    "Valor mínimo de venda 2º Leilão": "min_price_2nd_raw",
    "Edital": "edital",
    "Número do item": "edital_item",
    "Quartos": "bedrooms_detail",
    "Garagem": "parking_detail",
}
PERSONAL_LABELS = {"Leiloeiro(a)"}  # auctioneer's name: dropped


def page_text(raw: str) -> str:
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    t = html.unescape(re.sub(r"(?s)<[^>]+>", "\n", t))
    return re.sub(r"\n\s*\n+", "\n", t)


def labelled(text: str, label: str) -> str | None:
    match = re.search(rf"\n\s*{re.escape(label)}:\s*\n?\s*([^\n]+)", text)
    return match.group(1).strip() if match else None


def money_cents(text: str | None) -> int | None:
    if not text:
        return None
    m = re.search(r"R\$\s*([\d.]+,\d{2})", text)
    return int(m.group(1).replace(".", "").replace(",", "")) if m else None


def parse_page(caixa_id: str, raw: str) -> tuple[dict[str, object], Counter[str]]:
    text = page_text(raw)
    personal: Counter[str] = Counter()
    rec: dict[str, object] = {"caixa_id": caixa_id}
    for label, key in LABELS.items():
        rec[key] = labelled(text, label)
    for label in PERSONAL_LABELS:
        if labelled(text, label):
            personal[label] += 1
    for key in ("min_price_raw", "min_price_1st_raw", "min_price_2nd_raw"):
        rec[key.replace("_raw", "_cents")] = money_cents(rec.pop(key))  # type: ignore[arg-type]
    dates = re.findall(r"Data d[oa] ([^\n]+?) - (\d{2}/\d{2}/\d{4}) - (\d{2}h\d{2})", text)
    rec["event_dates"] = [f"{name}: {d} {h}" for name, d, h in dates] or None
    rec["has_event_date"] = bool(dates)
    cep = re.search(r"CEP: ?(\d{5}-?\d{3})", text)
    rec["cep"] = cep.group(1).replace("-", "") if cep else None
    pay = re.search(r"FORMAS DE PAGAMENTO ACEITAS:\s*\n(.+?)\nREGRAS PARA PAGAMENTO", text, re.S)
    pay_text = " ".join(pay.group(1).split()) if pay else ""
    rec["payment_text"] = pay_text or None
    rec["pay_cash_only"] = "Exclusivamente à vista" in pay_text
    rec["pay_financing"] = "financiamento" in pay_text.lower()
    rec["pay_fgts"] = "FGTS" in pay_text
    rec["pay_installments"] = "parcelamento" in pay_text.lower()
    rec["pay_consortium"] = "consórcio" in pay_text.lower()
    condo = re.search(r"Condomínio:\s*([^\n]+)", text)
    tax = re.search(r"Tributos:\s*([^\n]+)", text)
    rec["condo_rule"] = condo.group(1).strip() if condo else None
    rec["tax_rule"] = tax.group(1).strip() if tax else None
    rec["occupancy_field"] = None  # there is no occupancy field on the page
    rec["occupancy_mentioned_in_text"] = bool(re.search(r"(?i)\b(des)?ocupad[oa]\b", text))
    rec["judicial_action_mentioned"] = bool(re.search(r"(?i)a[çc][aã]o judicial", text))
    rec["preference_right_mentioned"] = bool(re.search(r"(?i)direito de prefer", text))
    rec["photo_count"] = len(set(re.findall(r"fotos/F\d+\.jpe?g", raw, re.I)))
    rec["has_registry_pdf"] = bool(re.search(r"matricula/[A-Z]{2}/\d+\.pdf", raw))
    rec["has_edital_link"] = (
        bool(re.search(r"(?i)edital[^\"']*\.pdf", raw)) or rec["edital"] is not None
    )
    return rec, personal


def main() -> None:
    listings = pl.read_parquet(OUT / "listings_latest.parquet").select(
        "caixa_id", "uf", "modality", "property_type", "price_cents", "appraisal_cents"
    )
    records, personal = [], Counter()
    for path in sorted(RAW.glob("*.html")):
        rec, pers = parse_page(path.stem, path.read_bytes().decode("utf-8", errors="replace"))
        records.append(rec)
        personal.update(pers)
    df = pl.DataFrame(records, infer_schema_length=None).join(listings, on="caixa_id", how="left")
    day = str(pl.read_parquet(OUT / "listings_latest.parquet")["snapshot_day"][0])
    df.write_parquet(OUT / f"details_{day}.parquet")
    fields = [
        c
        for c in df.columns
        if c
        not in ("caixa_id", "uf", "modality", "property_type", "price_cents", "appraisal_cents")
    ]
    coverage: dict[str, dict[str, float]] = {}
    for mod, g in [("all", df), *((k[0], v) for k, v in df.group_by(["modality"]))]:
        cov = {}
        for c in fields:
            s = g[c]
            present = (
                s.cast(pl.Boolean).fill_null(False) if s.dtype == pl.Boolean else s.is_not_null()
            )
            if s.dtype == pl.Int64 and c == "photo_count":
                present = s > 0
            cov[c] = round(100 * present.mean(), 0)
        coverage[f"{mod} (n={g.height})"] = cov
    # Does the list "Preço" equal the 1st-auction minimum, the 2nd, or the single minimum?
    a = df.filter(pl.col("min_price_1st_cents").is_not_null())
    price_vs = {
        "auction_pages": a.height,
        "list_price_eq_1st": int((a["price_cents"] == a["min_price_1st_cents"]).sum()),
        "list_price_eq_2nd": int((a["price_cents"] == a["min_price_2nd_cents"]).sum()),
        "second_over_first_median": round(
            float((a["min_price_2nd_cents"] / a["min_price_1st_cents"]).median() or 0), 2
        ),
        "second_over_appraisal_median": round(
            float((a["min_price_2nd_cents"] / a["appraisal_cents"]).median() or 0), 2
        ),
    }
    s = df.filter(pl.col("min_price_cents").is_not_null())
    price_vs["single_min_pages"] = s.height
    price_vs["list_price_eq_single_min"] = int((s["price_cents"] == s["min_price_cents"]).sum())
    out = {
        "pages": df.height,
        "by_modality": dict(Counter(df["modality"].to_list())),
        "coverage_pct": coverage,
        "personal_fields_dropped": dict(personal),
        "list_price_vs_detail": price_vs,
        "condo_rules": Counter(df["condo_rule"].drop_nulls().to_list()).most_common(6),
        "tax_rules": Counter(df["tax_rule"].drop_nulls().to_list()).most_common(6),
        "payment_texts": Counter(df["payment_text"].drop_nulls().to_list()).most_common(8),
    }
    (OUT / "details_fields.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False, default=str)
    )
    print(
        json.dumps(
            {
                k: out[k]
                for k in ("pages", "by_modality", "personal_fields_dropped", "list_price_vs_detail")
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
