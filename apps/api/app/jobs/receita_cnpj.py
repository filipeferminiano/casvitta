"""Loads Receita Federal CNPJ open data: every real-estate company in São Paulo city.

Public registry data, published monthly on the Receita open-data share (Nextcloud, WebDAV):
https://arquivos.receitafederal.gov.br/index.php/s/YggdBLfdninEJX9 (folders "YYYY-MM"). See
docs/runbooks/prospecting-jobs.md for the download commands.

    python -m app.jobs.receita_cnpj \
        --estabelecimentos data/2026-11/Estabelecimentos*.zip \
        --empresas data/2026-11/Empresas*.zip [--no-prospects]

Two steps:
1. cnpj_companies: every establishment whose main CNAE is real-estate brokerage or management
   (6821801, 6821802, 6822600) in São Paulo city, any registration status (upsert by CNPJ).
2. prospects: each active company not yet in the base becomes a PJ prospect with "CRECI
   pendente" (no number until staff confirm it on CRECI-SP), its registered e-mail and phones as
   encrypted contact points, and the B2B legitimate-interest basis on e-mail. Companies already in
   the base (same CNPJ) and suppressed contacts are skipped. Re-running is safe.

Files are ";"-separated, quoted, Latin-1, no header. Estabelecimentos columns (0-based): 0-2 CNPJ
(basic, order, check digits), 4 trade name, 5 registration status, 10 opening date, 11 main CNAE,
17 neighbourhood, 18 CEP, 19 UF, 20 municipality (Receita/TOM code; 7107 = São Paulo), 21-24 area
code and phone (x2), 27 e-mail. Empresas: 0 CNPJ basic, 1 legal name.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import re
import sys
import uuid
import zipfile
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

import app.models  # noqa: F401 - every table, for foreign keys across domains
from app.core.crypto import FieldCipher
from app.core.logging import configure_logging, get_logger
from app.core.settings import get_settings
from app.core.time import utcnow
from app.domains.prospecting import consent
from app.domains.prospecting.contacts import (
    add_contact_point,
    contact_hash,
    email_domain,
    normalize_email,
    normalize_phone,
)
from app.domains.prospecting.events import EventType, add_event
from app.domains.prospecting.holdout import holdout_salt, is_holdout
from app.domains.prospecting.importer import DEFAULT_LEGAL_BASIS
from app.domains.prospecting.models import (
    CnpjCompany,
    EnrichmentRecord,
    EnrichmentReview,
    Prospect,
    ProspectChannel,
    ProspectCreciStatus,
    ProspectKind,
    ProspectStatus,
    ProspectSuppression,
)

log = get_logger(__name__)

REAL_ESTATE_CNAES = frozenset({"6821801", "6821802", "6822600"})  # corretagem e gestão
SAO_PAULO_CODE = "7107"
STATUS = {"01": "nula", "02": "ativa", "03": "suspensa", "04": "inapta", "08": "baixada"}
ACTIVE = "ativa"
SOURCE_LABEL = "Receita Federal (CNPJ, dados abertos)"
BATCH = 1000
COLUMNS = 30
MIN_COLUMNS = 21  # up to the municipality
# The same e-mail domain on many companies is an accountant's, not the agency's website.
SHARED_DOMAIN_LIMIT = 3
_MUNICIPALITY = f'"{SAO_PAULO_CODE}"'.encode("latin-1")
_TRAILING_CPF = re.compile(r"\s+\d{11}$")  # individual entrepreneurs: "MARIA SILVA 12345678900"
_UPPER_WORDS = {"LTDA", "ME", "EPP", "EIRELI", "S/A", "SA", "S.A.", "SS", "CIA"}
_LOWER_WORDS = {"de", "da", "do", "das", "dos", "e"}


@dataclass(slots=True)
class Establishment:
    cnpj: str
    basic: str
    trade_name: str | None
    registration_status: str
    opened_on: datetime | None
    cnae: str
    uf: str
    neighborhood: str | None
    postal_code: str | None
    email: str | None
    phones: list[str] = field(default_factory=list)


def _lines(path: Path) -> Iterator[bytes]:
    """Raw lines of a CSV, or of each member of a zip."""
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as archive:
            for member in archive.namelist():
                with archive.open(member) as raw:
                    yield from raw
    else:
        with path.open("rb") as handle:
            yield from handle


def _parse(line: bytes) -> list[str]:
    return next(csv.reader([line.decode("latin-1")], delimiter=";"), [])


def _date(value: str) -> datetime | None:
    if len(value) != 8 or value == "00000000":
        return None
    try:
        return datetime.strptime(value, "%Y%m%d").replace(tzinfo=UTC)
    except ValueError:
        return None


def tidy(value: str | None) -> str | None:
    """Receita writes names in capitals: "IMOBILIARIA CEDRO LTDA" -> "Imobiliaria Cedro LTDA"."""
    text = " ".join((value or "").replace("*", " ").split())
    if not text:
        return None
    words = []
    for index, word in enumerate(text.split()):
        if word.upper() in _UPPER_WORDS:
            words.append(word.upper())
        elif index and word.lower() in _LOWER_WORDS:
            words.append(word.lower())
        else:
            words.append(word.capitalize())
    return " ".join(words)


def parse_establishment(row: list[str]) -> Establishment | None:
    if len(row) < MIN_COLUMNS or row[11] not in REAL_ESTATE_CNAES or row[20] != SAO_PAULO_CODE:
        return None
    row = row + [""] * (COLUMNS - len(row))  # older layouts end early; contacts are then empty
    phones = [
        phone
        for ddd, number in ((row[21], row[22]), (row[23], row[24]))
        if number.strip() and (phone := normalize_phone(f"{ddd.strip()}{number.strip()}"))
    ]
    return Establishment(
        cnpj=f"{row[0]}{row[1]}{row[2]}",
        basic=row[0],
        trade_name=tidy(row[4]),
        registration_status=STATUS.get(row[5], row[5]),
        opened_on=_date(row[10]),
        cnae=row[11],
        uf=row[19],
        neighborhood=tidy(row[17]),
        postal_code=row[18].strip() or None,
        email=normalize_email(row[27]),
        phones=list(dict.fromkeys(phones)),
    )


def filter_establishments(paths: list[Path]) -> dict[str, Establishment]:
    """CNPJ -> establishment, for real-estate establishments in São Paulo city."""
    kept: dict[str, Establishment] = {}
    for path in paths:
        for line in _lines(path):
            if _MUNICIPALITY not in line:  # cheap check before parsing ~60M lines
                continue
            item = parse_establishment(_parse(line))
            if item is not None:
                kept[item.cnpj] = item
        log.info("receita_file_read", file=path.name, kept=len(kept))
    return kept


def legal_names(paths: list[Path], basics: set[str]) -> dict[str, str]:
    names: dict[str, str] = {}
    for path in paths:
        for line in _lines(path):
            if line[1:9].decode("latin-1") not in basics:
                continue
            row = _parse(line)
            if len(row) > 1:
                names[row[0]] = _TRAILING_CPF.sub("", row[1].strip())
    return names


def own_domains(kept: dict[str, Establishment]) -> dict[str, str | None]:
    """CNPJ -> the company's own e-mail domain, leaving out free mail and shared domains."""
    domains = {cnpj: email_domain(e.email) if e.email else None for cnpj, e in kept.items()}
    counts = Counter(d for d in domains.values() if d)
    return {
        cnpj: d if d and counts[d] <= SHARED_DOMAIN_LIMIT else None for cnpj, d in domains.items()
    }


