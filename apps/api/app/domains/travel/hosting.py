"""The host's side of Casvitta Viagens (TR-C): profile and verification, stays, prices,
calendar, iCal, publishing, booking requests and the dashboard.

Every function runs on a session bound to the host's workspace (get_tenant_session), so the
tenancy layer confines reads and writes. Casvitta takes no payment: accepting a request holds
the dates for 24 h while guest and host agree on the contract and the deposit between them.
"""

from __future__ import annotations

import secrets
import statistics
import uuid
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import AppError
from app.core.settings import Settings
from app.core.tenancy import cross_tenant
from app.core.time import format_date
from app.domains.accounts.models import BrokerProfile, Workspace
from app.domains.contacts.models import Person
from app.domains.prospecting.creci import display_creci
from app.domains.seo.service import submit_urls
from app.domains.travel import calendar
from app.domains.travel.models import (
    BlockSource,
    BookingRequest,
    CheckStatus,
    Destination,
    Host,
    HostCheck,
    HostDocument,
    HostDocumentKind,
    HostKind,
    IcalFeed,
    RateKind,
    RequestStatus,
    Stay,
    StayCalendarBlock,
    StayRatePeriod,
    StayStatus,
)
from app.domains.travel.pricing import quote
from app.domains.travel.schemas import (
    BlockIn,
    DestinationRef,
    HostBlockOut,
    HostChecksOut,
    HostDashboard,
    HostDocumentOut,
    HostIn,
    HostPrivateOut,
    HostRequestOut,
    HostStayOut,
    HostStaySummary,
    IcalFeedIn,
    IcalFeedOut,
    PublishBlocker,
    RatePeriodOut,
    RatesIn,
    RequestChecks,
    RespondOut,
    StayIn,
    TravelPlaceRef,
)
from app.domains.travel.stays import SOURCE_KINDS, host_verified, to_rate
from app.integrations.ical.port import IcalPort
from app.integrations.search_index.port import SearchIndexPort
from app.integrations.storage.port import StoragePort
from app.integrations.whatsapp.port import TemplateMessage, WhatsAppPort

REQUIRED_CHECKS: dict[HostKind, list[HostCheck]] = {
    HostKind.OWNER: [HostCheck.IDENTITY, HostCheck.OWNERSHIP],
    HostKind.INN_HOTEL: [HostCheck.CNPJ, HostCheck.CADASTUR],
    HostKind.MANAGER: [HostCheck.IDENTITY, HostCheck.CNPJ],
    HostKind.BROKER: [],  # the CRECI check is the broker profile's (rule 1)
}
REQUIRED_DOCUMENTS: dict[HostKind, list[HostDocumentKind]] = {
    HostKind.OWNER: [HostDocumentKind.IDENTITY, HostDocumentKind.OWNERSHIP],
    HostKind.INN_HOTEL: [HostDocumentKind.IDENTITY],
    HostKind.MANAGER: [HostDocumentKind.IDENTITY, HostDocumentKind.MANAGEMENT_CONTRACT],
    HostKind.BROKER: [],
}
DOCUMENT_TYPES = {"application/pdf", "image/jpeg", "image/png"}
MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
OPEN = (RequestStatus.NEW, RequestStatus.CONTRACT_SENT)
DASHBOARD_DAYS = 30
_CODE_ALPHABET = "0123456789"

_STATUS_FIELD = {
    HostCheck.IDENTITY: "identity_status",
    HostCheck.OWNERSHIP: "ownership_status",
    HostCheck.CNPJ: "cnpj_status",
    HostCheck.CADASTUR: "cadastur_status",
}
_DOC_CHECK = {
    HostDocumentKind.IDENTITY: HostCheck.IDENTITY,
    HostDocumentKind.OWNERSHIP: HostCheck.OWNERSHIP,
    HostDocumentKind.CADASTUR: HostCheck.CADASTUR,
}


def check_status(host: Host, check: HostCheck) -> CheckStatus:
    value: CheckStatus = getattr(host, _STATUS_FIELD[check])
    return value


def set_check(host: Host, check: HostCheck, status: CheckStatus) -> None:
    setattr(host, _STATUS_FIELD[check], status)


