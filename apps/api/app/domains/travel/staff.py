"""Staff side of Casvitta Viagens: the host verification queue (no mockup; follows BO2's
queue, detail and audit patterns, recorded in docs/mockups/DEVIATIONS.md).

Cross-tenant reads (staff tooling). Opening a document and every decision go to the audit log
with who, when and why; documents are streamed, never given a public URL.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.tenancy import cross_tenant
from app.domains.accounts.models import AuditLog, BrokerProfile
from app.domains.prospecting.creci import display_creci
from app.domains.prospecting.models import CnpjCompany
from app.domains.staff import audit
from app.domains.staff.audit import Actor
from app.domains.travel.hosting import REQUIRED_CHECKS, check_status, set_check
from app.domains.travel.models import (
    CheckStatus,
    Host,
    HostCheck,
    HostDocument,
    HostDocumentKind,
    HostKind,
    Stay,
    StayStatus,
)
from app.domains.travel.schemas import SourceKind
from app.domains.travel.stays import SOURCE_KINDS, host_verified
from app.integrations.storage.port import StoragePort

HostTab = Literal["in_review", "verified", "rejected", "all"]
TABS: tuple[HostTab, ...] = ("in_review", "verified", "rejected", "all")
ENTITY = "travel_host"


class HostQueueItem(BaseModel):
    id: uuid.UUID
    display_name: str
    kind: HostKind
    source_kind: SourceKind
    submitted_at: datetime | None
    waiting_hours: int | None
    verified: bool
    checks: dict[str, CheckStatus]
    stays_count: int
    is_demo: bool


class HostQueue(BaseModel):
    items: list[HostQueueItem]
    counts: dict[str, int]


class CnpjLookup(BaseModel):
    """What the Receita open data says (loaded by app.jobs.receita_cnpj; may not cover the city)."""

    found: bool
    legal_name: str | None = None
    trade_name: str | None = None
    registration_status: str | None = None
    cnae: str | None = None
    city: str | None = None
    uf: str | None = None


class StaffHostDocument(BaseModel):
    id: uuid.UUID
    kind: HostDocumentKind
    filename: str
    content_type: str
    size_bytes: int
    uploaded_at: datetime


class StaffHostStay(BaseModel):
    code: str
    title: str
    status: StayStatus


class StaffAuditEntry(BaseModel):
    action: str
    actor: str
    reason: str | None
    details: dict[str, object]
    occurred_at: datetime


class StaffHostDetail(HostQueueItem):
    whatsapp_e164: str | None
    cnpj: str | None
    cnpj_lookup: CnpjLookup | None
    cadastur_number: str | None
    cadastur_expires_on: date | None
    creci: str | None
    creci_verified_at: datetime | None
    required: list[HostCheck]
    review_reason: str | None
    documents: list[StaffHostDocument]
    stays: list[StaffHostStay]
    history: list[StaffAuditEntry]


class CheckDecisionIn(BaseModel):
    check: HostCheck
    status: Literal["valid", "invalid"]
    # Required to refuse: the host reads it in the onboarding ("Motivo da última análise").
    reason: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _reason(self) -> CheckDecisionIn:
        if self.status == "invalid" and not (self.reason and len(self.reason.strip()) >= 3):
            raise ValueError("reason_required")
        return self


def _tab_of(host: Host, today: date, broker: BrokerProfile | None) -> HostTab:
    statuses = [check_status(host, c) for c in REQUIRED_CHECKS[host.kind]]
    if any(s == CheckStatus.INVALID for s in statuses):
        return "rejected"
    if host_verified(host, broker, today):
        return "verified"
    return "in_review"


def _item(host: Host, broker: BrokerProfile | None, stays: int, now: datetime) -> HostQueueItem:
    waiting = None
    if host.submitted_at is not None:
        waiting = int((now - host.submitted_at).total_seconds() // 3600)
    return HostQueueItem(
        id=host.id,
        display_name=host.display_name,
        kind=host.kind,
        source_kind=SOURCE_KINDS[host.kind],
        submitted_at=host.submitted_at,
        waiting_hours=waiting,
        verified=host_verified(host, broker, now.date()),
        checks={c.value: check_status(host, c) for c in REQUIRED_CHECKS[host.kind]},
        stays_count=stays,
        is_demo=host.is_demo,
    )


async def _hosts(session: AsyncSession) -> list[tuple[Host, BrokerProfile | None, int]]:
    stays = select(Stay.host_id, func.count().label("n")).group_by(Stay.host_id).subquery()
    rows = (
        await session.execute(
            select(Host, BrokerProfile, func.coalesce(stays.c.n, 0))
            .outerjoin(BrokerProfile, BrokerProfile.id == Host.broker_profile_id)
            .outerjoin(stays, stays.c.host_id == Host.id)
            # Hosts who sent the verification first, oldest first; then the rest.
            .order_by(Host.submitted_at.is_(None), Host.submitted_at, Host.created_at)
        )
    ).all()
    return [(h, b, int(n)) for h, b, n in rows]


async def queue(session: AsyncSession, tab: HostTab, now: datetime) -> HostQueue:
    with cross_tenant(session):
        rows = await _hosts(session)
    today = now.date()
    counts = dict.fromkeys(TABS, 0)
    items = []
    for host, broker, stays in rows:
        # In review means the host asked: drafts that never submitted stay out of the queue.
        host_tab = _tab_of(host, today, broker)
        if host_tab == "in_review" and host.submitted_at is None:
            continue
        counts[host_tab] += 1
        counts["all"] += 1
        if tab in ("all", host_tab):
            items.append(_item(host, broker, stays, now))
    return HostQueue(items=items, counts=counts)


async def _load(session: AsyncSession, host_id: uuid.UUID) -> tuple[Host, BrokerProfile | None]:
    with cross_tenant(session):
        row = (
            await session.execute(
                select(Host, BrokerProfile)
                .outerjoin(BrokerProfile, BrokerProfile.id == Host.broker_profile_id)
                .where(Host.id == host_id)
            )
        ).first()
    if row is None:
        raise AppError("not_found", status_code=404)
    return row[0], row[1]


async def detail(session: AsyncSession, host_id: uuid.UUID, now: datetime) -> StaffHostDetail:
    host, broker = await _load(session, host_id)
    with cross_tenant(session):
        documents = (
            await session.scalars(
                select(HostDocument)
                .where(HostDocument.host_id == host.id)
                .order_by(HostDocument.created_at)
            )
        ).all()
        stays = (
            await session.scalars(select(Stay).where(Stay.host_id == host.id).order_by(Stay.code))
        ).all()
    company = await session.get(CnpjCompany, host.cnpj) if host.cnpj else None
    history = (
        await session.scalars(
            select(AuditLog)
            .where(AuditLog.entity == ENTITY, AuditLog.entity_id == str(host.id))
            .order_by(AuditLog.occurred_at.desc())
            .limit(50)
        )
    ).all()
    base = _item(host, broker, len(stays), now)
    return StaffHostDetail(
        **base.model_dump(),
        whatsapp_e164=host.whatsapp_e164,
        cnpj=host.cnpj,
        cnpj_lookup=(
            None
            if host.cnpj is None
            else CnpjLookup(found=False)
            if company is None
            else CnpjLookup(
                found=True,
                legal_name=company.legal_name,
                trade_name=company.trade_name,
                registration_status=company.registration_status,
                cnae=company.cnae,
                city=company.city,
                uf=company.uf,
            )
        ),
        cadastur_number=host.cadastur_number,
        cadastur_expires_on=host.cadastur_expires_on,
        creci=(
            display_creci(broker.creci_state, broker.creci_number)
            if broker and broker.creci_state and broker.creci_number
            else None
        ),
        creci_verified_at=broker.creci_verified_at if broker else None,
        required=REQUIRED_CHECKS[host.kind],
        review_reason=host.review_reason,
        documents=[
            StaffHostDocument(
                id=d.id,
                kind=d.kind,
                filename=d.filename,
                content_type=d.content_type,
                size_bytes=d.size_bytes,
                uploaded_at=d.created_at,
            )
            for d in documents
        ],
        stays=[StaffHostStay(code=s.code, title=s.title, status=s.status) for s in stays],
        history=[
            StaffAuditEntry(
                action=e.action,
                actor=e.actor,
                reason=e.reason,
                details=dict(e.details or {}),
                occurred_at=e.occurred_at,
            )
            for e in history
        ],
    )


async def open_document(
    session: AsyncSession,
    storage: StoragePort,
    actor: Actor,
    host_id: uuid.UUID,
    document_id: uuid.UUID,
) -> tuple[bytes, str, str]:
    """The file's bytes, type and name. Every opening is audited (LGPD: staff reads of personal
    data are logged)."""
    host, _ = await _load(session, host_id)
    with cross_tenant(session):
        document = await session.scalar(
            select(HostDocument).where(
                HostDocument.id == document_id, HostDocument.host_id == host.id
            )
        )
    if document is None:
        raise AppError("not_found", status_code=404)
    data = await storage.get(document.storage_key)
    audit.record(
        session,
        actor,
        "travel_host.document_opened",
        ENTITY,
        host.id,
        document=str(document.id),
        kind=document.kind.value,
    )
    return data, document.content_type, document.filename


async def decide(
    session: AsyncSession, actor: Actor, host_id: uuid.UUID, data: CheckDecisionIn
) -> None:
    host, _ = await _load(session, host_id)
    if data.check not in REQUIRED_CHECKS[host.kind]:
        raise AppError("travel.check_not_required", status_code=409)
    status = CheckStatus.VALID if data.status == "valid" else CheckStatus.INVALID
    with cross_tenant(session):
        set_check(host, data.check, status)
        if status == CheckStatus.INVALID:
            host.review_reason = data.reason
        audit.record(
            session,
            actor,
            "travel_host.check_decided",
            ENTITY,
            host.id,
            reason=data.reason,
            check=data.check.value,
            status=status.value,
        )
        await session.flush()
