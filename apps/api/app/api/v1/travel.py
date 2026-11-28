"""Casvitta Viagens public reads: 404 until TRAVEL_PUBLIC. Thin; logic in app/domains/travel."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_settings_dep
from app.core.db import get_session
from app.core.errors import AppError
from app.core.settings import Settings
from app.core.time import today_local
from app.domains.travel import service
from app.domains.travel.schemas import TravelHome

public_router = APIRouter(prefix="/public/travel", tags=["travel"])

Session = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings_dep)]


def _public_on(settings: SettingsDep) -> None:
    if not settings.travel_public:
        raise AppError("not_found", status_code=404)


@public_router.get(
    "/home",
    response_model=TravelHome,
    operation_id="getTravelHome",
    dependencies=[Depends(_public_on)],
)
async def travel_home(session: Session, settings: SettingsDep) -> TravelHome:
    return await service.home(
        session, settings, today_local(), include_demo=settings.travel_include_demo
    )
