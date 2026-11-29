"""Broker prospecting in the backoffice (BO17-BO22). Thin: logic lives in app.domains.prospecting.

One permission dependency per action (matrix in app/domains/staff/permissions.py). The module is
off unless "prospecting" is in BACKOFFICE_MODULES.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ValidationError

from app.api.v1.staff_deps import SessionDep, SettingsDep, require_permission
from app.core.crypto import FieldCipher
from app.core.errors import AppError
from app.domains.prospecting import (
    contacts,
    enrichment,
    importer,
    profile,
    queue,
    scorer,
    scrape_import,
    work,
)
from app.domains.prospecting.importer import (
    DecisionsIn,
    DuplicateOut,
    ImportJobOut,
    LinkIn,
    MappingIn,
    Page,
    SuggestionOut,
    UploadMeta,
)
from app.domains.prospecting.models import ImportSourceKind
from app.domains.staff.audit import Actor
from app.domains.staff.permissions import Permission


def _module_on(settings: SettingsDep) -> None:
    if "prospecting" not in settings.backoffice_modules:
        raise AppError("not_found", status_code=404)


def get_cipher(settings: SettingsDep) -> FieldCipher:
    return FieldCipher.from_settings(settings)


CipherDep = Annotated[FieldCipher, Depends(get_cipher)]
View = Annotated[Actor, Depends(require_permission(Permission.PROSPECTING_VIEW))]
Work = Annotated[Actor, Depends(require_permission(Permission.PROSPECTING_WORK))]
Manage = Annotated[Actor, Depends(require_permission(Permission.PROSPECTING_MANAGE))]
ReviewMatches = Annotated[Actor, Depends(require_permission(Permission.PROSPECTING_REVIEW_MATCHES))]
Admin = Annotated[Actor, Depends(require_permission(Permission.PROSPECTING_ADMIN))]
Import = Annotated[Actor, Depends(require_permission(Permission.PROSPECTING_IMPORT))]
Reveal = Annotated[Actor, Depends(require_permission(Permission.PROSPECTING_REVEAL))]

router = APIRouter(
    prefix="/staff/prospecting", tags=["prospecting"], dependencies=[Depends(_module_on)]
)


# ------------------------------------------------------------------ import (BO21)


@router.get("/imports", response_model=list[ImportJobOut], operation_id="listProspectImports")
async def list_imports(actor: View, session: SessionDep) -> list[ImportJobOut]:
    return await importer.list_jobs(session)


@router.post(
    "/imports", response_model=ImportJobOut, status_code=201, operation_id="uploadProspectImport"
)
async def upload_import(  # noqa: PLR0917
    actor: Import,
    session: SessionDep,
    settings: SettingsDep,
    cipher: CipherDep,
    file: Annotated[UploadFile, File()],
    source_kind: Annotated[ImportSourceKind, Form()],
    source_label: Annotated[str, Form()],
    legal_basis_note: Annotated[str, Form()] = importer.DEFAULT_LEGAL_BASIS,
) -> ImportJobOut:
    try:
        meta = UploadMeta(
            source_kind=source_kind, source_label=source_label, legal_basis_note=legal_basis_note
        )
    except ValidationError as exc:
        raise AppError("validation_error", status_code=422) from exc
    # Read one byte past the limit so an oversized file is refused without loading all of it.
    data = await file.read(settings.prospect_import_max_bytes + 1)
    result = await importer.upload(
        session, actor, cipher, settings, file.filename or "importacao", data, meta
    )
    await session.commit()
    return result


@router.get("/imports/{job_id}", response_model=ImportJobOut, operation_id="getProspectImport")
async def get_import(job_id: uuid.UUID, actor: View, session: SessionDep) -> ImportJobOut:
    return await importer.get_job(session, job_id)


@router.put(
    "/imports/{job_id}/mapping", response_model=ImportJobOut, operation_id="mapProspectImport"
)
async def map_import(
    job_id: uuid.UUID, payload: MappingIn, actor: Import, session: SessionDep, cipher: CipherDep
) -> ImportJobOut:
    result = await importer.apply_mapping(session, actor, cipher, job_id, payload)
    await session.commit()
    return result


@router.get(
    "/imports/{job_id}/duplicates",
    response_model=Page[DuplicateOut],
    operation_id="listProspectImportDuplicates",
)
async def import_duplicates(
    job_id: uuid.UUID,
    actor: View,
    session: SessionDep,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[DuplicateOut]:
    return await importer.duplicates(session, job_id, offset)


@router.post(
    "/imports/{job_id}/decisions",
    response_model=ImportJobOut,
    operation_id="decideProspectImportDuplicates",
)
async def decide_duplicates(
    job_id: uuid.UUID, payload: DecisionsIn, actor: Import, session: SessionDep
) -> ImportJobOut:
    result = await importer.decide(session, actor, job_id, payload)
    await session.commit()
    return result


@router.get(
    "/imports/{job_id}/suggestions",
    response_model=Page[SuggestionOut],
    operation_id="listProspectImportSuggestions",
)
async def import_suggestions(
    job_id: uuid.UUID,
    actor: View,
    session: SessionDep,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[SuggestionOut]:
    return await importer.suggestions(session, job_id, offset)


@router.post(
    "/imports/{job_id}/links", response_model=ImportJobOut, operation_id="linkProspectImportAgency"
)
async def link_agency(
    job_id: uuid.UUID, payload: LinkIn, actor: Import, session: SessionDep
) -> ImportJobOut:
    result = await importer.set_link(session, actor, job_id, payload)
    await session.commit()
    return result


@router.post("/imports/{job_id}/run", response_model=ImportJobOut, operation_id="runProspectImport")
async def run_import(
    job_id: uuid.UUID, actor: Import, session: SessionDep, settings: SettingsDep, cipher: CipherDep
) -> ImportJobOut:
    """Imports for a few seconds and returns progress; call again until it says completed.
    After a failure the same call resumes from the last committed line."""
    return await importer.run_step(session, actor, cipher, settings, job_id)


@router.get(
    "/imports/{job_id}/report.csv",
    response_class=PlainTextResponse,
    operation_id="downloadProspectImportReport",
)
async def import_report(job_id: uuid.UUID, actor: View, session: SessionDep) -> PlainTextResponse:
    name, body = await importer.report_csv(session, actor, job_id)
    await session.commit()
    return PlainTextResponse(
        body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.post(
    "/imports/{job_id}/cancel", response_model=ImportJobOut, operation_id="cancelProspectImport"
)
async def cancel_import(job_id: uuid.UUID, actor: Import, session: SessionDep) -> ImportJobOut:
    result = await importer.cancel(session, actor, job_id)
    await session.commit()
    return result


# ------------------------------------------------------------------ contacts (LGPD)


@router.post(
    "/prospects/{prospect_id}/contact-points/{contact_point_id}/reveal",
    response_model=contacts.ProspectRevealOut,
    operation_id="revealProspectContact",
)
async def reveal_contact(  # noqa: PLR0917
    prospect_id: uuid.UUID,
    contact_point_id: uuid.UUID,
    payload: contacts.ProspectRevealIn,
    actor: Reveal,
    session: SessionDep,
    cipher: CipherDep,
) -> contacts.ProspectRevealOut:
    result = await contacts.reveal(
        session, actor, cipher, prospect_id, contact_point_id, payload.reason
    )
    await session.commit()
    return result


# ------------------------------------------------------------------ queue (BO17)


@router.get("/queue", response_model=queue.QueueOut, operation_id="getProspectQueue")
async def get_queue(
    actor: View,
    session: SessionDep,
    settings: SettingsDep,
    filters: Annotated[queue.QueueFilters, Query()],
) -> queue.QueueOut:
    result = await queue.build(session, actor, settings, filters)
    await session.commit()  # the holdout salt is created on first use
    return result


@router.post("/queue/assign", response_model=int, operation_id="assignProspects")
async def assign_prospects(
    payload: work.ProspectAssignIn, actor: Manage, session: SessionDep
) -> int:
    count = await work.assign(session, actor, payload)
    await session.commit()
    return count


@router.post("/queue/park", response_model=int, operation_id="parkProspects")
async def park_prospects(payload: work.ParkIn, actor: Manage, session: SessionDep) -> int:
    count = await work.park(session, actor, payload)
    await session.commit()
    return count


@router.put("/settings/reach-only", response_model=bool, operation_id="setProspectingReachOnly")
async def set_reach_only(payload: work.ReachOnlyIn, actor: Admin, session: SessionDep) -> bool:
    result = await work.set_reach_only(session, actor, payload)
    await session.commit()
    return result


# ------------------------------------------------------------------ 360 (BO18)


@router.get(
    "/prospects/{prospect_id}", response_model=profile.ProspectOut, operation_id="getProspect"
)
async def get_prospect(
    prospect_id: uuid.UUID, actor: View, session: SessionDep
) -> profile.ProspectOut:
    result = await profile.load(session, actor, prospect_id)
    await session.commit()  # the read is audited
    return result


@router.post("/prospects/{prospect_id}/notes", status_code=201, operation_id="addProspectNote")
async def add_prospect_note(
    prospect_id: uuid.UUID, payload: work.ProspectNoteIn, actor: Work, session: SessionDep
) -> None:
    await work.add_note(session, actor, prospect_id, payload.body)
    await session.commit()


@router.post("/prospects/{prospect_id}/tasks", status_code=201, operation_id="createProspectTask")
async def create_prospect_task(
    prospect_id: uuid.UUID, payload: work.ProspectTaskIn, actor: Work, session: SessionDep
) -> None:
    await work.create_task(session, actor, prospect_id, payload)
    await session.commit()


@router.post("/tasks/{task_id}/complete", status_code=204, operation_id="completeProspectTask")
async def complete_prospect_task(task_id: uuid.UUID, actor: Work, session: SessionDep) -> None:
    await work.complete_task(session, actor, task_id)
    await session.commit()


@router.post("/prospects/{prospect_id}/events", status_code=201, operation_id="logProspectEvent")
async def log_prospect_event(
    prospect_id: uuid.UUID, payload: work.EventIn, actor: Work, session: SessionDep
) -> None:
    await work.log_event(session, actor, prospect_id, payload)
    await session.commit()


@router.put(
    "/prospects/{prospect_id}/quadrant", status_code=204, operation_id="setProspectQuadrant"
)
async def set_prospect_quadrant(
    prospect_id: uuid.UUID, payload: work.QuadrantIn, actor: Manage, session: SessionDep
) -> None:
    await work.set_quadrant(session, actor, prospect_id, payload)
    await session.commit()


@router.post("/prospects/{prospect_id}/suppress", status_code=204, operation_id="suppressProspect")
async def suppress_prospect(
    prospect_id: uuid.UUID, payload: work.SuppressIn, actor: Manage, session: SessionDep
) -> None:
    await work.suppress(session, actor, prospect_id, payload)
    await session.commit()


@router.post(
    "/prospects/{prospect_id}/enrichment", status_code=201, operation_id="addProspectEnrichment"
)
async def add_enrichment(
    prospect_id: uuid.UUID,
    payload: enrichment.ManualFactIn,
    actor: ReviewMatches,
    session: SessionDep,
) -> None:
    await enrichment.add_manual(session, actor, prospect_id, payload)
    await session.commit()


class ReviewIn(BaseModel):
    decision: Literal["confirmed", "rejected"]


@router.post(
    "/prospects/{prospect_id}/enrichment/{record_id}/review",
    status_code=204,
    operation_id="reviewProspectEnrichment",
)
async def review_enrichment(
    prospect_id: uuid.UUID,
    record_id: uuid.UUID,
    payload: ReviewIn,
    actor: ReviewMatches,
    session: SessionDep,
) -> None:
    await enrichment.review(session, actor, prospect_id, record_id, payload.decision)
    await session.commit()


@router.post("/prospects/{prospect_id}/rescore", status_code=204, operation_id="rescoreProspect")
async def rescore_prospect(prospect_id: uuid.UUID, actor: Admin, session: SessionDep) -> None:
    await scorer.rescore_one(session, actor, prospect_id)
    await session.commit()


# ------------------------------------------------------------------ crawls (BO21, CLAUDE.md §8.5)


@router.get(
    "/scrape-runs",
    response_model=list[scrape_import.ScrapeRunOut],
    operation_id="listProspectScrapeRuns",
)
async def list_scrape_runs(actor: View, session: SessionDep) -> list[scrape_import.ScrapeRunOut]:
    return await scrape_import.list_runs(session)


@router.get(
    "/scrape-matches",
    response_model=list[scrape_import.ScrapeMatchOut],
    operation_id="listProspectScrapeMatches",
)
async def list_scrape_matches(
    actor: View,
    session: SessionDep,
    cipher: CipherDep,
    run_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[scrape_import.ScrapeMatchOut]:
    return await scrape_import.pending_matches(session, cipher, run_id)


@router.post(
    "/scrape-matches/{match_id}/decision",
    status_code=204,
    operation_id="decideProspectScrapeMatch",
)
async def decide_scrape_match(
    match_id: uuid.UUID,
    payload: scrape_import.ScrapeDecisionIn,
    actor: ReviewMatches,
    session: SessionDep,
    cipher: CipherDep,
) -> None:
    await scrape_import.resolve_match(session, cipher, match_id, payload.decision, actor)
