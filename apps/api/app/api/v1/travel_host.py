"""Casvitta Viagens, the host's side (signed in, confined to the host's workspace). Thin: logic
in app/domains/travel/hosting.py. The iCal export is public: platforms read it without signing in
(the token is opaque; only busy dates go out)."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_claims, get_settings_dep, get_tenant_session
from app.core.db import get_session
from app.core.errors import AppError
from app.core.security import AccessClaims
from app.core.settings import Settings
from app.core.tenancy import cross_tenant
from app.core.time import today_local, utcnow
from app.domains.travel import calendar, hosting
from app.domains.travel.models import HostDocumentKind, RequestStatus
from app.domains.travel.schemas import (
    BlockIn,
    DeclineIn,
    HostDashboard,
    HostDestinationOut,
    HostDocumentOut,
    HostIn,
    HostPrivateOut,
    HostRequestOut,
    HostStayOut,
    HostStaySummary,
    IcalFeedIn,
    ProposeDatesIn,
    PublishBlocker,
    RatesIn,
    RespondOut,
    StayIn,
    TravelPlaceRef,
)
from app.integrations.registry import Integrations, get_integrations

router = APIRouter(prefix="/travel", tags=["travel-host"])
public_router = APIRouter(prefix="/public/travel", tags=["travel"])

ClaimsDep = Annotated[AccessClaims, Depends(get_claims)]
TenantSession = Annotated[AsyncSession, Depends(get_tenant_session)]
SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
IntegrationsDep = Annotated[Integrations, Depends(get_integrations)]


class SubmittedOut(HostPrivateOut):
    # For GA4 host_verification_submitted.
    docs_count: int


class PublishOut(HostStayOut):
    # The first publication of this host (GA4 host_published).
    first_publication: bool


# --- Host profile -------------------------------------------------------------------------------


@router.get("/host", response_model=HostPrivateOut, operation_id="getTravelHost")
async def get_host(session: TenantSession) -> HostPrivateOut:
    return await hosting.host_out(session, await hosting.require_host(session), today_local())


@router.put("/host", response_model=HostPrivateOut, operation_id="saveTravelHost")
async def save_host(data: HostIn, session: TenantSession, claims: ClaimsDep) -> HostPrivateOut:
    host = await hosting.upsert_host(session, claims.user_id, data)
    out = await hosting.host_out(session, host, today_local())
    await session.commit()
    return out


@router.post(
    "/host/documents",
    response_model=HostDocumentOut,
    status_code=status.HTTP_201_CREATED,
    operation_id="uploadTravelHostDocument",
)
async def upload_document(
    session: TenantSession,
    integrations: IntegrationsDep,
    kind: Annotated[HostDocumentKind, Form()],
    file: Annotated[UploadFile, File()],
) -> HostDocumentOut:
    host = await hosting.require_host(session)
    data = await file.read(hosting.MAX_DOCUMENT_BYTES + 1)
    document = await hosting.add_document(
        session,
        integrations.storage,
        host,
        kind,
        filename=file.filename or "documento",
        content_type=file.content_type or "",
        data=data,
    )
    await session.commit()
    return HostDocumentOut(
        id=document.id,
        kind=document.kind,
        filename=document.filename,
        size_bytes=document.size_bytes,
        uploaded_at=document.created_at,
    )


@router.post("/host/verification", response_model=SubmittedOut, operation_id="submitTravelHost")
async def submit(session: TenantSession) -> SubmittedOut:
    host = await hosting.require_host(session)
    count = await hosting.submit_verification(session, host, utcnow())
    out = await hosting.host_out(session, host, today_local())
    await session.commit()
    return SubmittedOut(**out.model_dump(), docs_count=count)


@router.get(
    "/destinations", response_model=list[HostDestinationOut], operation_id="listHostDestinations"
)
async def destinations(session: TenantSession) -> list[HostDestinationOut]:
    return [
        HostDestinationOut(
            state=d.state,
            slug=d.slug,
            name=d.name,
            kind=d.kind,
            regions=[TravelPlaceRef(slug=r.slug, name=r.name) for r in d.regions],
        )
        for d in await hosting.destinations(session)
    ]


# --- Stays --------------------------------------------------------------------------------------


@router.get("/stays", response_model=list[HostStaySummary], operation_id="listHostStays")
async def list_stays(session: TenantSession) -> list[HostStaySummary]:
    return await hosting.stay_summaries(session)


@router.post(
    "/stays",
    response_model=HostStayOut,
    status_code=status.HTTP_201_CREATED,
    operation_id="createHostStay",
)
async def create_stay(data: StayIn, session: TenantSession) -> HostStayOut:
    host = await hosting.require_host(session)
    stay = await hosting.create_stay(session, host, data)
    stay = await hosting.get_stay(session, stay.code)
    out = await hosting.stay_out(session, stay, host, today_local())
    await session.commit()
    return out


@router.get("/stays/{code}", response_model=HostStayOut, operation_id="getHostStay")
async def get_stay(code: str, session: TenantSession) -> HostStayOut:
    host = await hosting.require_host(session)
    return await hosting.stay_out(
        session, await hosting.get_stay(session, code), host, today_local()
    )


@router.patch("/stays/{code}", response_model=HostStayOut, operation_id="updateHostStay")
async def update_stay(code: str, patch: dict[str, Any], session: TenantSession) -> HostStayOut:
    host = await hosting.require_host(session)
    stay = await hosting.get_stay(session, code)
    unknown = set(patch) - set(StayIn.model_fields)
    if unknown:
        raise AppError("validation_error", status_code=422)
    await hosting.update_stay(session, stay, patch)
    stay = await hosting.get_stay(session, code)
    out = await hosting.stay_out(session, stay, host, today_local())
    await session.commit()
    return out


@router.put("/stays/{code}/rates", response_model=HostStayOut, operation_id="setHostStayRates")
async def set_rates(code: str, data: RatesIn, session: TenantSession) -> HostStayOut:
    host = await hosting.require_host(session)
    stay = await hosting.get_stay(session, code)
    await hosting.set_rates(session, stay, data)
    out = await hosting.stay_out(
        session, await hosting.get_stay(session, code), host, today_local()
    )
    await session.commit()
    return out


@router.post("/stays/{code}/blocks", response_model=HostStayOut, operation_id="addHostStayBlock")
async def add_block(code: str, data: BlockIn, session: TenantSession) -> HostStayOut:
    host = await hosting.require_host(session)
    stay = await hosting.get_stay(session, code)
    await hosting.add_block(session, stay, data)
    out = await hosting.stay_out(session, stay, host, today_local())
    await session.commit()
    return out


@router.delete(
    "/stays/{code}/blocks/{block_id}",
    response_model=HostStayOut,
    operation_id="deleteHostStayBlock",
)
async def delete_block(code: str, block_id: uuid.UUID, session: TenantSession) -> HostStayOut:
    host = await hosting.require_host(session)
    stay = await hosting.get_stay(session, code)
    await hosting.delete_block(session, stay, block_id)
    out = await hosting.stay_out(session, stay, host, today_local())
    await session.commit()
    return out


@router.post("/stays/{code}/feeds", response_model=HostStayOut, operation_id="addHostStayFeed")
async def add_feed(
    code: str, data: IcalFeedIn, session: TenantSession, integrations: IntegrationsDep
) -> HostStayOut:
    host = await hosting.require_host(session)
    stay = await hosting.get_stay(session, code)
    await hosting.add_feed(
        session, stay, data, integrations.ical, today=today_local(), now=utcnow()
    )
    out = await hosting.stay_out(session, stay, host, today_local())
    await session.commit()
    return out


@router.delete(
    "/stays/{code}/feeds/{feed_id}",
    response_model=HostStayOut,
    operation_id="deleteHostStayFeed",
)
async def delete_feed(code: str, feed_id: uuid.UUID, session: TenantSession) -> HostStayOut:
    host = await hosting.require_host(session)
    stay = await hosting.get_stay(session, code)
    await hosting.delete_feed(session, stay, feed_id)
    out = await hosting.stay_out(session, stay, host, today_local())
    await session.commit()
    return out


@router.post("/stays/{code}/sync", response_model=HostStayOut, operation_id="syncHostStay")
async def sync(code: str, session: TenantSession, integrations: IntegrationsDep) -> HostStayOut:
    host = await hosting.require_host(session)
    stay = await hosting.get_stay(session, code)
    await calendar.sync_stay(session, stay.id, integrations.ical, today=today_local(), now=utcnow())
    out = await hosting.stay_out(session, stay, host, today_local())
    await session.commit()
    return out


@router.post("/stays/{code}/publish", response_model=PublishOut, operation_id="publishHostStay")
async def publish(
    code: str, session: TenantSession, settings: SettingsDep, integrations: IntegrationsDep
) -> PublishOut:
    host = await hosting.require_host(session)
    stay = await hosting.get_stay(session, code)
    already = any(s.status == "published" for s in await hosting.stay_summaries(session))
    blockers, _ = await hosting.publish(
        session,
        stay,
        host,
        search_index=integrations.search_index,
        settings=settings,
        today=today_local(),
        now=utcnow(),
    )
    if blockers:
        raise AppError("travel.publish_blocked", status_code=409)
    out = await hosting.stay_out(session, stay, host, today_local())
    await session.commit()
    return PublishOut(**out.model_dump(), first_publication=not already)


@router.get(
    "/stays/{code}/blockers",
    response_model=list[PublishBlocker],
    operation_id="getHostStayBlockers",
)
async def blockers(code: str, session: TenantSession) -> list[PublishBlocker]:
    host = await hosting.require_host(session)
    stay = await hosting.get_stay(session, code)
    return await hosting.publish_blockers(session, stay, host, today_local())


@router.post(
    "/stays/{code}/unpublish", response_model=HostStayOut, operation_id="unpublishHostStay"
)
async def unpublish(code: str, session: TenantSession) -> HostStayOut:
    host = await hosting.require_host(session)
    stay = await hosting.get_stay(session, code)
    await hosting.unpublish(session, stay)
    out = await hosting.stay_out(session, stay, host, today_local())
    await session.commit()
    return out


# --- Requests and dashboard ---------------------------------------------------------------------


@router.get("/requests", response_model=list[HostRequestOut], operation_id="listHostRequests")
async def list_requests(
    session: TenantSession,
    status_filter: Annotated[RequestStatus | None, Query(alias="status")] = None,
) -> list[HostRequestOut]:
    return await hosting.list_requests(session, status_filter)


@router.post("/requests/{code}/accept", response_model=RespondOut, operation_id="acceptHostRequest")
async def accept(
    code: str, session: TenantSession, settings: SettingsDep, integrations: IntegrationsDep
) -> RespondOut:
    try:
        out = await hosting.accept(
            session,
            code,
            ical=integrations.ical,
            whatsapp=integrations.whatsapp,
            settings=settings,
            today=today_local(),
            now=utcnow(),
        )
    except AppError as exc:
        if exc.code == "travel.request_conflict":
            await session.commit()  # the conflict status stays recorded
        raise
    await session.commit()
    return out


@router.post(
    "/requests/{code}/decline", response_model=RespondOut, operation_id="declineHostRequest"
)
async def decline(
    code: str, data: DeclineIn, session: TenantSession, integrations: IntegrationsDep
) -> RespondOut:
    out = await hosting.decline(
        session, code, data.reason, whatsapp=integrations.whatsapp, now=utcnow()
    )
    await session.commit()
    return out


@router.post(
    "/requests/{code}/propose", response_model=RespondOut, operation_id="proposeHostRequestDates"
)
async def propose(
    code: str, data: ProposeDatesIn, session: TenantSession, integrations: IntegrationsDep
) -> RespondOut:
    out = await hosting.propose_dates(
        session, code, data.checkin, data.checkout, whatsapp=integrations.whatsapp, now=utcnow()
    )
    await session.commit()
    return out


@router.post(
    "/requests/{code}/deposit", response_model=RespondOut, operation_id="registerHostRequestDeposit"
)
async def deposit(code: str, session: TenantSession, integrations: IntegrationsDep) -> RespondOut:
    out = await hosting.register_deposit(
        session, code, whatsapp=integrations.whatsapp, now=utcnow()
    )
    await session.commit()
    return out


@router.get("/dashboard", response_model=HostDashboard, operation_id="getHostDashboard")
async def dashboard(session: TenantSession) -> HostDashboard:
    await hosting.require_host(session)
    return await hosting.dashboard(session, today_local(), utcnow())


# --- iCal export (public) -----------------------------------------------------------------------


@public_router.get(
    "/ical/{token}.ics",
    response_class=Response,
    operation_id="exportStayCalendar",
    responses={200: {"content": {"text/calendar": {}}}},
)
async def export_calendar(
    token: str, session: Annotated[AsyncSession, Depends(get_session)]
) -> Response:
    with cross_tenant(session):
        text = await calendar.export_for_token(session, token, today=today_local(), now=utcnow())
    if text is None:
        raise AppError("not_found", status_code=404)
    return Response(
        text,
        media_type="text/calendar; charset=utf-8",
        headers={"Cache-Control": "public, max-age=300"},
    )