# --- Profile and verification -------------------------------------------------------------------


async def get_host(session: AsyncSession) -> Host | None:
    return await session.scalar(select(Host))


async def require_host(session: AsyncSession) -> Host:
    host = await get_host(session)
    if host is None:
        raise AppError("travel.host_missing", status_code=404)
    return host


async def _broker(session: AsyncSession, host: Host) -> BrokerProfile | None:
    if host.broker_profile_id is None:
        return None
    return await session.get(BrokerProfile, host.broker_profile_id)


async def upsert_host(session: AsyncSession, user_id: uuid.UUID, data: HostIn) -> Host:
    host = await get_host(session)
    if host is None:
        host = Host(kind=data.kind, display_name=data.display_name)
        session.add(host)
    elif host.kind != data.kind:
        # A new kind starts its checks over.
        for check in HostCheck:
            set_check(host, check, CheckStatus.NOT_INFORMED)
        host.submitted_at = None
    host.kind = data.kind
    host.display_name = data.display_name
    host.whatsapp_e164 = data.whatsapp
    if data.kind == HostKind.BROKER:
        profile = await session.scalar(
            select(BrokerProfile).where(BrokerProfile.user_id == user_id)
        )
        if profile is None:
            raise AppError("no_broker_profile", status_code=409)
        host.broker_profile_id = profile.id
    else:
        host.broker_profile_id = None
    if data.cnpj != host.cnpj:
        host.cnpj = data.cnpj
        host.cnpj_status = CheckStatus.PENDING if data.cnpj else CheckStatus.NOT_INFORMED
    if (data.cadastur_number, data.cadastur_expires_on) != (
        host.cadastur_number,
        host.cadastur_expires_on,
    ):
        host.cadastur_number = data.cadastur_number
        host.cadastur_expires_on = data.cadastur_expires_on
        host.cadastur_status = (
            CheckStatus.PENDING if data.cadastur_number else CheckStatus.NOT_INFORMED
        )
    for check in REQUIRED_CHECKS[data.kind]:
        if check_status(host, check) == CheckStatus.NOT_INFORMED and check in (
            HostCheck.IDENTITY,
            HostCheck.OWNERSHIP,
        ):
            set_check(host, check, CheckStatus.PENDING)
    await session.flush()
    return host


async def add_document(
    session: AsyncSession,
    storage: StoragePort,
    host: Host,
    kind: HostDocumentKind,
    *,
    filename: str,
    content_type: str,
    data: bytes,
) -> HostDocument:
    if content_type not in DOCUMENT_TYPES:
        raise AppError("travel.document_type", status_code=422)
    if not data or len(data) > MAX_DOCUMENT_BYTES:
        raise AppError("travel.document_size", status_code=422)
    safe = "".join(c for c in filename if c.isalnum() or c in "._-")[-80:] or "documento"
    key = f"private/travel/hosts/{host.id}/{uuid.uuid4().hex}-{safe}"
    await storage.put(key, data, content_type)
    document = HostDocument(
        host_id=host.id,
        kind=kind,
        storage_key=key,
        filename=filename[:200],
        content_type=content_type,
        size_bytes=len(data),
    )
    session.add(document)
    check = _DOC_CHECK.get(kind)
    # A new file reopens a rejected check: staff look again.
    if check and check_status(host, check) in (CheckStatus.NOT_INFORMED, CheckStatus.INVALID):
        set_check(host, check, CheckStatus.PENDING)
    await session.flush()
    return document


async def _documents(session: AsyncSession, host: Host) -> list[HostDocument]:
    return list(
        (
            await session.scalars(
                select(HostDocument)
                .where(HostDocument.host_id == host.id)
                .order_by(HostDocument.created_at)
            )
        ).all()
    )


def _missing(host: Host, documents: list[HostDocument]) -> list[HostDocumentKind]:
    sent = {d.kind for d in documents}
    return [kind for kind in REQUIRED_DOCUMENTS[host.kind] if kind not in sent]


