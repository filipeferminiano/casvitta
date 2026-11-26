"""Loads Receita Federal CNPJ open data into cnpj_companies, keeping only real-estate companies
in São Paulo city. Public registry data; downloaded by hand from the Receita open-data portal
(dados abertos do CNPJ), monthly.

    python -m app.jobs.receita_cnpj \
        --estabelecimentos Estabelecimentos*.zip --empresas Empresas*.zip

Files are ";"-separated, Latin-1, no header. Estabelecimentos columns used (0-based): 0-2 CNPJ
(basic, order, check digits), 4 trade name, 5 registration status, 10 opening date, 11 main CNAE,
19 UF, 20 municipality (Receita/TOM code; 7107 = São Paulo). Empresas: 0 CNPJ basic, 1 legal name.
Re-running replaces the rows (upsert by CNPJ).
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import io
import sys
import zipfile
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import configure_logging, get_logger
from app.core.settings import get_settings
from app.core.time import utcnow
from app.domains.prospecting.models import CnpjCompany

log = get_logger(__name__)

REAL_ESTATE_CNAES = frozenset({"6821801", "6821802", "6822600"})  # corretagem e gestão
SAO_PAULO_CODE = "7107"
STATUS = {"01": "nula", "02": "ativa", "03": "suspensa", "04": "inapta", "08": "baixada"}
BATCH = 1000


def _rows(path: Path) -> Iterator[list[str]]:
    """Every row of a CSV, or of each CSV-like member of a zip."""
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as archive:
            for member in archive.namelist():
                with archive.open(member) as raw:
                    yield from csv.reader(io.TextIOWrapper(raw, encoding="latin-1"), delimiter=";")
    else:
        with path.open(encoding="latin-1", newline="") as handle:
            yield from csv.reader(handle, delimiter=";")


def _date(value: str) -> datetime | None:
    if len(value) != 8 or value == "00000000":
        return None
    try:
        return datetime.strptime(value, "%Y%m%d").replace(tzinfo=UTC)
    except ValueError:
        return None


def filter_establishments(paths: list[Path]) -> dict[str, dict[str, object]]:
    """CNPJ -> fields, for real-estate establishments in São Paulo city."""
    kept: dict[str, dict[str, object]] = {}
    for path in paths:
        for row in _rows(path):
            if len(row) < 21 or row[11] not in REAL_ESTATE_CNAES or row[20] != SAO_PAULO_CODE:
                continue
            cnpj = f"{row[0]}{row[1]}{row[2]}"
            kept[cnpj] = {
                "basic": row[0],
                "trade_name": row[4].strip() or None,
                "registration_status": STATUS.get(row[5], row[5]),
                "opened_on": _date(row[10]),
                "cnae": row[11],
                "uf": row[19],
            }
    return kept


def legal_names(paths: list[Path], basics: set[str]) -> dict[str, str]:
    names: dict[str, str] = {}
    for path in paths:
        for row in _rows(path):
            if len(row) > 1 and row[0] in basics:
                names[row[0]] = row[1].strip()
    return names


async def load(session: AsyncSession, establishments: list[Path], companies: list[Path]) -> int:
    kept = filter_establishments(establishments)
    names = legal_names(companies, {str(v["basic"]) for v in kept.values()})
    now = utcnow()
    rows = [
        {
            "cnpj": cnpj,
            "legal_name": names.get(str(v["basic"])) or v["trade_name"] or cnpj,
            "trade_name": v["trade_name"],
            "cnae": v["cnae"],
            "city": "São Paulo",
            "uf": v["uf"],
            "registration_status": v["registration_status"],
            "opened_on": v["opened_on"],
            "loaded_at": now,
        }
        for cnpj, v in kept.items()
    ]
    for start in range(0, len(rows), BATCH):
        chunk = rows[start : start + BATCH]
        statement = insert(CnpjCompany).values(chunk)
        await session.execute(
            statement.on_conflict_do_update(
                index_elements=["cnpj"],
                set_={k: statement.excluded[k] for k in chunk[0] if k != "cnpj"},
            )
        )
        await session.commit()
    return len(rows)


async def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.jobs.receita_cnpj")
    parser.add_argument("--estabelecimentos", nargs="+", type=Path, required=True)
    parser.add_argument("--empresas", nargs="*", type=Path, default=[])
    args = parser.parse_args(argv)
    from app.core.db import get_sessionmaker  # noqa: PLC0415

    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    async with get_sessionmaker()() as session:
        count = await load(session, args.estabelecimentos, args.empresas)
    log.info("receita_cnpj_loaded", companies=count)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1:])))
