"""Bank-owned properties (Caixa). Public reads are off until BANK_LISTINGS_PUBLIC; staff reads
need a signed-in staff member. Thin: logic in app/domains/bank_listings."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_settings_dep
from app.api.v1.staff_deps import ActorDep, SessionDep, SettingsDep
from app.core.db import get_session
from app.core.errors import AppError
from app.core.settings import Settings
from app.core.time import utcnow
from app.domains.bank_listings import service
from app.domains.bank_listings.models import BankListingStatus, BankSource, MatchLevel
from app.domains.bank_listings.schemas import (
    BankCity,
    BankListingDetail,
    BankListingPage,
    StaffBankListingPage,
    StaffBankSummary,
)
from app.integrations.caixa.parse import BankPropertyType, SaleModality

public_router = APIRouter(prefix="/public/bank-listings", tags=["bank-listings"])
staff_router = APIRouter(prefix="/staff/bank-listings", tags=["staff"])

Session = Annotated[AsyncSession, Depends(get_session)]


def _public_on(settings: Annotated[Settings, Depends(get_settings_dep)]) -> None:
    if not settings.bank_listings_public:
        raise AppError("not_found", status_code=404)


@public_router.get(
    "",
    response_model=BankListingPage,
    operation_id="listBankListings",
    dependencies=[Depends(_public_on)],
)
async def list_bank_listings(  # noqa: PLR0917
    session: Session,
    state: Annotated[str, Query(min_length=2, max_length=2)],
    city: Annotated[str, Query(min_length=2, max_length=80)],
    neighborhood: str | None = None,
    modality: SaleModality | None = None,
    property_type: BankPropertyType | None = None,
    max_price_cents: Annotated[int | None, Query(ge=0)] = None,
    financing: bool = False,
    fgts: bool = False,
    below_range: bool = False,
    sort: service.Sort = "recent",
    limit: Annotated[int, Query(ge=1, le=60)] = 24,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> BankListingPage:
    page = await service.list_public(
        session,
        state=state,
        city_slug=city,
        neighborhood_slug=neighborhood,
        modality=modality,
        property_type=property_type,
        max_price_cents=max_price_cents,
        financing=financing,
        fgts=fgts,
        below_range=below_range,
        sort=sort,
        limit=limit,
        offset=offset,
        now=utcnow(),
    )
    if page is None:
        raise AppError("not_found", status_code=404)
    return page


@public_router.get(
    "/cities",
    response_model=list[BankCity],
    operation_id="listBankListingCities",
    dependencies=[Depends(_public_on)],
)
async def list_cities(session: Session) -> list[BankCity]:
    return await service.list_cities(session)


@public_router.get(
    "/{source}/{external_id}",
    response_model=BankListingDetail,
    operation_id="getBankListing",
    dependencies=[Depends(_public_on)],
)
async def get_bank_listing(
    source: BankSource, external_id: str, session: Session
) -> BankListingDetail:
    detail = await service.get_public(session, source, external_id, now=utcnow())
    if detail is None:
        raise AppError("not_found", status_code=404)
    return detail


@staff_router.get("/summary", response_model=StaffBankSummary, operation_id="getStaffBankSummary")
async def staff_summary(
    actor: ActorDep, session: SessionDep, settings: SettingsDep
) -> StaffBankSummary:
    return await service.staff_summary(session, public_enabled=settings.bank_listings_public)


@staff_router.get("", response_model=StaffBankListingPage, operation_id="listStaffBankListings")
async def staff_list(  # noqa: PLR0917
    actor: ActorDep,
    session: SessionDep,
    state: Annotated[str | None, Query(max_length=2)] = None,
    status: BankListingStatus | None = None,
    match_level: MatchLevel | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> StaffBankListingPage:
    return await service.staff_list(
        session, state=state, status=status, match_level=match_level, limit=limit, offset=offset
    )