async def submit_verification(session: AsyncSession, host: Host, now: datetime) -> int:
    """Sends the host to the staff queue. Returns how many documents were sent."""
    documents = await _documents(session, host)
    if _missing(host, documents):
        raise AppError("travel.documents_missing", status_code=409)
    for check in REQUIRED_CHECKS[host.kind]:
        if check_status(host, check) != CheckStatus.VALID:
            set_check(host, check, CheckStatus.IN_REVIEW)
    host.submitted_at = now
    host.review_reason = None
    await session.flush()
    return len(documents)


async def host_out(session: AsyncSession, host: Host, today: date) -> HostPrivateOut:
    broker = await _broker(session, host)
    documents = await _documents(session, host)
    creci_status = CheckStatus.NOT_INFORMED
    if host.kind == HostKind.BROKER:
        creci_status = (
            CheckStatus.VALID if broker and broker.creci_verified_at else CheckStatus.IN_REVIEW
        )
    creci = (
        display_creci(broker.creci_state, broker.creci_number)
        if broker and broker.creci_state and broker.creci_number
        else None
    )
    return HostPrivateOut(
        kind=host.kind,
        display_name=host.display_name,
        whatsapp_e164=host.whatsapp_e164,
        cnpj=host.cnpj,
        cadastur_number=host.cadastur_number,
        cadastur_expires_on=host.cadastur_expires_on,
        creci=creci,
        checks=HostChecksOut(
            identity=host.identity_status,
            ownership=host.ownership_status,
            cnpj=host.cnpj_status,
            cadastur=host.cadastur_status,
            creci=creci_status,
        ),
        required=REQUIRED_CHECKS[host.kind],
        missing_documents=_missing(host, documents),
        documents=[
            HostDocumentOut(
                id=d.id,
                kind=d.kind,
                filename=d.filename,
                size_bytes=d.size_bytes,
                uploaded_at=d.created_at,
            )
            for d in documents
        ],
        submitted_at=host.submitted_at,
        review_reason=host.review_reason,
        verified=host_verified(host, broker, today),
        source_kind=SOURCE_KINDS[host.kind],
    )


# --- Stays --------------------------------------------------------------------------------------


async def destinations(session: AsyncSession) -> list[Destination]:
    return list(
        (
            await session.scalars(
                select(Destination)
                .options(selectinload(Destination.regions))
                .order_by(Destination.name)
            )
        ).all()
    )


async def _destination(session: AsyncSession, state: str, slug: str) -> Destination:
    destination = await session.scalar(
        select(Destination)
        .where(Destination.state == state.upper(), Destination.slug == slug)
        .options(selectinload(Destination.regions))
    )
    if destination is None:
        raise AppError("travel.destination_unknown", status_code=422)
    return destination


async def _new_code(session: AsyncSession, destination: Destination) -> str:
    letter = destination.slug[0].upper()
    for digits in (3, 3, 3, 4, 4, 5):
        code = f"CV-{letter}" + "".join(secrets.choice(_CODE_ALPHABET) for _ in range(digits))
        with cross_tenant(session):
            taken = await session.scalar(select(Stay.id).where(Stay.code == code))
        if taken is None:
            return code
    raise AppError("internal_error", status_code=500)


def _time(value: str | None) -> time | None:
    if value is None:
        return None
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def _hhmm(value: time | None) -> str | None:
    return value.strftime("%H:%M") if value else None


async def _apply(session: AsyncSession, stay: Stay, data: StayIn, fields: set[str]) -> None:
    if fields & {"destination_state", "destination_slug", "region_slug"}:
        destination = await _destination(session, data.destination_state, data.destination_slug)
        stay.destination_id = destination.id
        region = next((r for r in destination.regions if r.slug == data.region_slug), None)
        if data.region_slug and region is None:
            raise AppError("travel.region_unknown", status_code=422)
        stay.region_id = region.id if region else None
    plain = (
        "kind", "title", "description", "capacity", "bedrooms", "bathrooms", "parking",
        "beach_distance_m", "amenities", "max_pets", "parties_allowed", "cleaning_fee_cents",
        "deposit_cents", "deposit_return_days", "tourism_tax_cents", "cancellation_policy",
        "condo_statement", "condo_statement_on",
    )  # fmt: skip
    for name in plain:
        if name in fields:
            setattr(stay, name, getattr(data, name))
    for name in ("checkin_time", "checkout_time", "quiet_from", "quiet_to"):
        if name in fields:
            setattr(stay, name, _time(getattr(data, name)))


