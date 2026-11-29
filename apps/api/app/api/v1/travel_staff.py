"""Casvitta Viagens, staff: the host verification queue. Thin: logic in
app/domains/travel/staff.py. Reading needs travel.hosts.view; opening a document and deciding
need travel.hosts.verify (audited)."""

from __future__ import annotations

import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.staff_deps import require_permission
from app.core.db import get_session
from app.core.time import utcnow
from app.domains.staff.audit import Actor
from app.domains.staff.permissions import Permission
from app.domains.travel import staff
from app.integrations.registry import Integrations, get_integrations

router = APIRouter(prefix="/staff/travel", tags=["staff"])

Session = Annotated[AsyncSession, Depends(get_session)]
ViewHosts = Annotated[Actor, Depends(require_permission(Permission.TRAVEL_HOSTS_VIEW))]
VerifyHosts = Annotated[Actor, Depends(require_permission(Permission.TRAVEL_HOSTS_VERIFY))]


@router.get("/hosts", response_model=staff.HostQueue, operation_id="listStaffTravelHosts")
async def hosts(
    session: Session, _actor: ViewHosts, tab: staff.HostTab = "in_review"
) -> staff.HostQueue:
    return await staff.queue(session, tab, utcnow())


@router.get(
    "/hosts/{host_id}", response_model=staff.StaffHostDetail, operation_id="getStaffTravelHost"
)
async def host(host_id: uuid.UUID, session: Session, _actor: ViewHosts) -> staff.StaffHostDetail:
    return await staff.detail(session, host_id, utcnow())


@router.get(
    "/hosts/{host_id}/documents/{document_id}",
    response_class=Response,
    operation_id="openStaffTravelHostDocument",
)
async def document(
    host_id: uuid.UUID,
    document_id: uuid.UUID,
    session: Session,
    actor: VerifyHosts,
    integrations: Annotated[Integrations, Depends(get_integrations)],
) -> Response:
    data, content_type, filename = await staff.open_document(
        session, integrations.storage, actor, host_id, document_id
    )
    await session.commit()
    return Response(
        data,
        media_type=content_type,
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(filename)}",
            "Cache-Control": "no-store",
        },
    )


@router.post(
    "/hosts/{host_id}/checks",
    response_model=staff.StaffHostDetail,
    operation_id="decideStaffTravelHostCheck",
)
async def decide(
    host_id: uuid.UUID, data: staff.CheckDecisionIn, session: Session, actor: VerifyHosts
) -> staff.StaffHostDetail:
    await staff.decide(session, actor, host_id, data)
    await session.commit()
    return await staff.detail(session, host_id, utcnow())
