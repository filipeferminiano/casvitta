"""Casvitta Viagens public reads: 404 until TRAVEL_PUBLIC. Thin; logic in app/domains/travel."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import client_key, get_rate_limiter, get_settings_dep
from app.core.db import get_session
from app.core.errors import AppError
from app.core.rate_limit import RateLimiter
from app.core.settings import Settings
from app.core.time import today_local, utcnow
from app.domains.travel import requests, service, stays
from app.domains.travel.models import Destination, HostKind
from app.domains.travel.schemas import (
    AMENITIES,
    DestinationPage,
    PeakDatePage,
    RequestSummary,
    StayDetail,
    StayRequestIn,
    StayRequestOut,
    StayResults,
    TravelHome,
    TravelSitemap,
)
from app.integrations.registry import Integrations, get_integrations

public_router = APIRouter(prefix="/public/travel", tags=["travel"])

Session = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
MAX_GUESTS = 16
Guests = Annotated[int, Query(ge=1, le=MAX_GUESTS)]


def _public_on(settings: SettingsDep) -> None:
    if not settings.travel_public:
        raise AppError("not_found", status_code=404)


PUBLIC = [Depends(_public_on)]


def _dates(checkin: date | None, checkout: date | None) -> tuple[date | None, date | None]:
    """Both or neither; the stay needs at least one night and cannot start in the past."""
    if (checkin is None) != (checkout is None):
        raise AppError("validation_error", status_code=422)
    if checkin and checkout and (checkout <= checkin or checkin < today_local()):
        raise AppError("validation_error", status_code=422)
    return checkin, checkout


async def _destination(session: AsyncSession, state: str, slug: str) -> Destination:
    destination = await stays.destination_by_key(session, state, slug)
    if destination is None:
        raise AppError("not_found", status_code=404)
    return destination


@public_router.get(
    "/home", response_model=TravelHome, operation_id="getTravelHome", dependencies=PUBLIC
)
async def travel_home(session: Session, settings: SettingsDep) -> TravelHome:
    return await service.home(
        session, settings, today_local(), include_demo=settings.travel_include_demo, now=utcnow()
    )


@public_router.get(
    "/destinations/{state}/{slug}",
    response_model=DestinationPage,
    operation_id="getTravelDestination",
    dependencies=PUBLIC,
)
async def travel_destination(
    state: str, slug: str, session: Session, settings: SettingsDep
) -> DestinationPage:
    destination = await _destination(session, state, slug)
    return await stays.destination_page(
        session,
        settings,
        destination,
        today=today_local(),
        now=utcnow(),
        include_demo=settings.travel_include_demo,
    )


@public_router.get(
    "/destinations/{state}/{slug}/stays",
    response_model=StayResults,
    operation_id="searchTravelStays",
    dependencies=PUBLIC,
)
async def travel_stays(  # noqa: PLR0917
    state: str,
    slug: str,
    session: Session,
    settings: SettingsDep,
    checkin: date | None = None,
    checkout: date | None = None,
    guests: Guests = stays.DEFAULT_GUESTS,
    max_total_cents: Annotated[int | None, Query(ge=0)] = None,
    house_or_chalet: bool = False,
    pets: bool = False,
    amenity: Annotated[list[str] | None, Query()] = None,
    host_kind: Annotated[list[HostKind] | None, Query()] = None,
    region: Annotated[str | None, Query(max_length=80)] = None,
) -> StayResults:
    checkin, checkout = _dates(checkin, checkout)
    destination = await _destination(session, state, slug)
    filters = stays.SearchFilters(
        max_total_cents=max_total_cents,
        house_or_chalet=house_or_chalet,
        pets=pets,
        amenities=frozenset(a for a in amenity or [] if a in AMENITIES),
        host_kinds=frozenset(host_kind or []),
        region=region,
    )
    return await stays.search(
        session,
        settings,
        destination,
        checkin=checkin,
        checkout=checkout,
        guests=guests,
        filters=filters,
        today=today_local(),
        now=utcnow(),
        include_demo=settings.travel_include_demo,
    )


@public_router.get(
    "/destinations/{state}/{slug}/peak/{key}",
    response_model=PeakDatePage,
    operation_id="getTravelPeakDate",
    dependencies=PUBLIC,
)
async def travel_peak_date(  # noqa: PLR0917
    state: str,
    slug: str,
    key: str,
    session: Session,
    settings: SettingsDep,
    guests: Guests = stays.DEFAULT_GUESTS,
) -> PeakDatePage:
    destination = await _destination(session, state, slug)
    peak = await stays.upcoming_peak(session, key, today_local())
    if peak is None:
        raise AppError("not_found", status_code=404)
    return await stays.peak_page(
        session,
        settings,
        destination,
        peak,
        guests=guests,
        today=today_local(),
        now=utcnow(),
        include_demo=settings.travel_include_demo,
    )


@public_router.get(
    "/stays/{code}", response_model=StayDetail, operation_id="getTravelStay", dependencies=PUBLIC
)
async def travel_stay(  # noqa: PLR0917
    code: str,
    session: Session,
    settings: SettingsDep,
    checkin: date | None = None,
    checkout: date | None = None,
    guests: Guests = stays.DEFAULT_GUESTS,
) -> StayDetail:
    checkin, checkout = _dates(checkin, checkout)
    detail = await stays.stay_detail(
        session,
        code,
        checkin=checkin,
        checkout=checkout,
        guests=guests,
        today=today_local(),
        now=utcnow(),
        include_demo=settings.travel_include_demo,
    )
    if detail is None:
        raise AppError("not_found", status_code=404)
    return detail


@public_router.post(
    "/stays/{code}/requests",
    response_model=StayRequestOut,
    status_code=status.HTTP_201_CREATED,
    operation_id="requestTravelStay",
    dependencies=PUBLIC,
)
async def request_stay(  # noqa: PLR0917
    code: str,
    data: StayRequestIn,
    request: Request,
    session: Session,
    settings: SettingsDep,
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    integrations: Annotated[Integrations, Depends(get_integrations)],
) -> StayRequestOut:
    if not limiter.hit(
        f"travel-request:{client_key(request)}", settings.interest_rate_limit_per_minute, 60
    ):
        raise AppError("rate_limited", status_code=429)
    _dates(data.checkin, data.checkout)
    out = await requests.submit(
        session,
        code,
        data,
        whatsapp=integrations.whatsapp,
        today=today_local(),
        now=utcnow(),
        include_demo=settings.travel_include_demo,
    )
    await session.commit()
    return out


@public_router.get(
    "/requests/{code}",
    response_model=RequestSummary,
    operation_id="getTravelRequest",
    dependencies=PUBLIC,
)
async def travel_request(code: str, session: Session, settings: SettingsDep) -> RequestSummary:
    summary = await requests.summary(
        session,
        code,
        today=today_local(),
        now=utcnow(),
        include_demo=settings.travel_include_demo,
    )
    if summary is None:
        raise AppError("not_found", status_code=404)
    return summary


@public_router.get(
    "/sitemap",
    response_model=TravelSitemap,
    operation_id="getTravelSitemap",
    dependencies=PUBLIC,
)
async def travel_sitemap(session: Session, settings: SettingsDep) -> TravelSitemap:
    return await stays.sitemap(
        session,
        settings,
        today=today_local(),
        now=utcnow(),
        include_demo=settings.travel_include_demo,
    )