async def create_stay(session: AsyncSession, host: Host, data: StayIn) -> Stay:
    destination = await _destination(session, data.destination_state, data.destination_slug)
    stay = Stay(
        code=await _new_code(session, destination),
        host_id=host.id,
        destination_id=destination.id,
        status=StayStatus.DRAFT,
        ical_token=secrets.token_urlsafe(18),
        is_demo=host.is_demo,
        title=data.title,
        kind=data.kind,
        capacity=data.capacity,
        bedrooms=data.bedrooms,
        bathrooms=data.bathrooms,
    )
    session.add(stay)
    await _apply(session, stay, data, set(StayIn.model_fields))
    await session.flush()
    return stay


async def get_stay(session: AsyncSession, code: str) -> Stay:
    stay = await session.scalar(
        select(Stay)
        .where(Stay.code == code.upper())
        .options(
            selectinload(Stay.rate_periods),
            selectinload(Stay.destination),
            selectinload(Stay.region),
        )
    )
    if stay is None:
        raise AppError("not_found", status_code=404)
    return stay


async def update_stay(session: AsyncSession, stay: Stay, patch: dict[str, Any]) -> Stay:
    current = stay_details(stay)
    merged = StayIn.model_validate({**current.model_dump(), **patch})
    await _apply(session, stay, merged, set(patch))
    await session.flush()
    return stay


async def set_rates(session: AsyncSession, stay: Stay, data: RatesIn) -> None:
    stay.rate_periods = [
        StayRatePeriod(
            name=p.name,
            kind=p.kind,
            nightly_cents=p.nightly_cents if p.kind != RateKind.PACKAGE else None,
            package_cents=p.package_cents if p.kind == RateKind.PACKAGE else None,
            starts_on=p.starts_on,
            ends_on=p.ends_on,
            weekdays=p.weekdays if p.kind == RateKind.WEEKDAYS else None,
            min_nights=p.min_nights,
        )
        for p in data.periods
    ]
    await session.flush()


async def add_block(session: AsyncSession, stay: Stay, data: BlockIn) -> StayCalendarBlock:
    block = StayCalendarBlock(
        stay_id=stay.id,
        starts_on=data.starts_on,
        ends_on=data.ends_on,
        source=BlockSource.OWNER,
    )
    session.add(block)
    await session.flush()
    await calendar.mark_conflicts(session, stay.id)
    return block


async def delete_block(session: AsyncSession, stay: Stay, block_id: uuid.UUID) -> None:
    block = await session.scalar(
        select(StayCalendarBlock).where(
            StayCalendarBlock.id == block_id, StayCalendarBlock.stay_id == stay.id
        )
    )
    if block is None:
        raise AppError("not_found", status_code=404)
    # Imported and request blocks change at their source, never by hand.
    if block.source != BlockSource.OWNER:
        raise AppError("travel.block_not_owner", status_code=409)
    await session.delete(block)
    await session.flush()


async def add_feed(
    session: AsyncSession,
    stay: Stay,
    data: IcalFeedIn,
    port: IcalPort,
    *,
    today: date,
    now: datetime,
) -> IcalFeed:
    existing = await session.scalar(
        select(IcalFeed).where(IcalFeed.stay_id == stay.id, IcalFeed.url == data.url)
    )
    if existing:
        raise AppError("travel.feed_exists", status_code=409)
    feed = IcalFeed(stay_id=stay.id, platform=data.platform, url=data.url)
    session.add(feed)
    await session.flush()
    await calendar.sync_feed(session, feed, port, today=today, now=now)
    return feed


async def delete_feed(session: AsyncSession, stay: Stay, feed_id: uuid.UUID) -> None:
    feed = await session.scalar(
        select(IcalFeed).where(IcalFeed.id == feed_id, IcalFeed.stay_id == stay.id)
    )
    if feed is None:
        raise AppError("not_found", status_code=404)
    await session.delete(feed)  # its blocks go with it (ON DELETE CASCADE)
    await session.flush()


