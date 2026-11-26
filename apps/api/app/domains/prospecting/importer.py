"""CRECI base import (BO21): file -> column mapping -> review -> import, resumable.

1. `upload` reads the file, stores every line encrypted (it holds contact values) and suggests a
   column mapping. The job records its source and the legal-basis note (LGPD).
2. `apply_mapping` normalises each line and sorts it into one bucket: valid, invalid CRECI,
   suppressed (on the do-not-contact list), inactive, outside São Paulo, or duplicate (same CRECI
   earlier in the file or already a prospect; same CNPJ; same e-mail or phone). It also suggests
   PF -> PJ links (same phone, same company e-mail domain, same agency name).
3. Staff decide each duplicate (merge, keep existing, create new; "create new" is refused when
   the match is by CRECI, which is unique) and accept or ignore link suggestions.
4. `run_step` commits lines in `seq` order (agencies first, so links resolve), one chunk per
   transaction, and moves `cursor` forward with each chunk. It stops after a time budget and
   returns progress; calling it again continues. A failure marks the job failed and "Retomar"
   calls it again from the cursor: lines already committed are never imported twice.

Holdout is assigned when the prospect is created: hash(prospect_id, salt) mod 10 == 0.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import time
import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import CipherError, FieldCipher
from app.core.errors import AppError
from app.core.logging import get_logger
from app.core.settings import Settings
from app.core.time import utcnow
from app.domains.prospecting import consent
from app.domains.prospecting.contacts import (
    add_contact_point,
    contact_hash,
    email_domain,
    is_mobile,
    mask,
    normalize_email,
    normalize_phone,
)
from app.domains.prospecting.creci import UFS, display_creci, parse_creci
from app.domains.prospecting.events import EventType, add_event
from app.domains.prospecting.files import (
    REQUIRED,
    REQUIRED_UNLESS_ALL_SP,
    TARGETS,
    fold,
    read_file,
    samples,
    suggest_mapping,
)
from app.domains.prospecting.holdout import holdout_salt, is_holdout
from app.domains.prospecting.models import (
    DuplicateDecision,
    ImportBucket,
    ImportSourceKind,
    ImportStatus,
    MatchOn,
    Prospect,
    ProspectChannel,
    ProspectContactPoint,
    ProspectCreciStatus,
    ProspectImportJob,
    ProspectImportRow,
    ProspectKind,
    ProspectStatus,
)
from app.domains.staff.audit import Actor, record
from app.domains.staff.models import StaffUser

log = get_logger(__name__)

DEFAULT_LEGAL_BASIS = "Prospecção B2B por legítimo interesse; opt-out em toda mensagem"
TARGET_CITY = "sao paulo"
CHUNK = 200
PAGE = 50

_STATUS_WORDS: dict[str, ProspectCreciStatus] = {
    "ativo": ProspectCreciStatus.ACTIVE,
    "ativa": ProspectCreciStatus.ACTIVE,
    "regular": ProspectCreciStatus.ACTIVE,
    "active": ProspectCreciStatus.ACTIVE,
    "inativo": ProspectCreciStatus.INACTIVE,
    "inativa": ProspectCreciStatus.INACTIVE,
    "inactive": ProspectCreciStatus.INACTIVE,
    "baixado": ProspectCreciStatus.INACTIVE,
    "baixada": ProspectCreciStatus.INACTIVE,
    "suspenso": ProspectCreciStatus.SUSPENDED,
    "suspensa": ProspectCreciStatus.SUSPENDED,
    "cancelado": ProspectCreciStatus.CANCELLED,
    "cancelada": ProspectCreciStatus.CANCELLED,
    "cassado": ProspectCreciStatus.CANCELLED,
}
_YEAR = re.compile(r"(19[5-9]\d|20[0-4]\d)")
_SPLIT = re.compile(r"[,;/|]")


# ------------------------------------------------------------------ schemas


class UploadMeta(BaseModel):
    source_kind: ImportSourceKind
    source_label: str = Field(min_length=3, max_length=200)
    legal_basis_note: str = Field(default=DEFAULT_LEGAL_BASIS, min_length=10, max_length=500)

    @field_validator("source_label", "legal_basis_note")
    @classmethod
    def _clean(cls, value: str) -> str:
        return " ".join(value.split())


class MappingIn(BaseModel):
    mapping: dict[str, str]  # target -> column
    all_in_sao_paulo: bool = False  # "Todos são de São Paulo": no city column needed
    default_uf: str = Field(default="SP", min_length=2, max_length=2)

    @field_validator("default_uf")
    @classmethod
    def _uf(cls, value: str) -> str:
        upper = value.upper()
        if upper not in UFS:
            raise ValueError("invalid_uf")
        return upper


class DecisionItem(BaseModel):
    line: int
    decision: DuplicateDecision


class DecisionsIn(BaseModel):
    # Either one decision for every pending duplicate ("Mesclar todas", "Manter existentes")...
    all: DuplicateDecision | None = None
    # ...or decisions line by line.
    items: list[DecisionItem] = Field(default_factory=list, max_length=500)


class LinkIn(BaseModel):
    line: int
    accept: bool


class ImportJobOut(BaseModel):
    id: uuid.UUID
    file_name: str
    source_kind: ImportSourceKind
    source_label: str
    legal_basis_note: str
    status: ImportStatus
    detected_columns: list[str]
    column_mapping: dict[str, str]
    all_in_sao_paulo: bool
    suggested_mapping: dict[str, str]
    samples: dict[str, str]  # one example per column; contact values masked
    missing_required: list[str]
    counts: dict[str, int]
    total_rows: int
    to_process: int
    processed_rows: int
    duplicates_pending: int
    suggestions_pending: int
    error: str | None
    created_by: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    is_demo: bool


class RecordSide(BaseModel):
    name: str
    creci: str
    phone: str | None  # masked
    email: str | None  # masked
    agency: str | None
    creci_status: ProspectCreciStatus


class DuplicateOut(BaseModel):
    line: int
    match_on: MatchOn
    decision: DuplicateDecision | None
    can_create_new: bool
    existing: RecordSide
    incoming: RecordSide


class SuggestionOut(BaseModel):
    line: int
    name: str
    creci: str
    agency_name: str
    agency_creci: str
    reason: Literal["same_phone", "email_domain", "agency_name"]
    accepted: bool


class Page[T](BaseModel):
    total: int
    items: list[T]


# ------------------------------------------------------------------ shape


def _missing(mapping: dict[str, str], all_in_sao_paulo: bool) -> list[str]:
    skip = REQUIRED_UNLESS_ALL_SP if all_in_sao_paulo else ()
    return [t for t in REQUIRED if t not in mapping and t not in skip]


async def _pending(session: AsyncSession, job_id: uuid.UUID) -> tuple[int, int]:
    duplicates = (
        await session.execute(
            select(func.count()).where(
                ProspectImportRow.job_id == job_id,
                ProspectImportRow.bucket == ImportBucket.DUPLICATE,
                ProspectImportRow.decision.is_(None),
            )
        )
    ).scalar_one()
    suggestions = (
        await session.execute(
            select(func.count()).where(
                ProspectImportRow.job_id == job_id,
                ProspectImportRow.suggestion_reason.is_not(None),
                ProspectImportRow.link_accepted.is_(False),
            )
        )
    ).scalar_one()
    return duplicates, suggestions


async def job_out(session: AsyncSession, job: ProspectImportJob) -> ImportJobOut:
    duplicates, suggestions = await _pending(session, job.id)
    creator = (
        await session.get(StaffUser, job.created_by_staff_id) if job.created_by_staff_id else None
    )
    return ImportJobOut(
        id=job.id,
        file_name=job.file_name,
        source_kind=job.source_kind,
        source_label=job.source_label,
        legal_basis_note=job.legal_basis_note,
        status=job.status,
        detected_columns=list(job.detected_columns),
        column_mapping=dict(job.column_mapping),
        all_in_sao_paulo=job.all_in_sao_paulo,
        samples=dict(job.samples),
        suggested_mapping=suggest_mapping(list(job.detected_columns)),
        missing_required=_missing(dict(job.column_mapping), job.all_in_sao_paulo)
        if job.column_mapping
        else list(REQUIRED),
        counts=dict(job.counts),
        total_rows=job.total_rows,
        to_process=job.to_process,
        processed_rows=job.processed_rows,
        duplicates_pending=duplicates,
        suggestions_pending=suggestions,
        error=job.error,
        created_by=creator.name if creator else None,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
        is_demo=job.is_demo,
    )


async def _job(
    session: AsyncSession, job_id: uuid.UUID, *, lock: bool = False
) -> ProspectImportJob:
    query = select(ProspectImportJob).where(ProspectImportJob.id == job_id)
    if lock:
        query = query.with_for_update()
    job = (await session.execute(query)).scalar_one_or_none()
    if job is None:
        raise AppError("not_found", status_code=404)
    return job


async def list_jobs(session: AsyncSession) -> list[ImportJobOut]:
    jobs = (
        await session.execute(
            select(ProspectImportJob).order_by(ProspectImportJob.created_at.desc()).limit(50)
        )
    ).scalars()
    return [await job_out(session, j) for j in jobs]


async def get_job(session: AsyncSession, job_id: uuid.UUID) -> ImportJobOut:
    return await job_out(session, await _job(session, job_id))


# ------------------------------------------------------------------ 1. upload


async def upload(  # noqa: PLR0917
    session: AsyncSession,
    actor: Actor,
    cipher: FieldCipher,
    settings: Settings,
    file_name: str,
    data: bytes,
    meta: UploadMeta,
) -> ImportJobOut:
    if len(data) > settings.prospect_import_max_bytes:
        raise AppError(
            "prospecting.import_file_too_large",
            status_code=413,
            max_mb=settings.prospect_import_max_bytes // (1024 * 1024),
        )
    sha = hashlib.sha256(data).hexdigest()
    same = (
        await session.execute(
            select(ProspectImportJob.id).where(
                ProspectImportJob.file_sha256 == sha,
                ProspectImportJob.status != ImportStatus.CANCELLED,
            )
        )
    ).first()
    if same is not None:
        raise AppError("prospecting.import_same_file", status_code=409)
    parsed = read_file(file_name, data, settings.prospect_import_max_rows)
    job = ProspectImportJob(
        file_name=file_name[:200],
        file_sha256=sha,
        source_kind=meta.source_kind,
        source_label=meta.source_label,
        legal_basis_note=meta.legal_basis_note,
        detected_columns=parsed.header,
        column_mapping={},
        samples=samples(parsed),
        counts={},
        status=ImportStatus.UPLOADED,
        total_rows=len(parsed.rows),
        created_by_staff_id=actor.staff_id,
    )
    session.add(job)
    await session.flush()
    session.add_all(
        ProspectImportRow(
            job_id=job.id,
            line=index + 2,
            raw_ciphertext=cipher.encrypt(json.dumps(dict(zip(parsed.header, row, strict=True)))),
            normalized={},
        )
        for index, row in enumerate(parsed.rows)
    )
    record(
        session,
        actor,
        "prospect_import.uploaded",
        "prospect_import_jobs",
        job.id,
        file=job.file_name,
        rows=job.total_rows,
        source=job.source_label,
        legal_basis=job.legal_basis_note,
    )
    await session.flush()
    return await job_out(session, job)


# ------------------------------------------------------------------ 2. mapping + review


def _value(raw: dict[str, str], mapping: dict[str, str], target: str) -> str:
    column = mapping.get(target)
    return (raw.get(column) or "").strip() if column else ""


def _kind(value: str) -> ProspectKind | None:
    folded = fold(value)
    if folded in {"pf", "f", "fisica", "pessoa fisica", "corretor"}:
        return ProspectKind.PF
    if folded in {"pj", "j", "juridica", "pessoa juridica", "imobiliaria"}:
        return ProspectKind.PJ
    return None


def _status(value: str) -> ProspectCreciStatus:
    return (
        _STATUS_WORDS.get(fold(value), ProspectCreciStatus.UNKNOWN)
        if value
        else ProspectCreciStatus.UNKNOWN
    )


def _int(value: str) -> int | None:
    digits = re.sub(r"\D", "", value)
    return int(digits) if digits and len(digits) <= 6 else None


def extract(
    raw: dict[str, str], mapping: dict[str, str], default_uf: str, *, all_in_sao_paulo: bool = False
) -> dict[str, Any]:
    """Plain values of one line (contact values included; never stored like this)."""
    kind_hint = _kind(_value(raw, mapping, "kind"))
    creci = parse_creci(_value(raw, mapping, "creci"), kind_hint)
    uf_value = _value(raw, mapping, "creci_uf").upper()
    uf = uf_value if uf_value in UFS else (creci.uf if creci and creci.uf else default_uf)
    emails = [e for e in [normalize_email(_value(raw, mapping, "email"))] if e]
    phones = [
        p
        for p in dict.fromkeys(
            normalize_phone(_value(raw, mapping, t)) for t in ("phone", "phone_2")
        )
        if p
    ]
    year_match = _YEAR.search(_value(raw, mapping, "registered_year"))
    cnpj = re.sub(r"\D", "", _value(raw, mapping, "cnpj"))
    return {
        "name": " ".join(_value(raw, mapping, "name").split())[:200],
        "creci": creci,
        "uf": uf,
        "creci_status": _status(_value(raw, mapping, "creci_status")),
        "city": _value(raw, mapping, "city")[:120] or ("São Paulo" if all_in_sao_paulo else None),
        "neighborhoods": [
            " ".join(n.split())[:120]
            for n in _SPLIT.split(_value(raw, mapping, "neighborhoods"))
            if n.strip()
        ][:20],
        "cnpj": cnpj if len(cnpj) == 14 else None,
        "agency_name": _value(raw, mapping, "agency_name")[:200] or None,
        "registered_year": int(year_match.group(1)) if year_match else None,
        "team_size": _int(_value(raw, mapping, "team_size")),
        "emails": emails,
        "phones": phones,
    }


def _normalized(values: dict[str, Any], cipher: FieldCipher) -> dict[str, Any]:
    """What the staging row keeps in clear: no contact values, only their index and mask."""
    creci = values["creci"]
    return {
        "name": values["name"],
        "kind": creci.kind.value if creci else None,
        "creci_uf": values["uf"],
        "creci_number": creci.number if creci else None,
        "creci_status": values["creci_status"].value,
        "city": values["city"],
        "neighborhoods": values["neighborhoods"],
        "cnpj": values["cnpj"],
        "agency_name": values["agency_name"],
        "registered_year": values["registered_year"],
        "team_size": values["team_size"],
        "emails": [
            {
                "hash": contact_hash(cipher, ProspectChannel.EMAIL, e),
                "masked": mask(ProspectChannel.EMAIL, e),
                "domain": email_domain(e),
            }
            for e in values["emails"]
        ],
        "phones": [
            {
                "hash": contact_hash(cipher, ProspectChannel.PHONE, p),
                "masked": mask(ProspectChannel.PHONE, p),
                "mobile": is_mobile(p),
            }
            for p in values["phones"]
        ],
    }


def _hashes(normalized: dict[str, Any]) -> list[str]:
    return [c["hash"] for c in normalized.get("emails", []) + normalized.get("phones", [])]


async def apply_mapping(
    session: AsyncSession,
    actor: Actor,
    cipher: FieldCipher,
    job_id: uuid.UUID,
    payload: MappingIn,
) -> ImportJobOut:
    job = await _job(session, job_id, lock=True)
    if job.status not in {ImportStatus.UPLOADED, ImportStatus.MAPPED}:
        raise AppError("prospecting.import_not_editable", status_code=409)
    unknown_targets = set(payload.mapping) - set(TARGETS)
    unknown_columns = set(payload.mapping.values()) - set(job.detected_columns)
    if unknown_targets or unknown_columns:
        raise AppError("prospecting.import_mapping_invalid", status_code=422)
    missing = _missing(payload.mapping, payload.all_in_sao_paulo)
    if missing:
        raise AppError(
            "prospecting.import_mapping_missing", status_code=422, fields=", ".join(missing)
        )

    rows = list(
        (
            await session.execute(
                select(ProspectImportRow)
                .where(ProspectImportRow.job_id == job.id)
                .order_by(ProspectImportRow.line)
            )
        ).scalars()
    )
    staged = [
        (
            row,
            _normalized(
                extract(
                    json.loads(cipher.decrypt(row.raw_ciphertext)),
                    payload.mapping,
                    payload.default_uf,
                    all_in_sao_paulo=payload.all_in_sao_paulo,
                ),
                cipher,
            ),
        )
        for row in rows
    ]
    await _review(session, staged)
    counts: dict[str, int] = defaultdict(int)
    for row, normalized in staged:
        row.normalized = normalized
        counts[row.bucket.value if row.bucket else "unknown"] += 1
        if row.bucket == ImportBucket.VALID and not _hashes(normalized):
            counts["no_contact"] += 1
    _sequence(staged)
    job.column_mapping = dict(payload.mapping)
    job.all_in_sao_paulo = payload.all_in_sao_paulo
    job.counts = {"total": len(rows), **counts}
    job.to_process = sum(1 for row, _ in staged if row.seq is not None)
    job.status = ImportStatus.MAPPED
    record(
        session,
        actor,
        "prospect_import.mapped",
        "prospect_import_jobs",
        job.id,
        mapping=dict(payload.mapping),
        all_in_sao_paulo=payload.all_in_sao_paulo,
        counts=job.counts,
    )
    await session.flush()
    return await job_out(session, job)


async def _review(  # noqa: PLR0912, PLR0915
    session: AsyncSession, staged: list[tuple[ProspectImportRow, dict[str, Any]]]
) -> None:
    """Buckets, duplicate matches and PF -> PJ suggestions for every staged line."""
    keys = {(n["creci_uf"], n["creci_number"]) for _, n in staged if n["creci_number"]}
    all_hashes = {h for _, n in staged for h in _hashes(n)}
    cnpjs = {n["cnpj"] for _, n in staged if n["cnpj"]}

    suppressed_creci = await consent.suppressed_crecis(session, keys)
    suppressed_hash = await consent.suppressed_hashes(session, all_hashes)
    existing_by_creci: dict[tuple[str, str], uuid.UUID] = {}
    if keys:
        numbers = {number for _, number in keys}
        for pid, uf, number in await session.execute(
            select(Prospect.id, Prospect.creci_uf, Prospect.creci_number).where(
                Prospect.creci_number.in_(numbers)
            )
        ):
            if number is not None and (uf, number) in keys:
                existing_by_creci[(uf, number)] = pid
    existing_by_cnpj: dict[str, uuid.UUID] = {}
    if cnpjs:
        for pid, cnpj in await session.execute(
            select(Prospect.id, Prospect.cnpj).where(Prospect.cnpj.in_(cnpjs))
        ):
            if cnpj:
                existing_by_cnpj.setdefault(cnpj, pid)
    existing_by_hash: dict[str, uuid.UUID] = {}
    pj_by_hash: dict[str, uuid.UUID] = {}
    if all_hashes:
        for pid, value_hash, kind in await session.execute(
            select(ProspectContactPoint.prospect_id, ProspectContactPoint.value_hash, Prospect.kind)
            .join(Prospect, Prospect.id == ProspectContactPoint.prospect_id)
            .where(ProspectContactPoint.value_hash.in_(all_hashes))
        ):
            existing_by_hash.setdefault(value_hash, pid)
            if kind == ProspectKind.PJ:
                pj_by_hash.setdefault(value_hash, pid)
    agency_names = {fold(n["agency_name"]) for _, n in staged if n["agency_name"]}
    pj_by_name: dict[str, uuid.UUID] = {}
    if agency_names:
        for pid, name in await session.execute(
            select(Prospect.id, Prospect.name).where(Prospect.kind == ProspectKind.PJ)
        ):
            if fold(name) in agency_names:
                pj_by_name.setdefault(fold(name), pid)

    first_line: dict[tuple[str, str], int] = {}
    file_pj_hash: dict[str, int] = {}
    file_pj_domain: dict[str, int] = {}
    file_pj_name: dict[str, int] = {}
    for row, n in staged:
        row.bucket = None
        row.problem = None
        row.match_prospect_id = None
        row.match_line = None
        row.match_on = None
        row.decision = None
        row.suggested_agency_prospect_id = None
        row.suggested_agency_line = None
        row.suggestion_reason = None
        row.link_accepted = False
        key = (n["creci_uf"], n["creci_number"])
        hashes = _hashes(n)
        if not n["creci_number"] or not n["name"]:
            row.bucket, row.problem = ImportBucket.INVALID_CRECI, "creci_format"
            continue
        if key in suppressed_creci or any(suppressed_hash.get(h, "x") is None for h in hashes):
            row.bucket, row.problem = ImportBucket.SUPPRESSED, "do_not_contact"
            continue
        if n["creci_status"] in {
            s.value
            for s in (
                ProspectCreciStatus.INACTIVE,
                ProspectCreciStatus.SUSPENDED,
                ProspectCreciStatus.CANCELLED,
            )
        }:
            row.bucket, row.problem = ImportBucket.INACTIVE, n["creci_status"]
            continue
        if n["creci_uf"] != "SP" or (n["city"] and fold(n["city"]) != TARGET_CITY):
            row.bucket, row.problem = ImportBucket.OUTSIDE_SP, "city"
            continue
        if key in first_line:
            row.bucket, row.match_on, row.match_line = (
                ImportBucket.DUPLICATE,
                MatchOn.IN_FILE,
                first_line[key],
            )
            continue
        first_line[key] = row.line
        if key in existing_by_creci:
            row.bucket, row.match_on, row.match_prospect_id = (
                ImportBucket.DUPLICATE,
                MatchOn.CRECI,
                existing_by_creci[key],
            )
        elif n["cnpj"] and n["cnpj"] in existing_by_cnpj:
            row.bucket, row.match_on, row.match_prospect_id = (
                ImportBucket.DUPLICATE,
                MatchOn.CNPJ,
                existing_by_cnpj[n["cnpj"]],
            )
        elif any(h in existing_by_hash for h in hashes):
            match = next(existing_by_hash[h] for h in hashes if h in existing_by_hash)
            row.bucket, row.match_on, row.match_prospect_id = (
                ImportBucket.DUPLICATE,
                MatchOn.CONTACT,
                match,
            )
        else:
            row.bucket = ImportBucket.VALID
        if n["kind"] == ProspectKind.PJ.value:
            for h in hashes:
                file_pj_hash.setdefault(h, row.line)
            for e in n["emails"]:
                if e["domain"]:
                    file_pj_domain.setdefault(e["domain"], row.line)
            file_pj_name.setdefault(fold(n["name"]), row.line)

    # PF -> PJ suggestions, for PF lines that will be imported.
    for row, n in staged:
        if row.bucket != ImportBucket.VALID or n["kind"] != ProspectKind.PF.value:
            continue
        hashes = _hashes(n)
        domains = [e["domain"] for e in n["emails"] if e["domain"]]
        agency = fold(n["agency_name"]) if n["agency_name"] else None
        if agency_pid := next((pj_by_hash[h] for h in hashes if h in pj_by_hash), None):
            row.suggested_agency_prospect_id, row.suggestion_reason = agency_pid, "same_phone"
        elif line := next((file_pj_hash[h] for h in hashes if h in file_pj_hash), None):
            row.suggested_agency_line, row.suggestion_reason = line, "same_phone"
        elif line := next((file_pj_domain[d] for d in domains if d in file_pj_domain), None):
            row.suggested_agency_line, row.suggestion_reason = line, "email_domain"
        elif agency and agency in pj_by_name:
            row.suggested_agency_prospect_id, row.suggestion_reason = (
                pj_by_name[agency],
                "agency_name",
            )
        elif agency and agency in file_pj_name:
            row.suggested_agency_line, row.suggestion_reason = file_pj_name[agency], "agency_name"


def _sequence(staged: list[tuple[ProspectImportRow, dict[str, Any]]]) -> None:
    """Processing order: agencies first (PF links point at them), then by line."""
    todo = [
        (row, n) for row, n in staged if row.bucket in {ImportBucket.VALID, ImportBucket.DUPLICATE}
    ]
    todo.sort(key=lambda item: (item[1]["kind"] != ProspectKind.PJ.value, item[0].line))
    for row, _ in staged:
        row.seq = None
    for index, (row, _) in enumerate(todo, start=1):
        row.seq = index


# ------------------------------------------------------------------ 3. decisions


def _can_create_new(row: ProspectImportRow) -> bool:
    return row.match_on in {MatchOn.CNPJ, MatchOn.CONTACT}


async def decide(
    session: AsyncSession, actor: Actor, job_id: uuid.UUID, payload: DecisionsIn
) -> ImportJobOut:
    job = await _job(session, job_id, lock=True)
    if job.status != ImportStatus.MAPPED:
        raise AppError("prospecting.import_not_editable", status_code=409)
    base = select(ProspectImportRow).where(
        ProspectImportRow.job_id == job.id, ProspectImportRow.bucket == ImportBucket.DUPLICATE
    )
    changed = 0
    if payload.all is not None:
        if payload.all == DuplicateDecision.CREATE_NEW:
            raise AppError("prospecting.import_create_new_bulk", status_code=422)
        result = await session.execute(
            update(ProspectImportRow)
            .where(
                ProspectImportRow.job_id == job.id,
                ProspectImportRow.bucket == ImportBucket.DUPLICATE,
                ProspectImportRow.decision.is_(None),
            )
            .values(decision=payload.all)
        )
        changed = result.rowcount or 0  # type: ignore[attr-defined]
    if payload.items:
        lines = {item.line: item.decision for item in payload.items}
        rows = (await session.execute(base.where(ProspectImportRow.line.in_(lines)))).scalars()
        for row in rows:
            decision = lines[row.line]
            if decision == DuplicateDecision.CREATE_NEW and not _can_create_new(row):
                raise AppError(
                    "prospecting.import_create_new_creci", status_code=422, line=row.line
                )
            row.decision = decision
            changed += 1
    record(
        session,
        actor,
        "prospect_import.duplicates_decided",
        "prospect_import_jobs",
        job.id,
        all=payload.all.value if payload.all else None,
        changed=changed,
    )
    await session.flush()
    return await job_out(session, job)


async def set_link(
    session: AsyncSession, actor: Actor, job_id: uuid.UUID, payload: LinkIn
) -> ImportJobOut:
    job = await _job(session, job_id, lock=True)
    if job.status != ImportStatus.MAPPED:
        raise AppError("prospecting.import_not_editable", status_code=409)
    row = (
        await session.execute(
            select(ProspectImportRow).where(
                ProspectImportRow.job_id == job.id,
                ProspectImportRow.line == payload.line,
                ProspectImportRow.suggestion_reason.is_not(None),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise AppError("not_found", status_code=404)
    row.link_accepted = payload.accept
    record(
        session,
        actor,
        "prospect_import.link_" + ("accepted" if payload.accept else "ignored"),
        "prospect_import_jobs",
        job.id,
        line=row.line,
    )
    await session.flush()
    return await job_out(session, job)


def _side(n: dict[str, Any]) -> RecordSide:
    return RecordSide(
        name=n["name"],
        creci=display_creci(n["creci_uf"], n["creci_number"]),
        phone=n["phones"][0]["masked"] if n["phones"] else None,
        email=n["emails"][0]["masked"] if n["emails"] else None,
        agency=n["agency_name"],
        creci_status=ProspectCreciStatus(n["creci_status"]),
    )


async def _prospect_side(session: AsyncSession, prospect_id: uuid.UUID) -> RecordSide:
    prospect = await session.get(Prospect, prospect_id)
    if prospect is None:
        raise AppError("not_found", status_code=404)
    points = (
        await session.execute(
            select(ProspectContactPoint.channel, ProspectContactPoint.masked)
            .where(ProspectContactPoint.prospect_id == prospect_id)
            .order_by(ProspectContactPoint.is_primary.desc(), ProspectContactPoint.created_at)
        )
    ).all()
    agency = (
        await session.get(Prospect, prospect.agency_prospect_id)
        if prospect.agency_prospect_id
        else None
    )
    return RecordSide(
        name=prospect.name,
        creci=display_creci(prospect.creci_uf, prospect.creci_number),
        phone=next((m for c, m in points if c != ProspectChannel.EMAIL), None),
        email=next((m for c, m in points if c == ProspectChannel.EMAIL), None),
        agency=agency.name if agency else prospect.agency_name,
        creci_status=prospect.creci_status,
    )


async def duplicates(
    session: AsyncSession, job_id: uuid.UUID, offset: int = 0
) -> Page[DuplicateOut]:
    job = await _job(session, job_id)
    base = select(ProspectImportRow).where(
        ProspectImportRow.job_id == job.id, ProspectImportRow.bucket == ImportBucket.DUPLICATE
    )
    total = (await session.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = list(
        (
            await session.execute(base.order_by(ProspectImportRow.line).offset(offset).limit(PAGE))
        ).scalars()
    )
    by_line: dict[int, dict[str, Any]] = {}
    in_file = [r.match_line for r in rows if r.match_line is not None]
    if in_file:
        for line, normalized in await session.execute(
            select(ProspectImportRow.line, ProspectImportRow.normalized).where(
                ProspectImportRow.job_id == job.id, ProspectImportRow.line.in_(in_file)
            )
        ):
            by_line[line] = normalized
    items = []
    for row in rows:
        if row.match_on is None:
            continue
        existing = (
            _side(by_line[row.match_line])
            if row.match_line is not None
            else await _prospect_side(session, row.match_prospect_id)  # type: ignore[arg-type]
        )
        items.append(
            DuplicateOut(
                line=row.line,
                match_on=row.match_on,
                decision=row.decision,
                can_create_new=_can_create_new(row),
                existing=existing,
                incoming=_side(row.normalized),
            )
        )
    return Page[DuplicateOut](total=total, items=items)


async def suggestions(
    session: AsyncSession, job_id: uuid.UUID, offset: int = 0
) -> Page[SuggestionOut]:
    job = await _job(session, job_id)
    base = select(ProspectImportRow).where(
        ProspectImportRow.job_id == job.id, ProspectImportRow.suggestion_reason.is_not(None)
    )
    total = (await session.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = list(
        (
            await session.execute(base.order_by(ProspectImportRow.line).offset(offset).limit(PAGE))
        ).scalars()
    )
    lines = {r.suggested_agency_line for r in rows if r.suggested_agency_line is not None}
    agencies_in_file: dict[int, dict[str, Any]] = {}
    if lines:
        for line, normalized in await session.execute(
            select(ProspectImportRow.line, ProspectImportRow.normalized).where(
                ProspectImportRow.job_id == job.id, ProspectImportRow.line.in_(lines)
            )
        ):
            agencies_in_file[line] = normalized
    items = []
    for row in rows:
        if row.suggested_agency_line is not None:
            agency = agencies_in_file[row.suggested_agency_line]
            agency_name, agency_creci = (
                agency["name"],
                display_creci(agency["creci_uf"], agency["creci_number"]),
            )
        else:
            prospect = await session.get(Prospect, row.suggested_agency_prospect_id)
            if prospect is None:
                raise AppError("not_found", status_code=404)
            agency_name, agency_creci = (
                prospect.name,
                display_creci(prospect.creci_uf, prospect.creci_number),
            )
        items.append(
            SuggestionOut(
                line=row.line,
                name=row.normalized["name"],
                creci=display_creci(row.normalized["creci_uf"], row.normalized["creci_number"]),
                agency_name=agency_name,
                agency_creci=agency_creci,
                reason=row.suggestion_reason,
                accepted=row.link_accepted,
            )
        )
    return Page[SuggestionOut](total=total, items=items)


# ------------------------------------------------------------------ 4. run (resumable)


def error_reason(exc: Exception) -> str:
    """A code the screen turns into words ("conexão com o banco"); never the raw message."""
    if isinstance(exc, DBAPIError | OSError | TimeoutError):
        return "database"
    if isinstance(exc, CipherError):
        return "encryption"
    return "unexpected"


async def cancel(session: AsyncSession, actor: Actor, job_id: uuid.UUID) -> ImportJobOut:
    job = await _job(session, job_id, lock=True)
    if job.status not in {ImportStatus.UPLOADED, ImportStatus.MAPPED}:
        raise AppError("prospecting.import_not_editable", status_code=409)
    job.status = ImportStatus.CANCELLED
    record(session, actor, "prospect_import.cancelled", "prospect_import_jobs", job.id)
    await session.flush()
    return await job_out(session, job)


async def run_step(
    session: AsyncSession,
    actor: Actor,
    cipher: FieldCipher,
    settings: Settings,
    job_id: uuid.UUID,
) -> ImportJobOut:
    """Commits chunks until done or the time budget is spent. Safe to call again at any time."""
    deadline = time.monotonic() + settings.prospect_import_step_seconds
    job = await _job(session, job_id, lock=True)
    if job.status == ImportStatus.COMPLETED:
        return await job_out(session, job)
    if job.status not in {ImportStatus.MAPPED, ImportStatus.RUNNING, ImportStatus.FAILED}:
        raise AppError("prospecting.import_not_ready", status_code=409)
    if job.status == ImportStatus.MAPPED:
        pending, _ = await _pending(session, job.id)
        if pending:
            raise AppError("prospecting.import_duplicates_pending", status_code=409, count=pending)
        record(
            session,
            actor,
            "prospect_import.started",
            "prospect_import_jobs",
            job.id,
            to_process=job.to_process,
        )
    job.status = ImportStatus.RUNNING
    job.error = None
    job.started_at = job.started_at or utcnow()
    await session.commit()

    salt = await holdout_salt(session)
    await session.commit()
    while True:
        try:
            done = await _chunk(session, actor, cipher, job_id, salt)
        except Exception as exc:
            await session.rollback()
            log.exception("prospect_import_failed", job_id=str(job_id))
            job = await _job(session, job_id, lock=True)
            job.status = ImportStatus.FAILED
            job.error = error_reason(exc)
            record(
                session,
                actor,
                "prospect_import.failed",
                "prospect_import_jobs",
                job.id,
                cursor=job.cursor,
            )
            await session.commit()
            return await job_out(session, job)
        if done or time.monotonic() >= deadline:
            break
    job = await _job(session, job_id)
    return await job_out(session, job)


async def _chunk(
    session: AsyncSession,
    actor: Actor,
    cipher: FieldCipher,
    job_id: uuid.UUID,
    salt: str,
) -> bool:
    """One transaction: lines after the cursor, up to CHUNK. True when the job is complete."""
    # Two "run" calls on the same job never interleave: the second waits for this chunk.
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"prospect_import:{job_id}"}
    )
    job = await _job(session, job_id, lock=True)
    if job.status != ImportStatus.RUNNING:
        await session.commit()
        return True
    rows = list(
        (
            await session.execute(
                select(ProspectImportRow)
                .where(
                    ProspectImportRow.job_id == job.id,
                    ProspectImportRow.seq.is_not(None),
                    ProspectImportRow.seq > job.cursor,
                )
                .order_by(ProspectImportRow.seq)
                .limit(CHUNK)
            )
        ).scalars()
    )
    if not rows:
        job.status = ImportStatus.COMPLETED
        job.finished_at = utcnow()
        record(
            session,
            actor,
            "prospect_import.completed",
            "prospect_import_jobs",
            job.id,
            processed=job.processed_rows,
            counts=dict(job.counts),
        )
        await session.commit()
        return True
    now = utcnow()
    for row in rows:
        await _commit_row(session, actor, cipher, job, row, salt, now)
        job.cursor = row.seq  # type: ignore[assignment]
        job.processed_rows += 1
    await session.commit()
    return False


async def _line_prospect(session: AsyncSession, job_id: uuid.UUID, line: int) -> uuid.UUID | None:
    return (
        await session.execute(
            select(ProspectImportRow.prospect_id).where(
                ProspectImportRow.job_id == job_id, ProspectImportRow.line == line
            )
        )
    ).scalar_one_or_none()


async def _commit_row(  # noqa: PLR0917
    session: AsyncSession,
    actor: Actor,
    cipher: FieldCipher,
    job: ProspectImportJob,
    row: ProspectImportRow,
    salt: str,
    now: datetime,
) -> None:
    values = extract(
        json.loads(cipher.decrypt(row.raw_ciphertext)),
        dict(job.column_mapping),
        row.normalized.get("creci_uf") or "SP",
        all_in_sao_paulo=job.all_in_sao_paulo,
    )
    if row.bucket == ImportBucket.DUPLICATE and row.decision == DuplicateDecision.KEEP_EXISTING:
        return
    target: uuid.UUID | None = None
    if row.bucket == ImportBucket.DUPLICATE and row.decision == DuplicateDecision.MERGE:
        target = (
            await _line_prospect(session, job.id, row.match_line)
            if row.match_line is not None
            else row.match_prospect_id
        )
    else:
        # A concurrent import may have created the same CRECI since the review: merge then.
        target = (
            await session.execute(
                select(Prospect.id).where(
                    Prospect.creci_uf == row.normalized["creci_uf"],
                    Prospect.creci_number == row.normalized["creci_number"],
                )
            )
        ).scalar_one_or_none()
    if target is not None:
        await _merge(session, actor, cipher, job, row, values, target, now)
        row.prospect_id = target
        return
    prospect = await _create(session, actor, cipher, job, row, values, salt, now)
    row.prospect_id = prospect.id


async def _agency_id(
    session: AsyncSession, job: ProspectImportJob, row: ProspectImportRow
) -> uuid.UUID | None:
    if not row.link_accepted:
        return None
    if row.suggested_agency_prospect_id is not None:
        return row.suggested_agency_prospect_id
    if row.suggested_agency_line is not None:
        return await _line_prospect(session, job.id, row.suggested_agency_line)
    return None


async def _add_points(
    session: AsyncSession,
    cipher: FieldCipher,
    job: ProspectImportJob,
    prospect_id: uuid.UUID,
    values: dict[str, Any],
) -> int:
    """Adds contact points that are not on the do-not-contact list. Returns how many it added."""
    candidates = [(ProspectChannel.EMAIL, e) for e in values["emails"]] + [
        (ProspectChannel.PHONE, p) for p in values["phones"]
    ]
    blocked = await consent.suppressed_hashes(
        session, {contact_hash(cipher, c, v) for c, v in candidates}
    )
    has_any = (
        await session.execute(
            select(func.count()).where(ProspectContactPoint.prospect_id == prospect_id)
        )
    ).scalar_one()
    added = 0
    for index, (channel, value) in enumerate(candidates):
        if contact_hash(cipher, channel, value) in blocked:
            continue
        point = await add_contact_point(
            session,
            cipher,
            prospect_id,
            channel,
            value,
            source=f"import:{job.id}",
            confidence=1.0,
            primary=not has_any and index == 0,
        )
        added += point is not None
    return added


async def _create(  # noqa: PLR0917
    session: AsyncSession,
    actor: Actor,
    cipher: FieldCipher,
    job: ProspectImportJob,
    row: ProspectImportRow,
    values: dict[str, Any],
    salt: str,
    now: datetime,
) -> Prospect:
    creci = values["creci"]
    prospect_id = uuid.uuid4()
    prospect = Prospect(
        id=prospect_id,
        kind=creci.kind,
        name=values["name"],
        creci_uf=values["uf"],
        creci_number=creci.number,
        creci_status=values["creci_status"],
        registered_year=values["registered_year"],
        cnpj=values["cnpj"],
        agency_prospect_id=await _agency_id(session, job, row),
        agency_name=values["agency_name"],
        team_size=values["team_size"],
        city=values["city"],
        neighborhoods=values["neighborhoods"],
        status=ProspectStatus.NEW,
        holdout=is_holdout(prospect_id, salt),
        source_import_id=job.id,
        is_demo=job.is_demo,
    )
    session.add(prospect)
    await session.flush()
    added = await _add_points(session, cipher, job, prospect.id, values)
    if not added:
        prospect.status = ProspectStatus.PARKED  # no contact point at all: gate before scoring
    if values["emails"] and added:
        await consent.record_legitimate_interest(session, prospect.id, job, now)
    add_event(
        session,
        prospect.id,
        EventType.IMPORTED,
        actor,
        source=job.source_label,
        import_job_id=str(job.id),
        line=row.line,
    )
    if prospect.agency_prospect_id:
        add_event(
            session,
            prospect.id,
            EventType.LINKED_TO_AGENCY,
            actor,
            agency_prospect_id=str(prospect.agency_prospect_id),
        )
    return prospect


async def _merge(  # noqa: PLR0917
    session: AsyncSession,
    actor: Actor,
    cipher: FieldCipher,
    job: ProspectImportJob,
    row: ProspectImportRow,
    values: dict[str, Any],
    target: uuid.UUID,
    now: datetime,
) -> None:
    """Fills what the existing record lacks; never overwrites what it has."""
    prospect = await session.get(Prospect, target, with_for_update=True)
    if prospect is None:
        raise AppError("not_found", status_code=404)
    filled: list[str] = []
    for field in ("cnpj", "agency_name", "team_size", "city", "registered_year"):
        if getattr(prospect, field) in (None, "") and values[field] not in (None, ""):
            setattr(prospect, field, values[field])
            filled.append(field)
    new_hoods = [n for n in values["neighborhoods"] if n not in prospect.neighborhoods]
    if new_hoods:
        prospect.neighborhoods = [*prospect.neighborhoods, *new_hoods][:20]
        filled.append("neighborhoods")
    if (
        prospect.creci_status == ProspectCreciStatus.UNKNOWN
        and values["creci_status"] != ProspectCreciStatus.UNKNOWN
    ):
        prospect.creci_status = values["creci_status"]
        filled.append("creci_status")
    if prospect.agency_prospect_id is None and (agency := await _agency_id(session, job, row)):
        prospect.agency_prospect_id = agency
        filled.append("agency_prospect_id")
    added = 0
    if prospect.suppressed_at is None:
        added = await _add_points(session, cipher, job, prospect.id, values)
        if added and values["emails"]:
            await consent.record_legitimate_interest(session, prospect.id, job, now)
        if added and prospect.status == ProspectStatus.PARKED and not prospect.last_contacted_at:
            prospect.status = ProspectStatus.NEW
    add_event(
        session,
        prospect.id,
        EventType.MERGED,
        actor,
        source=job.source_label,
        import_job_id=str(job.id),
        line=row.line,
        fields=filled,
        contact_points_added=added,
    )


# ------------------------------------------------------------------ report


REPORT_HEADER = ["linha", "nome", "creci", "resultado", "motivo", "decisao"]


async def report_csv(session: AsyncSession, actor: Actor, job_id: uuid.UUID) -> tuple[str, str]:
    """Every line with its bucket and what happened to it. No contact values."""
    job = await _job(session, job_id)
    rows = (
        await session.execute(
            select(ProspectImportRow)
            .where(ProspectImportRow.job_id == job.id)
            .order_by(ProspectImportRow.line)
        )
    ).scalars()
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(REPORT_HEADER)
    for row in rows:
        n = row.normalized or {}
        creci = display_creci(n["creci_uf"], n["creci_number"]) if n.get("creci_number") else ""
        if row.prospect_id is not None:
            result = "importada" if row.bucket == ImportBucket.VALID else "mesclada"
        elif row.decision == DuplicateDecision.KEEP_EXISTING:
            result = "mantido o existente"
        elif row.seq is not None:
            result = "pendente"
        else:
            result = REPORT_BUCKETS.get(row.bucket.value if row.bucket else "", "não revisada")
        writer.writerow(
            [
                row.line,
                n.get("name", ""),
                creci,
                result,
                row.problem or (row.match_on.value if row.match_on else ""),
                row.decision.value if row.decision else "",
            ]
        )
    record(session, actor, "prospect_import.report_downloaded", "prospect_import_jobs", job.id)
    await session.flush()
    return f"importacao-{job.created_at:%Y%m%d}-{str(job.id)[:8]}.csv", out.getvalue()


REPORT_BUCKETS = {
    "invalid_creci": "CRECI inválido",
    "suppressed": "não contatar",
    "outside_sp": "fora de São Paulo",
    "inactive": "inativo",
}
