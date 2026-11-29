"""Indexed supply in the backoffice (BO32 onwards). Thin: logic lives in app.domains.supply.

One permission dependency per action (app/domains/staff/permissions.py). The module is off unless
"supply" is in BACKOFFICE_MODULES.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from pydantic import BaseModel

from app.api.v1.staff_deps import SessionDep, SettingsDep, require_permission
from app.core.errors import AppError
from app.core.time import today_local
from app.domains.staff import audit
from app.domains.staff.audit import Actor
from app.domains.staff.permissions import Permission
from app.domains.supply import demand, sources, targets
from app.domains.supply.models import TargetStatus


def _module_on(settings: SettingsDep) -> None:
    if "supply" not in settings.backoffice_modules:
        raise AppError("not_found", status_code=404)


View = Annotated[Actor, Depends(require_permission(Permission.SUPPLY_VIEW))]
Manage = Annotated[Actor, Depends(require_permission(Permission.SUPPLY_MANAGE))]
SupplyAdmin = Annotated[Actor, Depends(require_permission(Permission.SUPPLY_ADMIN))]

router = APIRouter(prefix="/staff/supply", tags=["supply"], dependencies=[Depends(_module_on)])


@router.get("/targets", response_model=targets.TargetPage, operation_id="listSupplyTargets")
async def list_targets(  # noqa: PLR0917
    actor: View,
    session: SessionDep,
    settings: SettingsDep,
    status: TargetStatus | None = None,
    gap: bool = False,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> targets.TargetPage:
    return await targets.list_targets(
        session, settings, status=status, gap_only=gap, limit=limit, offset=offset
    )


class TargetRef(BaseModel):
    id: uuid.UUID
    status: TargetStatus


@router.post("/targets", response_model=TargetRef, status_code=201, operation_id="addSupplyTarget")
async def add_target(
    data: targets.ManualTargetIn, actor: Manage, session: SessionDep, settings: SettingsDep
) -> TargetRef:
    target = await targets.add_manual(session, actor, settings, data)
    return TargetRef(id=target.id, status=target.status)


@router.patch(
    "/targets/{target_id}", response_model=TargetRef, operation_id="setSupplyTargetStatus"
)
async def set_target_status(
    target_id: uuid.UUID,
    data: targets.TargetStatusIn,
    actor: Manage,
    session: SessionDep,
    settings: SettingsDep,
) -> TargetRef:
    target = await targets.set_status(session, actor, settings, target_id, data)
    return TargetRef(id=target.id, status=target.status)


class RecomputeOut(BaseModel):
    window_start: date
    window_end: date
    pages: int
    unresolved_pages: int
    created: int
    updated: int
    dropped: int


@router.post(
    "/targets/recompute", response_model=RecomputeOut, operation_id="recomputeSupplyTargets"
)
async def recompute_targets(
    actor: Manage, session: SessionDep, settings: SettingsDep
) -> RecomputeOut:
    """What the nightly job does, now (after a CSV upload or a threshold change)."""
    result = await targets.recompute(session, settings)
    audit.record(
        session,
        actor,
        "supply.targets_recomputed",
        "supply_targets",
        None,
        created=result.created,
        dropped=result.dropped,
    )
    await session.commit()
    return RecomputeOut(
        window_start=result.window_start,
        window_end=result.window_end,
        pages=result.pages,
        unresolved_pages=result.unresolved_pages,
        created=result.created,
        updated=result.updated,
        dropped=result.dropped,
    )


@router.get(
    "/targets/{target_id}/history",
    response_model=list[targets.TargetHistoryItem],
    operation_id="getSupplyTargetHistory",
)
async def target_history(
    target_id: uuid.UUID, actor: View, session: SessionDep
) -> list[targets.TargetHistoryItem]:
    return await targets.history(session, target_id)


@router.get("/demand", response_model=targets.DemandStatus, operation_id="getSupplyDemandStatus")
async def demand_status(
    actor: View, session: SessionDep, settings: SettingsDep
) -> targets.DemandStatus:
    return await targets.demand_status(session, settings)


class CsvImportOut(BaseModel):
    rows: int
    skipped: int
    period_end: date
    period_days: int


@router.post(
    "/demand/csv",
    response_model=CsvImportOut,
    status_code=201,
    operation_id="importSupplyDemandCsv",
)
async def import_demand_csv(  # noqa: PLR0917
    actor: Manage,
    session: SessionDep,
    settings: SettingsDep,
    file: Annotated[UploadFile, File()],
    period_end: Annotated[date | None, Form()] = None,
    period_days: Annotated[int, Form(ge=1, le=93)] = 28,
) -> CsvImportOut:
    """The Search Console "Pages" export, while the API is not connected."""
    data = await file.read(settings.supply_demand_csv_max_bytes + 1)
    if len(data) > settings.supply_demand_csv_max_bytes:
        raise AppError("supply_demand_csv_too_large", status_code=413)
    end = period_end or today_local() - timedelta(days=1)
    result = await demand.import_pages_csv(
        session, actor, data, period_end=end, period_days=period_days
    )
    await targets.recompute(session, settings)
    return CsvImportOut(
        rows=result.rows,
        skipped=result.skipped,
        period_end=result.period_end,
        period_days=result.period_days,
    )


# ------------------------------------------------------------------ BO35 · Fontes e execuções


@router.get("/sources", response_model=sources.SourcePage, operation_id="listSupplySources")
async def list_sources(  # noqa: PLR0917
    actor: View,
    session: SessionDep,
    settings: SettingsDep,
    q: Annotated[str | None, Query(max_length=120)] = None,
    platform: Annotated[str | None, Query(max_length=60)] = None,
    status: Annotated[str | None, Query(max_length=12)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> sources.SourcePage:
    return await sources.list_sources(
        session, settings, q=q, platform=platform, status=status, limit=limit, offset=offset
    )


@router.get(
    "/sources/{source_id}", response_model=sources.SourceDetail, operation_id="getSupplySource"
)
async def get_source(
    source_id: uuid.UUID, actor: View, session: SessionDep, settings: SettingsDep
) -> sources.SourceDetail:
    return await sources.get_source(session, settings, source_id)


class SourceRef(BaseModel):
    id: uuid.UUID
    enabled: bool


@router.patch("/sources/{source_id}", response_model=SourceRef, operation_id="switchSupplySource")
async def switch_source(
    source_id: uuid.UUID, data: sources.SourceSwitchIn, actor: SupplyAdmin, session: SessionDep
) -> SourceRef:
    source = await sources.switch_source(session, actor, source_id, data)
    return SourceRef(id=source.id, enabled=source.enabled)


@router.get("/runs", response_model=list[sources.RunOut], operation_id="listSupplyRuns")
async def list_runs(
    actor: View, session: SessionDep, limit: Annotated[int, Query(ge=1, le=200)] = 50
) -> list[sources.RunOut]:
    return await sources.list_runs(session, limit)


@router.get("/budget", response_model=sources.BudgetOut, operation_id="getSupplyBudget")
async def get_budget(actor: View, session: SessionDep, settings: SettingsDep) -> sources.BudgetOut:
    return await sources.budget(session, settings)


@router.get(
    "/platforms", response_model=list[sources.PlatformRankOut], operation_id="listSupplyPlatforms"
)
async def list_platforms(
    actor: View, session: SessionDep, settings: SettingsDep
) -> list[sources.PlatformRankOut]:
    return await sources.platforms(session, settings)