async def publish_blockers(
    session: AsyncSession, stay: Stay, host: Host, today: date
) -> list[PublishBlocker]:
    blockers: list[PublishBlocker] = []
    if not host_verified(host, await _broker(session, host), today):
        blockers.append("host_unverified")
    if not host.whatsapp_e164:
        blockers.append("host_whatsapp_missing")
    if not any(p.kind == RateKind.BASE for p in stay.rate_periods):
        blockers.append("base_rate_missing")
    if len(stay.description.strip()) < 40:
        blockers.append("description_missing")
    workspace = await session.get(Workspace, stay.workspace_id)
    if workspace and workspace.publishing_paused_at is not None:
        blockers.append("publishing_paused")
    return blockers


async def publish(
    session: AsyncSession,
    stay: Stay,
    host: Host,
    *,
    search_index: SearchIndexPort,
    settings: Settings,
    today: date,
    now: datetime,
) -> tuple[list[PublishBlocker], bool]:
    """Publishes when nothing blocks. Returns (blockers, first publication). Search engines are
    told about the stay and its destination page (IndexNow)."""
    blockers = await publish_blockers(session, stay, host, today)
    if blockers:
        return blockers, False
    first = stay.published_at is None
    stay.status = StayStatus.PUBLISHED
    stay.published_at = stay.published_at or now
    await session.flush()
    destination = stay.destination
    paths = [
        f"/viajar/hospedagem/{stay.code}",
        f"/viajar/{destination.state.lower()}/{destination.slug}",
        f"/viajar/{destination.state.lower()}/{destination.slug}/hospedagens",
    ]
    if not stay.is_demo:
        await submit_urls(
            search_index,
            [f"{settings.site_url}{path}" for path in paths],
            settings.indexnow_root_domain,
        )
    return [], first


async def unpublish(session: AsyncSession, stay: Stay) -> None:
    stay.status = StayStatus.PAUSED
    await session.flush()


async def stay_summaries(session: AsyncSession) -> list[HostStaySummary]:
    stays = (
        await session.scalars(
            select(Stay).options(selectinload(Stay.destination)).order_by(Stay.created_at)
        )
    ).all()
    counts = dict(
        (
            await session.execute(
                select(BookingRequest.stay_id, func.count())
                .where(BookingRequest.status.in_(OPEN))
                .group_by(BookingRequest.stay_id)
            )
        ).all()
    )
    return [
        HostStaySummary(
            code=s.code,
            title=s.title,
            status=s.status,
            destination=_ref(s.destination),
            open_requests=counts.get(s.id, 0),
        )
        for s in stays
    ]


def _ref(destination: Destination) -> DestinationRef:
    return DestinationRef(
        state=destination.state, slug=destination.slug, name=destination.name, kind=destination.kind
    )


def stay_details(stay: Stay) -> StayIn:
    return StayIn(
        destination_state=stay.destination.state,
        destination_slug=stay.destination.slug,
        region_slug=stay.region.slug if stay.region else None,
        kind=stay.kind,
        title=stay.title,
        description=stay.description,
        capacity=stay.capacity,
        bedrooms=stay.bedrooms,
        bathrooms=stay.bathrooms,
        parking=stay.parking,
        beach_distance_m=stay.beach_distance_m,
        amenities=list(stay.amenities),
        checkin_time=_hhmm(stay.checkin_time) or "14:00",
        checkout_time=_hhmm(stay.checkout_time) or "11:00",
        max_pets=stay.max_pets,
        parties_allowed=stay.parties_allowed,
        quiet_from=_hhmm(stay.quiet_from),
        quiet_to=_hhmm(stay.quiet_to),
        cleaning_fee_cents=stay.cleaning_fee_cents,
        deposit_cents=stay.deposit_cents,
        deposit_return_days=stay.deposit_return_days,
        tourism_tax_cents=stay.tourism_tax_cents,
        cancellation_policy=stay.cancellation_policy,
        condo_statement=stay.condo_statement,
        condo_statement_on=stay.condo_statement_on,
    )