async def store_companies(
    session: AsyncSession,
    kept: dict[str, Establishment],
    names: dict[str, str],
    domains: dict[str, str | None],
) -> int:
    now = utcnow()
    rows = [
        {
            "cnpj": cnpj,
            "legal_name": (tidy(names.get(e.basic)) or e.trade_name or cnpj)[:200],
            "trade_name": e.trade_name[:200] if e.trade_name else None,
            "cnae": e.cnae,
            "city": "São Paulo",
            "uf": e.uf,
            "registration_status": e.registration_status,
            "opened_on": e.opened_on,
            "neighborhood": e.neighborhood[:120] if e.neighborhood else None,
            "postal_code": e.postal_code,
            "email_domain": domains.get(cnpj),
            "loaded_at": now,
        }
        for cnpj, e in kept.items()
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


async def create_prospects(
    session: AsyncSession,
    cipher: FieldCipher,
    kept: dict[str, Establishment],
    names: dict[str, str],
    domains: dict[str, str | None],
) -> int:
    """One PJ prospect with "CRECI pendente" per active company not yet in the base."""
    active = {c: e for c, e in kept.items() if e.registration_status == ACTIVE}
    # Whole columns: tens of thousands of CNPJs would exceed the driver's parameter limit.
    known = set(
        (await session.execute(select(Prospect.cnpj).where(Prospect.cnpj.is_not(None)))).scalars()
    )
    suppressed = set(
        (
            await session.execute(
                select(ProspectSuppression.value_hash).where(
                    ProspectSuppression.value_hash.is_not(None)
                )
            )
        ).scalars()
    )
    salt = await holdout_salt(session)
    now = utcnow()
    created = 0
    for cnpj, e in active.items():
        if cnpj in known:
            continue
        points = [
            (channel, value)
            for channel, value in _points(e)
            if contact_hash(cipher, channel, value) not in suppressed
        ]
        if len(points) < len(_points(e)):
            continue  # someone behind this company asked not to be contacted
        prospect_id = uuid.uuid4()
        name = e.trade_name or tidy(names.get(e.basic)) or cnpj
        session.add(
            Prospect(
                id=prospect_id,
                kind=ProspectKind.PJ,
                name=name[:200],
                creci_uf="SP",
                creci_number=None,
                creci_status=ProspectCreciStatus.UNKNOWN,
                registered_year=e.opened_on.year if e.opened_on else None,
                cnpj=cnpj,
                agency_name=tidy(names.get(e.basic)),
                city="São Paulo",
                neighborhoods=[e.neighborhood] if e.neighborhood else [],
                status=ProspectStatus.NEW if points else ProspectStatus.PARKED,
                holdout=is_holdout(prospect_id, salt),
            )
        )
        await session.flush()
        for index, (channel, value) in enumerate(points):
            await add_contact_point(
                session, cipher, prospect_id, channel, value, source="receita", primary=index == 0
            )
        if e.email:
            await consent.record_legitimate_interest_basis(
                session,
                prospect_id,
                {"source": SOURCE_LABEL, "legal_basis_note": DEFAULT_LEGAL_BASIS},
                now,
            )
        if domain := domains.get(cnpj):
            session.add(
                EnrichmentRecord(
                    prospect_id=prospect_id,
                    source="receita",
                    source_label="Domínio do e-mail na Receita",
                    field="website",
                    value=domain,
                    confidence=0.8,
                    collected_at=now,
                    review_status=EnrichmentReview.AUTO,
                )
            )
        add_event(session, prospect_id, EventType.IMPORTED, None, source=SOURCE_LABEL)
        created += 1
        if created % BATCH == 0:
            await session.commit()
            log.info("receita_prospects_progress", created=created)
    await session.commit()
    return created


def _points(e: Establishment) -> list[tuple[ProspectChannel, str]]:
    points: list[tuple[ProspectChannel, str]] = []
    if e.email:
        points.append((ProspectChannel.EMAIL, e.email))
    points.extend((ProspectChannel.PHONE, phone) for phone in e.phones)
    return points


async def load(
    session: AsyncSession,
    cipher: FieldCipher,
    establishments: list[Path],
    companies: list[Path],
    *,
    prospects: bool = True,
) -> tuple[int, int]:
    """(companies stored, prospects created)."""
    kept = filter_establishments(establishments)
    names = legal_names(companies, {e.basic for e in kept.values()})
    domains = own_domains(kept)
    stored = await store_companies(session, kept, names, domains)
    created = await create_prospects(session, cipher, kept, names, domains) if prospects else 0
    return stored, created


async def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.jobs.receita_cnpj")
    parser.add_argument("--estabelecimentos", nargs="+", type=Path, required=True)
    parser.add_argument("--empresas", nargs="*", type=Path, default=[])
    parser.add_argument("--no-prospects", action="store_true", help="only cnpj_companies")
    args = parser.parse_args(argv)
    from app.core.db import get_sessionmaker  # noqa: PLC0415

    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    cipher = FieldCipher.from_settings(settings)
    async with get_sessionmaker()() as session:
        stored, created = await load(
            session, cipher, args.estabelecimentos, args.empresas, prospects=not args.no_prospects
        )
    log.info("receita_cnpj_loaded", companies=stored, prospects=created)
    print(f"{stored} companies stored, {created} prospects created")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1:])))
