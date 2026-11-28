"""Download Caixa's official sale lists (and, on request, the broker list and a detail sample).

    uv run --project ../../apps/api python fetch.py --uf SP          # one state
    uv run --project ../../apps/api python fetch.py --all            # "geral" + the 27 UFs
    uv run --project ../../apps/api python fetch.py --brokers        # lista_corretores.zip
    uv run --project ../../apps/api python fetch.py --details 200    # stratified detail sample

Raw files land in raw/<YYYY-MM-DD>/ (São Paulo date) with a manifest.json holding HTTP
headers. Lists are cached per day: a second run on the same day reads the cache, a run on
another day downloads again (that is how freshness is measured). Detail pages are cached
forever (one fetch per property, ever).
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from polite import BASE, Blocked, Disallowed, PoliteClient

UFS = "AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO".split()
HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
OUT = HERE / "out"
TZ = ZoneInfo("America/Sao_Paulo")
DETAIL_LIMIT = 200  # guardrail: never more than this many detail pages


def today() -> str:
    return datetime.now(TZ).date().isoformat()


def list_url(uf: str) -> str:
    # The download page builds this URL in JS; the query string is a fixed cache-buster.
    return f"{BASE}/listaweb/Lista_imoveis_{uf}.csv"


def save(day_dir: Path, name: str, resp_body: bytes, meta: dict[str, object]) -> None:
    day_dir.mkdir(parents=True, exist_ok=True)
    (day_dir / name).write_bytes(resp_body)
    manifest_path = day_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    manifest[name] = meta
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))


def fetch_lists(client: PoliteClient, ufs: list[str]) -> None:
    day = today()
    day_dir = RAW / day
    for uf in ufs:
        url = list_url(uf)
        resp = client.get(url, cache_key=f"list:{day}")
        ctype = resp.headers.get("content-type", "")
        meta = {
            "url": url,
            "status": resp.status,
            "content_type": ctype,
            "last_modified": resp.headers.get("last-modified"),
            "etag": resp.headers.get("etag"),
            "bytes": len(resp.body),
            "fetched_at": resp.fetched_at,
            "from_cache": resp.from_cache,
        }
        if resp.status != 200 or "html" in ctype:
            print(f"{uf}: unexpected response {resp.status} {ctype}", file=sys.stderr)
            meta["error"] = True
        save(day_dir, f"Lista_imoveis_{uf}.csv", resp.body, meta)
        print(f"{uf}: {resp.status} {len(resp.body):>10,} B  last-modified={meta['last_modified']}")


def fetch_brokers(client: PoliteClient) -> None:
    day = today()
    url = f"{BASE}/listaweb/lista_corretores.zip"
    resp = client.get(url, cache_key=f"list:{day}")
    save(
        RAW / day,
        "lista_corretores.zip",
        resp.body,
        {
            "url": url,
            "status": resp.status,
            "content_type": resp.headers.get("content-type"),
            "last_modified": resp.headers.get("last-modified"),
            "bytes": len(resp.body),
            "fetched_at": resp.fetched_at,
        },
    )
    print(f"brokers: {resp.status} {len(resp.body):,} B")


def fetch_details(client: PoliteClient, limit: int) -> None:
    """Stratified sample (modality × type) from the latest parsed SP list, via its own links."""
    import polars as pl  # only needed here

    limit = min(limit, DETAIL_LIMIT)
    listings = pl.read_parquet(OUT / "listings_latest.parquet")
    rng = random.Random(20261127)
    strata: dict[tuple[str, str], list[dict[str, object]]] = defaultdict(list)
    for row in listings.filter(pl.col("detail_url").is_not_null()).iter_rows(named=True):
        strata[(row["modality"], row["property_type"])].append(row)
    for rows in strata.values():
        rng.shuffle(rows)
    # Round-robin over strata, largest first, so small strata are represented.
    order = sorted(strata, key=lambda k: -len(strata[k]))
    picked: list[dict[str, object]] = []
    while len(picked) < limit and any(strata[k] for k in order):
        for key in order:
            if strata[key] and len(picked) < limit:
                picked.append(strata[key].pop())
    out_dir = RAW / "details"
    out_dir.mkdir(parents=True, exist_ok=True)
    index = []
    for n, row in enumerate(picked, 1):
        url = str(row["detail_url"])
        resp = client.get(url)  # cached forever
        name = f"{row['caixa_id']}.html"
        (out_dir / name).write_bytes(resp.body)
        index.append(
            {
                "caixa_id": row["caixa_id"],
                "uf": row["uf"],
                "modality": row["modality"],
                "property_type": row["property_type"],
                "url": url,
                "status": resp.status,
                "bytes": len(resp.body),
                "file": name,
            }
        )
        print(f"[{n}/{len(picked)}] {resp.status} {row['caixa_id']} {row['modality']}")
    (out_dir / "index.json").write_text(json.dumps(index, indent=2, ensure_ascii=False))


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--uf", action="append", help="UF to download (repeatable)")
    parser.add_argument("--all", action="store_true", help='"geral" plus every UF')
    parser.add_argument("--brokers", action="store_true", help="download lista_corretores.zip")
    parser.add_argument("--details", type=int, default=0, help=f"detail pages (max {DETAIL_LIMIT})")
    args = parser.parse_args()
    client = PoliteClient()
    try:
        ufs = (["geral", *UFS] if args.all else []) + [u.upper() for u in args.uf or []]
        if ufs:
            fetch_lists(client, list(dict.fromkeys(ufs)))
        if args.brokers:
            fetch_brokers(client)
        if args.details:
            fetch_details(client, args.details)
    except (Blocked, Disallowed) as exc:
        print(f"STOP: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    finally:
        client.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