async def stay_out(session: AsyncSession, stay: Stay, host: Host, today: date) -> HostStayOut:
    blocks = (
        await session.execute(
            select(StayCalendarBlock, BookingRequest.code)
            .outerjoin(BookingRequest, BookingRequest.id == StayCalendarBlock.booking_request_id)
            .where(StayCalendarBlock.stay_id == stay.id, StayCalendarBlock.ends_on > today)
            .order_by(StayCalendarBlock.starts_on)
        )
    ).all()
    feeds = (
        await session.scalars(
            select(IcalFeed).where(IcalFeed.stay_id == stay.id).order_by(IcalFeed.created_at)
        )
    ).all()
    return HostStayOut(
        code=stay.code,
        status=stay.status,
        published_at=stay.published_at,
        destination=_ref(stay.destination),
        region=TravelPlaceRef(slug=stay.region.slug, name=stay.region.name)
        if stay.region
        else None,
        details=stay_details(stay),
        rate_periods=[
            RatePeriodOut(
                name=p.name,
                kind=p.kind,
                nightly_cents=p.nightly_cents,
                package_cents=p.package_cents,
                starts_on=p.starts_on,
                ends_on=p.ends_on,
                weekdays=p.weekdays,
                min_nights=p.min_nights,
            )
            for p in stay.rate_periods
        ],
        blocks=[
            HostBlockOut(
                id=b.id,
                starts_on=b.starts_on,
                ends_on=b.ends_on,
                source=b.source,
                platform=b.platform,
                request_code=code,
                hold_until=b.hold_until,
            )
            for b, code in blocks
        ],
        feeds=[
            IcalFeedOut(
                id=f.id,
                platform=f.platform,
                url=f.url,
                status=f.status,
                last_read_at=f.last_read_at,
                error=f.error,
            )
            for f in feeds
        ],
        ical_export_path=f"/ical/{stay.ical_token}.ics",
        publish_blockers=await publish_blockers(session, stay, host, today),
        is_demo=stay.is_demo,
    )


# --- Requests -----------------------------------------------------------------------------------


async def _request_rows(
    session: AsyncSession, *where: Any
) -> list[tuple[BookingRequest, Stay, str]]:
    rows = (
        await session.execute(
            select(BookingRequest, Stay, Person.name)
            .join(Stay, Stay.id == BookingRequest.stay_id)
            .join(Person, Person.id == BookingRequest.person_id)
            .where(*where)
            .options(selectinload(Stay.rate_periods))
            .order_by(BookingRequest.created_at.desc())
        )
    ).all()
    return [(r, s, n) for r, s, n in rows]


async def _request_out(
    session: AsyncSession, request: BookingRequest, stay: Stay, guest: str
) -> HostRequestOut:
    blocks = (
        await session.scalars(
            select(StayCalendarBlock).where(
                StayCalendarBlock.stay_id == stay.id,
                StayCalendarBlock.starts_on < request.checkout,
                StayCalendarBlock.ends_on > request.checkin,
            )
        )
    ).all()
    own = [b for b in blocks if b.booking_request_id == request.id]
    others = [b for b in blocks if b.booking_request_id != request.id]
    guests = request.adults + request.children
    result = quote(
        [to_rate(p) for p in stay.rate_periods],
        request.checkin,
        request.checkout,
        guests=guests,
        capacity=max(stay.capacity, guests),
    )
    return HostRequestOut(
        code=request.code,
        stay_code=stay.code,
        stay_title=stay.title,
        # First name only: the full contact is in Conversas.
        guest_name=guest.split(" ", maxsplit=1)[0]
        + (f" {guest.split(' ')[1][0]}." if " " in guest else ""),
        checkin=request.checkin,
        checkout=request.checkout,
        nights=(request.checkout - request.checkin).days,
        adults=request.adults,
        children=request.children,
        total_cents=request.total_cents,
        deposit_cents=request.deposit_cents,
        status=request.status,
        status_reason=request.status_reason,
        created_at=request.created_at,
        responded_at=request.responded_at,
        hold_until=own[0].hold_until if own else None,
        conversation_id=request.conversation_id,
        checks=RequestChecks(
            dates_free=not others,
            within_capacity=guests <= stay.capacity,
            minimum_ok=not hasattr(result, "code"),
        ),
        is_demo=request.is_demo,
    )


