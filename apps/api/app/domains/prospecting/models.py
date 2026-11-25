"""Broker prospecting (staff side, BO17-BO22): Casvitta's own pre-signup records of brokers and
agencies from the CRECI base.

Separate from the broker-side CRM on purpose: no table here references people, contacts, consents
or conversations, and nothing in this package imports those domains (tests/test_prospecting_
isolation.py). These tables are platform-level (no workspace_id), like interest_signups. The only
link to a customer is `converted_account_id`, set when the prospect signs up.

Contact values are encrypted at rest (app.core.crypto); lists only ever read `masked`.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.models import DemoFlag, Timestamps, UUIDPrimaryKey, str_enum
from app.domains.prospecting import ddl


class ProspectKind(StrEnum):
    PF = "pf"  # pessoa física (corretor)
    PJ = "pj"  # pessoa jurídica (imobiliária)


class ProspectCreciStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"


class ProspectStatus(StrEnum):
    NEW = "new"  # novo
    IN_CONTACT = "in_contact"  # em contato
    DEMO_BOOKED = "demo_booked"  # demo marcada
    ACTIVATED = "activated"  # ativado (first listing)
    PARKED = "parked"  # estacionado
    SUPPRESSED = "suppressed"  # suprimido: never contacted again
    CONVERTED = "converted"  # convertido: signed up, linked to an account


class Quadrant(StrEnum):
    CLOSE_NOW = "close_now"  # Fechar agora
    WIN_ATTENTION = "win_attention"  # Conquistar atenção
    SELF_SERVE = "self_serve"  # Autoatendimento
    PARK = "park"  # Estacionar


class ProspectChannel(StrEnum):
    EMAIL = "email"
    WHATSAPP = "whatsapp"
    PHONE = "phone"


class EventChannel(StrEnum):
    EMAIL = "email"
    WHATSAPP = "whatsapp"
    PHONE = "phone"
    LINKEDIN = "linkedin"
    WEB = "web"


class ConsentPurpose(StrEnum):
    OUTREACH = "outreach"  # Casvitta talking to the broker about its product


class ConsentBasis(StrEnum):
    LEGITIMATE_INTEREST = "legitimate_interest"  # B2B e-mail, opt-out in every message (LGPD)
    OPT_IN = "opt_in"  # explicit; required for WhatsApp (Meta policy)


class ConsentStatus(StrEnum):
    GRANTED = "granted"
    REVOKED = "revoked"


class ConsentSource(StrEnum):
    IMPORT = "import"  # legitimate interest recorded with the import's legal-basis note
    EMAIL_LINK = "email_link"  # confirmation page opened from a prospecting e-mail
    WEB_FORM = "web_form"  # casvitta.com.br/para-corretores, unchecked box
    PHONE_REQUEST = "phone_request"  # the prospect asked on a call; staff records it
    INBOUND = "inbound"  # asked inside a conversation the prospect started
    UNSUBSCRIBE = "unsubscribe"
    WHATSAPP_STOP = "whatsapp_stop"  # SAIR or Meta's stop preference
    BOUNCE = "bounce"
    COMPLAINT = "complaint"
    STAFF = "staff"  # verbal request recorded by staff


class ActorType(StrEnum):
    STAFF = "staff"
    AUTOMATION = "automation"
    MODEL = "model"
    CLAUDE_MCP = "claude_mcp"


class Prospect(UUIDPrimaryKey, Timestamps, DemoFlag, Base):
    __tablename__ = "prospects"
    __table_args__ = (
        UniqueConstraint("creci_uf", "creci_number", name="uq_prospects_creci"),
        Index("ix_prospects_status_quadrant", "status", "quadrant"),
    )

    kind: Mapped[ProspectKind] = mapped_column(str_enum(ProspectKind, 8))
    name: Mapped[str] = mapped_column(String(200))
    creci_uf: Mapped[str] = mapped_column(String(2))
    # Canonical "214583-F" / "28115-J": digits and the kind letter (PF and PJ numbers are separate
    # series at CRECI-SP, so the letter is part of the identity).
    creci_number: Mapped[str] = mapped_column(String(16))
    creci_status: Mapped[ProspectCreciStatus] = mapped_column(
        str_enum(ProspectCreciStatus, 16, name="creci_status")
    )
    registered_year: Mapped[int | None] = mapped_column(Integer)
    cnpj: Mapped[str | None] = mapped_column(String(14), index=True)  # digits only
    agency_prospect_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("prospects.id", ondelete="SET NULL"), index=True
    )
    agency_name: Mapped[str | None] = mapped_column(String(200))  # as written in the source
    team_size: Mapped[int | None] = mapped_column(Integer)  # PJ: brokers in the agency
    city: Mapped[str | None] = mapped_column(String(120))
    neighborhoods: Mapped[list[str]] = mapped_column(ARRAY(String(120)), default=list)
    status: Mapped[ProspectStatus] = mapped_column(
        str_enum(ProspectStatus, 16), default=ProspectStatus.NEW
    )
    owner_staff_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("staff_users.id", ondelete="SET NULL"), index=True
    )
    quadrant: Mapped[Quadrant | None] = mapped_column(str_enum(Quadrant, 16, name="quadrant"))
    quadrant_override: Mapped[Quadrant | None] = mapped_column(
        str_enum(Quadrant, 16, name="quadrant_override")
    )
    quadrant_override_reason: Mapped[str | None] = mapped_column(String(500))
    holdout: Mapped[bool] = mapped_column(Boolean, default=False)  # control group, at import
    suppressed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    suppression_reason: Mapped[str | None] = mapped_column(String(300))
    converted_account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("workspaces.id", ondelete="SET NULL")
    )
    converted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_scored_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_contacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_import_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("prospect_import_jobs.id", ondelete="SET NULL")
    )


class ProspectContactPoint(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "prospect_contact_points"
    __table_args__ = (
        UniqueConstraint("prospect_id", "channel", "value_hash", name="uq_contact_point_value"),
    )

    prospect_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("prospects.id", ondelete="CASCADE"), index=True
    )
    channel: Mapped[ProspectChannel] = mapped_column(
        str_enum(ProspectChannel, 16, name="contact_channel")
    )
    value_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    key_id: Mapped[str] = mapped_column(String(8))
    value_hash: Mapped[str] = mapped_column(String(64), index=True)  # blind index
    masked: Mapped[str] = mapped_column(String(80))
    source: Mapped[str] = mapped_column(String(80))  # "import:<job>", "manual", "places"...
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)


class ProspectConsent(UUIDPrimaryKey, Timestamps, Base):
    """One row per prospect x channel x purpose. Proof says who, when, where and the text shown."""

    __tablename__ = "prospect_consents"
    __table_args__ = (
        UniqueConstraint("prospect_id", "channel", "purpose", name="uq_prospect_consent"),
    )

    prospect_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("prospects.id", ondelete="CASCADE"), index=True
    )
    channel: Mapped[ProspectChannel] = mapped_column(
        str_enum(ProspectChannel, 16, name="contact_channel")
    )
    purpose: Mapped[ConsentPurpose] = mapped_column(str_enum(ConsentPurpose, 16))
    basis: Mapped[ConsentBasis] = mapped_column(str_enum(ConsentBasis, 24))
    status: Mapped[ConsentStatus] = mapped_column(str_enum(ConsentStatus, 16))
    source: Mapped[ConsentSource] = mapped_column(str_enum(ConsentSource, 24))
    proof: Mapped[dict[str, Any]] = mapped_column(JSONB(), default=dict)
    granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_source: Mapped[ConsentSource | None] = mapped_column(
        str_enum(ConsentSource, 24, name="consent_revoked_source")
    )


class ProspectSuppression(UUIDPrimaryKey, Base):
    """Do-not-contact list that outlives retention: a CRECI or a contact's blind index.

    `channel` NULL means every channel (the person asked to stop contact altogether).
    """

    __tablename__ = "prospect_suppressions"
    __table_args__ = (
        Index("ix_prospect_suppressions_creci", "creci_uf", "creci_number"),
        Index("ix_prospect_suppressions_hash", "value_hash"),
    )

    prospect_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("prospects.id", ondelete="SET NULL")
    )
    creci_uf: Mapped[str | None] = mapped_column(String(2))
    creci_number: Mapped[str | None] = mapped_column(String(16))
    value_hash: Mapped[str | None] = mapped_column(String(64))
    channel: Mapped[ProspectChannel | None] = mapped_column(
        str_enum(ProspectChannel, 16, name="contact_channel")
    )
    reason: Mapped[str] = mapped_column(String(300))
    source: Mapped[ConsentSource] = mapped_column(str_enum(ConsentSource, 24))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProspectEvent(UUIDPrimaryKey, Base):
    """Append-only timeline. E1 is always recomputed from this table (never stored elsewhere)."""

    __tablename__ = "prospect_events"
    __table_args__ = (Index("ix_prospect_events_prospect_time", "prospect_id", "created_at"),)

    prospect_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("prospects.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(40), index=True)  # see events.EventType
    channel: Mapped[EventChannel | None] = mapped_column(str_enum(EventChannel, 16))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB(), default=dict)
    actor_type: Mapped[ActorType] = mapped_column(str_enum(ActorType, 16))
    actor_staff_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("staff_users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ImportSourceKind(StrEnum):
    PURCHASED_LIST = "purchased_list"  # Lista comprada
    CRECI_PUBLIC = "creci_public"  # consulta pública do CRECI, feita à mão
    OTHER = "other"


class ImportStatus(StrEnum):
    UPLOADED = "uploaded"  # step 1 done: file read, columns detected
    MAPPED = "mapped"  # step 2 done: buckets counted, duplicates found
    RUNNING = "running"
    FAILED = "failed"  # resumable from `cursor`
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ImportBucket(StrEnum):
    VALID = "valid"
    INVALID_CRECI = "invalid_creci"
    SUPPRESSED = "suppressed"  # on the do-not-contact list: never imported again
    OUTSIDE_SP = "outside_sp"
    INACTIVE = "inactive"
    DUPLICATE = "duplicate"


class MatchOn(StrEnum):
    CRECI = "creci"
    CNPJ = "cnpj"
    CONTACT = "contact"  # same e-mail or phone (blind index)
    IN_FILE = "in_file"  # an earlier line of the same file has the same CRECI


class DuplicateDecision(StrEnum):
    MERGE = "merge"  # fill empty fields and add contact points to the existing record
    KEEP_EXISTING = "keep_existing"  # skip the line
    CREATE_NEW = "create_new"  # only when the match is not by CRECI


class ProspectImportJob(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "prospect_import_jobs"

    file_name: Mapped[str] = mapped_column(String(200))
    file_sha256: Mapped[str] = mapped_column(String(64))
    source_kind: Mapped[ImportSourceKind] = mapped_column(str_enum(ImportSourceKind, 24))
    source_label: Mapped[str] = mapped_column(String(200))  # "Lista CRECI-SP nov/2026"
    legal_basis_note: Mapped[str] = mapped_column(String(500))
    detected_columns: Mapped[list[str]] = mapped_column(JSONB(), default=list)
    column_mapping: Mapped[dict[str, str]] = mapped_column(JSONB(), default=dict)
    # "Todos são de São Paulo": the list was already filtered, so no city column is needed.
    all_in_sao_paulo: Mapped[bool] = mapped_column(Boolean, default=False)
    # One example per column for the mapper; contact-looking values are masked.
    samples: Mapped[dict[str, str]] = mapped_column(JSONB(), default=dict)
    counts: Mapped[dict[str, int]] = mapped_column(JSONB(), default=dict)
    status: Mapped[ImportStatus] = mapped_column(
        str_enum(ImportStatus, 16), default=ImportStatus.UPLOADED
    )
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    to_process: Mapped[int] = mapped_column(Integer, default=0)
    processed_rows: Mapped[int] = mapped_column(Integer, default=0)
    cursor: Mapped[int] = mapped_column(Integer, default=0)  # last `seq` committed
    error: Mapped[str | None] = mapped_column(String(500))
    created_by_staff_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("staff_users.id", ondelete="SET NULL")
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class ProspectImportRow(UUIDPrimaryKey, Base):
    """One line of an import, staged between review and commit (so the import can resume).

    `raw_ciphertext` holds the whole original line (it has contact values) encrypted;
    `normalized` holds only non-contact fields plus contact blind indexes and masks.
    """

    __tablename__ = "prospect_import_rows"
    __table_args__ = (
        UniqueConstraint("job_id", "line", name="uq_import_row_line"),
        Index("ix_import_rows_job_seq", "job_id", "seq"),
        Index("ix_import_rows_job_bucket", "job_id", "bucket"),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("prospect_import_jobs.id", ondelete="CASCADE")
    )
    line: Mapped[int] = mapped_column(Integer)  # 2 = first data line (1 is the header)
    seq: Mapped[int | None] = mapped_column(Integer)  # processing order (agencies first)
    raw_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    normalized: Mapped[dict[str, Any]] = mapped_column(JSONB(), default=dict)
    bucket: Mapped[ImportBucket | None] = mapped_column(str_enum(ImportBucket, 16))
    problem: Mapped[str | None] = mapped_column(String(60))  # message key for the bucket
    match_prospect_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("prospects.id", ondelete="SET NULL")
    )
    match_line: Mapped[int | None] = mapped_column(Integer)  # IN_FILE matches
    match_on: Mapped[MatchOn | None] = mapped_column(str_enum(MatchOn, 16))
    decision: Mapped[DuplicateDecision | None] = mapped_column(str_enum(DuplicateDecision, 16))
    # PF -> PJ link suggestion: an existing prospect or a PJ line of this same file.
    suggested_agency_prospect_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("prospects.id", ondelete="SET NULL")
    )
    suggested_agency_line: Mapped[int | None] = mapped_column(Integer)
    suggestion_reason: Mapped[str | None] = mapped_column(String(24))
    link_accepted: Mapped[bool] = mapped_column(Boolean, default=False)
    prospect_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("prospects.id", ondelete="SET NULL")
    )  # result, set when the line is committed


class ProspectingSetting(Base):
    """Small key/value config owned by the prospecting domain (holdout salt, reach-only flag...).

    The holdout salt is written once and never changes (the experiment depends on it).
    """

    __tablename__ = "prospecting_settings"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_by_staff_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("staff_users.id", ondelete="SET NULL")
    )


class HypothesisStatus(StrEnum):
    COLLECTING = "collecting"  # em coleta
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


class Hypothesis(UUIDPrimaryKey, Base):
    """Pre-registered hypotheses (BO20). A database trigger refuses changes to the registered
    fields once any prospect has been contacted; only status and result fields change."""

    __tablename__ = "prospecting_hypotheses"

    key: Mapped[str] = mapped_column(String(8), unique=True)  # H1, H2, H3
    statement: Mapped[str] = mapped_column(Text)
    metric: Mapped[str] = mapped_column(String(60))
    comparator: Mapped[str] = mapped_column(String(4))  # ">="
    threshold: Mapped[float] = mapped_column(Numeric(8, 3))
    confirm_rule: Mapped[str] = mapped_column(Text)  # e.g. "ratio >= 3 and CI 95% excludes 1"
    minimum_sample: Mapped[int] = mapped_column(Integer)
    evaluation_rule: Mapped[dict[str, Any]] = mapped_column(JSONB())
    registered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    status: Mapped[HypothesisStatus] = mapped_column(
        str_enum(HypothesisStatus, 16), default=HypothesisStatus.COLLECTING
    )
    result_value: Mapped[float | None] = mapped_column(Numeric(10, 4))
    ci_low: Mapped[float | None] = mapped_column(Numeric(10, 4))
    ci_high: Mapped[float | None] = mapped_column(Numeric(10, 4))
    result_details: Mapped[dict[str, Any] | None] = mapped_column(JSONB())
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


ddl.attach(Hypothesis.__table__)  # type: ignore[arg-type]