async def list_requests(
    session: AsyncSession, status: RequestStatus | None = None
) -> list[HostRequestOut]:
    where = [BookingRequest.status == status] if status else []
    return [
        await _request_out(session, r, s, n) for r, s, n in await _request_rows(session, *where)
    ]


async def _load_request(session: AsyncSession, code: str) -> tuple[BookingRequest, Stay, Person]:
    row = (
        await session.execute(
            select(BookingRequest, Stay, Person)
            .join(Stay, Stay.id == BookingRequest.stay_id)
            .join(Person, Person.id == BookingRequest.person_id)
            .where(BookingRequest.code == code.upper())
            .options(selectinload(Stay.rate_periods))
        )
    ).first()
    if row is None:
        raise AppError("not_found", status_code=404)
    return row[0], row[1], row[2]


def _minutes(request: BookingRequest, now: datetime) -> int:
    return max(0, int(((request.responded_at or now) - request.created_at).total_seconds() // 60))


async def _respond(
    session: AsyncSession, request: BookingRequest, stay: Stay, person: Person, now: datetime
) -> RespondOut:
    first = request.responded_at is None
    if first:
        request.responded_at = now
    await session.flush()
    out = await _request_out(session, request, stay, person.name)
    return RespondOut(request=out, response_minutes=_minutes(request, now) if first else 0)


async def _tell_guest(whatsapp: WhatsAppPort, person: Person, name: str, *params: str) -> None:
    if person.phone_e164:
        await whatsapp.send_template(
            person.phone_e164, TemplateMessage(name=name, parameters=tuple(params))
        )


async def accept(
    session: AsyncSession,
    code: str,
    *,
    ical: IcalPort,
    whatsapp: WhatsAppPort,
    settings: Settings,
    today: date,
    now: datetime,
) -> RespondOut:
    """Re-reads the other calendars first (TB3); free dates are held for 24 h (TB2)."""
    request, stay, person = await _load_request(session, code)
    if request.status != RequestStatus.NEW:
        raise AppError("travel.request_not_open", status_code=409)
    await calendar.sync_stay(session, stay.id, ical, today=today, now=now)
    await session.refresh(request)
    # The re-read may have turned the request into a conflict (mark_conflicts).
    refreshed = RequestStatus(request.status)
    taken = await session.scalar(
        select(StayCalendarBlock.id).where(
            StayCalendarBlock.stay_id == stay.id,
            StayCalendarBlock.starts_on < request.checkout,
            StayCalendarBlock.ends_on > request.checkin,
        )
    )
    if refreshed == RequestStatus.CONFLICT or taken is not None:
        request.status = RequestStatus.CONFLICT
        request.status_reason = request.status_reason or "casvitta"
        await session.flush()
        raise AppError("travel.request_conflict", status_code=409)
    hold_until = now + timedelta(hours=settings.travel_request_hold_hours)
    session.add(
        StayCalendarBlock(
            stay_id=stay.id,
            starts_on=request.checkin,
            ends_on=request.checkout,
            source=BlockSource.CASVITTA,
            hold_until=hold_until,
            booking_request_id=request.id,
        )
    )
    request.status = RequestStatus.CONTRACT_SENT
    out = await _respond(session, request, stay, person, now)
    await _tell_guest(
        whatsapp,
        person,
        "travel_request_accepted",
        stay.code,
        format_date(request.checkin),
        format_date(request.checkout),
    )
    return out


async def decline(
    session: AsyncSession, code: str, reason: str, *, whatsapp: WhatsAppPort, now: datetime
) -> RespondOut:
    request, stay, person = await _load_request(session, code)
    if request.status not in (*OPEN, RequestStatus.CONFLICT):
        raise AppError("travel.request_not_open", status_code=409)
    await _release(session, request)
    request.status = RequestStatus.DECLINED
    request.status_reason = reason
    out = await _respond(session, request, stay, person, now)
    await _tell_guest(whatsapp, person, "travel_request_declined", stay.code)
    return out


async def propose_dates(
    session: AsyncSession,
    code: str,
    checkin: date,
    checkout: date,
    *,
    whatsapp: WhatsAppPort,
    now: datetime,
) -> RespondOut:
    request, stay, person = await _load_request(session, code)
    if request.status not in (RequestStatus.NEW, RequestStatus.CONFLICT):
        raise AppError("travel.request_not_open", status_code=409)
    request.status_reason = f"proposed:{checkin.isoformat()}:{checkout.isoformat()}"
    out = await _respond(session, request, stay, person, now)
    await _tell_guest(
        whatsapp,
        person,
        "travel_request_new_dates",
        stay.code,
        format_date(checkin),
        format_date(checkout),
    )
    return out


async def register_deposit(
    session: AsyncSession, code: str, *, whatsapp: WhatsAppPort, now: datetime
) -> RespondOut:
    """The guest paid the deposit to the host: the hold becomes a confirmed block."""
    request, stay, person = await _load_request(session, code)
    if request.status != RequestStatus.CONTRACT_SENT:
        raise AppError("travel.request_not_accepted", status_code=409)
    hold = await session.scalar(
        select(StayCalendarBlock).where(StayCalendarBlock.booking_request_id == request.id)
    )
    if hold is None:  # the hold expired meanwhile
        raise AppError("travel.request_not_accepted", status_code=409)
    hold.hold_until = None
    request.status = RequestStatus.DEPOSIT_REGISTERED
    out = await _respond(session, request, stay, person, now)
    await _tell_guest(
        whatsapp,
        person,
        "travel_booking_confirmed",
        stay.code,
        format_date(request.checkin),
        stay.checkin_time.strftime("%H:%M") if stay.checkin_time else "",
    )
    return out


async def _release(session: AsyncSession, request: BookingRequest) -> None:
    block = await session.scalar(
        select(StayCalendarBlock).where(StayCalendarBlock.booking_request_id == request.id)
    )
    if block is not None:
        await session.delete(block)


# --- Dashboard ----------------------------------------------------------------------------------


async def dashboard(session: AsyncSession, today: date, now: datetime) -> HostDashboard:
    stays = (await session.scalars(select(Stay))).all()
    published = [s for s in stays if s.status == StayStatus.PUBLISHED]
    horizon = today + timedelta(days=DASHBOARD_DAYS)
    occupancy = None
    if published:
        blocks = (
            await session.scalars(
                select(StayCalendarBlock).where(
                    StayCalendarBlock.stay_id.in_([s.id for s in published]),
                    StayCalendarBlock.starts_on < horizon,
                    StayCalendarBlock.ends_on > today,
                )
            )
        ).all()
        busy = {
            (b.stay_id, b.starts_on + timedelta(days=i))
            for b in blocks
            for i in range((b.ends_on - b.starts_on).days)
            if today <= b.starts_on + timedelta(days=i) < horizon
        }
        occupancy = round(100 * len(busy) / (len(published) * DASHBOARD_DAYS))
    confirmed = (
        await session.scalars(
            select(BookingRequest).where(
                BookingRequest.status == RequestStatus.DEPOSIT_REGISTERED,
                BookingRequest.checkin < horizon,
                BookingRequest.checkout > today,
            )
        )
    ).all()
    nights = sum((r.checkout - r.checkin).days for r in confirmed)
    average = sum(r.total_cents for r in confirmed) // nights if nights else None
    month_ago = now - timedelta(days=30)
    answered = (
        await session.scalars(
            select(BookingRequest).where(
                BookingRequest.responded_at.is_not(None), BookingRequest.created_at >= month_ago
            )
        )
    ).all()
    upcoming_rows = await _request_rows(
        session,
        BookingRequest.status.in_((*OPEN, RequestStatus.DEPOSIT_REGISTERED)),
        BookingRequest.checkout > today,
    )
    upcoming_rows.sort(key=lambda row: (row[0].status != RequestStatus.NEW, row[0].checkin))
    return HostDashboard(
        stays_count=len(stays),
        published_count=len(published),
        occupancy_pct=occupancy,
        average_nightly_cents=average,
        unanswered_count=sum(1 for r, _, _ in upcoming_rows if r.status == RequestStatus.NEW),
        median_response_minutes=(
            int(statistics.median([_minutes(r, now) for r in answered])) if answered else None
        ),
        upcoming=[await _request_out(session, r, s, n) for r, s, n in upcoming_rows[:8]],
    )
