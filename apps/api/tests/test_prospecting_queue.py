"""BO17 queue, BO18 360, staff actions, enrichment review, nightly job and the sign-up handoff."""

from __future__ import annotations

import itertools
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import FieldCipher
from app.core.settings import Settings
from app.core.tenancy import bind_workspace
from app.core.time import utcnow
from app.domains.accounts.models import AccountNote, AuditLog
from app.domains.accounts.schemas import BrokerProfileUpdate
from app.domains.accounts.service import update_broker_profile
from app.domains.prospecting import handoff, scorer
from app.domains.prospecting.contacts import add_contact_point
from app.domains.prospecting.models import (
    ConsentBasis,
    ConsentPurpose,
    ConsentSource,
    ConsentStatus,
    EnrichmentRecord,
    JobRun,
    Prospect,
    ProspectChannel,
    ProspectConsent,
    ProspectCreciStatus,
    ProspectEvent,
    ProspectKind,
    ProspectScore,
    ProspectStatus,
    ProspectSuppression,
    Quadrant,
    ScoreRun,
    ScoreRunStatus,
)
from app.domains.staff.models import StaffRole
from app.integrations.places.fake import FakePlaces
from app.integrations.registry import Integrations
from app.jobs import prospecting as jobs
from tests.staff_helpers import add_broker, make_client, signed_in_as, staff_settings

BASE = "/v1/staff/prospecting"
CIPHER = FieldCipher.from_settings(Settings())
_seq = itertools.count(1)
MODULES = ["overview", "creci", "captures", "accounts", "team", "prospecting"]


@pytest.fixture
async def api(make_session, integrations: Integrations) -> AsyncIterator[AsyncClient]:  # type: ignore[no-untyped-def]
    async with make_client(
        make_session, integrations, staff_settings(backoffice_modules=MODULES)
    ) as client:
        yield client


async def prospect(
    session: AsyncSession,
    name: str,
    *,
    listings: int | None = None,
    hoods: list[str] | None = None,
    email: str | None = "x@exemplo.com",
    phone: str | None = "+5511987654342",
    kind: ProspectKind = ProspectKind.PF,
    status: ProspectCreciStatus = ProspectCreciStatus.ACTIVE,
    city: str | None = "São Paulo",
    holdout: bool = False,
    cnpj: str | None = None,
    year: int | None = 2016,
) -> Prospect:
    n = next(_seq)
    row = Prospect(
        kind=kind,
        name=name,
        creci_uf="SP",
        creci_number=f"{800000 + n}-{'J' if kind == ProspectKind.PJ else 'F'}",
        creci_status=status,
        city=city,
        neighborhoods=hoods if hoods is not None else ["Moema"],
        holdout=holdout,
        cnpj=cnpj,
        registered_year=year,
    )
    session.add(row)
    await session.flush()
    if email:
        await add_contact_point(
            session,
            CIPHER,
            row.id,
            ProspectChannel.EMAIL,
            email.replace("x@", f"x{n}@"),
            source="test",
        )
        session.add(
            ProspectConsent(
                prospect_id=row.id,
                channel=ProspectChannel.EMAIL,
                purpose=ConsentPurpose.OUTREACH,
                basis=ConsentBasis.LEGITIMATE_INTEREST,
                status=ConsentStatus.GRANTED,
                source=ConsentSource.IMPORT,
                proof={},
                granted_at=utcnow(),
            )
        )
    if phone:
        await add_contact_point(
            session,
            CIPHER,
            row.id,
            ProspectChannel.PHONE,
            phone[:-2] + f"{n % 100:02d}",
            source="test",
        )
    if listings is not None:
        session.add(
            EnrichmentRecord(
                prospect_id=row.id,
                source="manual",
                source_label="ZAP (manual)",
                field="active_listings",
                value=listings,
                confidence=1.0,
                collected_at=utcnow(),
                review_status="confirmed",
            )
        )
    await session.commit()
    return row


async def base(session: AsyncSession) -> dict[str, Prospect]:
    rows = {
        "marina": await prospect(
            session, "Marina Okada", listings=46, hoods=["Moema", "Vila Mariana"]
        ),
        "luciana": await prospect(session, "Luciana Prates", listings=38, hoods=["Pinheiros"]),
        "bruno": await prospect(session, "Bruno Santana", listings=5, hoods=["Butantã"]),
        "quiet": await prospect(session, "Sem Contato", listings=60, email=None, phone=None),
        "inactive": await prospect(session, "Inativo", status=ProspectCreciStatus.INACTIVE),
        "outside": await prospect(session, "Campinas", city="Campinas", hoods=[]),
        "patricia": await prospect(session, "Patrícia Lemos", listings=33, holdout=True),
        "thin": await prospect(session, "Pouco Dado", listings=None, hoods=[]),
    }
    return rows


# ------------------------------------------------------------------ runs and the queue


async def test_queue_before_any_score_run(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    await signed_in_as(api, integrations, session, StaffRole.COMMERCIAL)
    body = (await api.get(f"{BASE}/queue")).json()
    assert body["has_base"] is False and body["scores"]["state"] == "none" and body["items"] == []
    await prospect(session, "Marina Okada")
    body = (await api.get(f"{BASE}/queue")).json()
    assert body["has_base"] is True and body["total"] == 0


async def test_score_run_gates_ranks_and_serves_the_queue(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    rows = await base(session)
    run = await scorer.run_scores(session, trigger="backfill")
    assert run.status == ScoreRunStatus.SUCCEEDED
    assert run.excluded == {"creci_not_active": 1, "outside_sao_paulo": 1}
    assert run.scored_count == 6

    scores = {
        s.prospect_id: s
        for s in (
            await session.execute(select(ProspectScore).where(ProspectScore.run_id == run.id))
        ).scalars()
    }
    quiet = scores[rows["quiet"].id]
    assert quiet.quadrant == Quadrant.PARK and quiet.parked_reason == "no_contact_point"
    await session.refresh(rows["quiet"])
    assert rows["quiet"].status == ProspectStatus.PARKED
    thin = scores[rows["thin"].id]
    assert (
        thin.insufficient is True and thin.quadrant is None and thin.coverage == pytest.approx(0.15)
    )
    marina = scores[rows["marina"].id]
    assert marina.p_components["inventory"]["value"] == 46
    assert marina.p_components["neighborhood_fit"]["value"] == ["Moema", "Vila Mariana"]
    assert marina.priority == pytest.approx(marina.p * marina.e / 100, abs=0.01)
    assert marina.drivers and marina.drivers[0]["key"] in {"inventory", "neighborhood_fit"}

    await signed_in_as(api, integrations, session, StaffRole.READ_ONLY)
    for quadrant in Quadrant:
        body = (await api.get(f"{BASE}/queue", params={"quadrant": quadrant.value})).json()
        assert body["scores"]["state"] == "ok" and body["scores"]["model_version"] == "v1.0"
        priorities = [i["priority"] for i in body["items"]]
        assert priorities == sorted(priorities, reverse=True)
        names = {i["name"] for i in body["items"]}
        assert "Patrícia Lemos" not in names  # control group is listed apart
        assert "Inativo" not in names and "Campinas" not in names
    assert sum(body["quadrants"].values()) == 4  # marina, luciana, bruno, quiet (thin has none)
    assert body["needs_you"]["insufficient"] == 1 and body["holdout_count"] == 1

    insufficient = (await api.get(f"{BASE}/queue", params={"insufficient": True})).json()
    assert [i["name"] for i in insufficient["items"]] == ["Pouco Dado"]
    assert insufficient["items"][0]["insufficient"] is True
    control = (await api.get(f"{BASE}/queue", params={"holdout": True})).json()
    assert [i["name"] for i in control["items"]] == ["Patrícia Lemos"]

    everyone = []
    for quadrant in Quadrant:
        everyone += (await api.get(f"{BASE}/queue", params={"quadrant": quadrant.value})).json()[
            "items"
        ]
    item = next(i for i in everyone if i["name"] == "Marina Okada")
    assert item["phone"].startswith("(11) 9····-··") and "@" not in str(item)
    assert item["channels"] == ["email", "phone"] and item["next_step"]["kind"] == "first_contact"
    assert item["active_listings"] == 46 and item["coverage"] > 0.5


async def test_filters(api: AsyncClient, integrations: Integrations, session: AsyncSession) -> None:
    await base(session)
    await scorer.run_scores(session, trigger="backfill")
    await signed_in_as(api, integrations, session, StaffRole.COMMERCIAL)

    async def names(**params: Any) -> set[str]:
        found: set[str] = set()
        for quadrant in Quadrant:
            body = (
                await api.get(f"{BASE}/queue", params={"quadrant": quadrant.value, **params})
            ).json()
            found |= {i["name"] for i in body["items"]}
        return found

    assert await names(q="marina") == {"Marina Okada"}
    assert await names(neighborhood="Pinheiros") == {"Luciana Prates"}
    assert await names(listings_min=40) == {"Marina Okada", "Sem Contato"}
    assert await names(last_contact="never") >= {"Marina Okada"}
    assert await names(last_contact="7d") == set()
    assert await names(mine=True) == set()


async def test_failed_run_keeps_the_last_good_scores(
    api: AsyncClient,
    integrations: Integrations,
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await base(session)
    good = await scorer.run_scores(session, trigger="backfill")

    def boom(*_: Any, **__: Any) -> Any:
        raise RuntimeError("bad data")

    monkeypatch.setattr(scorer, "_score", boom)
    with pytest.raises(RuntimeError):
        await scorer.run_scores(session, trigger="nightly")
    latest = await scorer.latest_run(session)
    assert latest is not None and latest.status == ScoreRunStatus.FAILED
    assert (await scorer.current_run(session)).id == good.id  # type: ignore[union-attr]

    await signed_in_as(api, integrations, session, StaffRole.COMMERCIAL)
    body = (await api.get(f"{BASE}/queue")).json()
    assert body["scores"]["state"] == "stale" and body["scores"]["retry_at"]
    assert body["scores"]["last_scored_at"]
    assert sum(body["quadrants"].values()) >= 1  # yesterday's scores still serve


async def test_reach_only_is_admin_only_audited_and_reorders(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    await base(session)
    await scorer.run_scores(session, trigger="backfill")
    await signed_in_as(api, integrations, session, StaffRole.COMMERCIAL)
    payload = {"enabled": True, "reason": "H3 rejeitada na revisão de 01/12"}
    assert (await api.put(f"{BASE}/settings/reach-only", json=payload)).status_code == 403
    await signed_in_as(api, integrations, session, StaffRole.ADMIN)
    assert (await api.put(f"{BASE}/settings/reach-only", json=payload)).json() is True
    body = (await api.get(f"{BASE}/queue")).json()
    assert body["reach_only"] is True
    audit = (
        await session.execute(
            select(AuditLog).where(AuditLog.action == "prospecting.reach_only_on")
        )
    ).scalar_one()
    assert audit.reason == payload["reason"]


# ------------------------------------------------------------------ 360 and actions


async def test_360_is_audited_and_masked(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    rows = await base(session)
    await scorer.run_scores(session, trigger="backfill")
    marina = rows["marina"]
    await signed_in_as(api, integrations, session, StaffRole.FINANCE)
    assert (await api.get(f"{BASE}/prospects/{marina.id}")).status_code == 403
    await signed_in_as(api, integrations, session, StaffRole.READ_ONLY)
    body = (await api.get(f"{BASE}/prospects/{marina.id}")).json()
    assert body["creci"].startswith("CRECI-SP ") and body["score"]["model_version"] == "v1.0"
    assert {c["channel"]: c["status"] for c in body["consents"]} == {
        "whatsapp": None,
        "email": "granted",
    }
    assert all("@" not in c["masked"] or c["masked"].endswith("@…") for c in body["contact_points"])
    assert body["region"] == [
        {"neighborhood": "Moema", "our_stock": 0, "searches_per_month": None},
        {"neighborhood": "Vila Mariana", "our_stock": 0, "searches_per_month": None},
    ]
    assert {t["type"] for t in body["timeline"]} == {"scored"}
    assert (
        await session.execute(select(func.count()).where(AuditLog.action == "prospect.viewed"))
    ).scalar_one() == 1
    # Leitura reads but never writes.
    assert (
        await api.post(f"{BASE}/prospects/{marina.id}/notes", json={"body": "oi"})
    ).status_code == 403


async def test_work_actions_update_the_timeline_and_status(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    rows = await base(session)
    marina = rows["marina"]
    staff = await signed_in_as(api, integrations, session, StaffRole.COMMERCIAL)
    url = f"{BASE}/prospects/{marina.id}"
    assert (
        await api.post(f"{url}/notes", json={"body": "Prefere ligação de manhã"})
    ).status_code == 201
    due = (utcnow() + timedelta(hours=2)).isoformat()
    assert (
        await api.post(f"{url}/tasks", json={"title": "Demo com Marina", "due_at": due})
    ).status_code == 201
    r = await api.post(
        f"{url}/events", json={"type": "call_logged", "channel": "phone", "note": "Atendeu"}
    )
    assert r.status_code == 201
    future = (utcnow() + timedelta(days=1)).isoformat()
    assert (
        await api.post(f"{url}/events", json={"type": "demo_booked", "at": future})
    ).status_code == 422
    assert (
        await api.post(f"{url}/events", json={"type": "message_sent"})
    ).status_code == 422  # senders only
    await api.post(f"{url}/events", json={"type": "demo_booked", "channel": "phone"})

    body = (await api.get(url)).json()
    assert body["status"] == "demo_booked"
    assert [n["body"] for n in body["notes"]] == ["Prefere ligação de manhã"]
    assert body["tasks"][0]["title"] == "Demo com Marina" and body["tasks"][0]["owner_name"]
    types = [t["type"] for t in body["timeline"]]
    assert {"note_added", "task_created", "call_logged", "demo_booked"} <= set(types)
    call = next(t for t in body["timeline"] if t["type"] == "call_logged")
    assert (
        call["actor_type"] == "staff"
        and call["actor_name"] == staff.name
        and call["channel"] == "phone"
    )

    queue = (await api.get(f"{BASE}/queue")).json()
    assert queue["needs_you"]["tasks_due_today"] in (0, 1)  # due today unless it crosses midnight
    task_id = body["tasks"][0]["id"]
    assert (await api.post(f"{BASE}/tasks/{task_id}/complete")).status_code == 204

    # The call counts as a touch: E blends towards E1 on the next run.
    await scorer.run_scores(session, trigger="backfill")
    score = (
        (
            await session.execute(
                select(ProspectScore)
                .where(ProspectScore.prospect_id == marina.id)
                .order_by(ProspectScore.scored_at.desc())
            )
        )
        .scalars()
        .first()
    )
    assert (
        score is not None
        and score.touches == 1
        and score.blend_alpha == pytest.approx(1 / 3, abs=1e-3)
    )
    assert [e["type"] for e in score.e1_events] == ["demo_booked"]


async def test_manage_actions_by_role(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    rows = await base(session)
    await scorer.run_scores(session, trigger="backfill")
    ids = [str(rows["marina"].id), str(rows["luciana"].id)]
    ops = await signed_in_as(api, integrations, session, StaffRole.OPERATIONS)
    assert (
        await api.post(
            f"{BASE}/queue/assign", json={"prospect_ids": ids, "owner_staff_id": str(ops.id)}
        )
    ).status_code == 403
    com = await signed_in_as(api, integrations, session, StaffRole.COMMERCIAL)
    assert (
        await api.post(
            f"{BASE}/queue/assign", json={"prospect_ids": ids, "owner_staff_id": str(com.id)}
        )
    ).json() == 2
    assert (await api.get(f"{BASE}/queue", params={"mine": True})).status_code == 200

    r = await api.post(
        f"{BASE}/queue/park", json={"prospect_ids": [ids[1]], "reason": "Mudou de cidade"}
    )
    assert r.json() == 1
    await session.refresh(rows["luciana"])
    assert (
        rows["luciana"].quadrant == Quadrant.PARK
        and rows["luciana"].quadrant_override == Quadrant.PARK
    )

    url = f"{BASE}/prospects/{ids[0]}/quadrant"
    assert (await api.put(url, json={"quadrant": "close_now", "reason": ""})).status_code == 422
    assert (
        await api.put(url, json={"quadrant": "close_now", "reason": "Indicação do Pedro"})
    ).status_code == 204
    await scorer.run_scores(session, trigger="backfill")
    await session.refresh(rows["marina"])
    assert rows["marina"].quadrant == Quadrant.CLOSE_NOW  # the override survives the next run

    r = await api.post(
        f"{BASE}/prospects/{ids[0]}/suppress",
        json={"scope": "all", "reason": "Pediu por telefone para não ser contatada"},
    )
    assert r.status_code == 204
    await session.refresh(rows["marina"])
    assert rows["marina"].status == ProspectStatus.SUPPRESSED
    assert (
        await session.execute(
            select(func.count()).where(ProspectSuppression.prospect_id == rows["marina"].id)
        )
    ).scalar_one() >= 2
    for quadrant in Quadrant:
        body = (await api.get(f"{BASE}/queue", params={"quadrant": quadrant.value})).json()
        assert "Marina Okada" not in {i["name"] for i in body["items"]}


async def test_enrichment_review_and_manual_entry(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    rows = await base(session)
    marina = rows["marina"]
    session.add(
        EnrichmentRecord(
            prospect_id=marina.id,
            source="manual",
            source_label="Imovelweb (manual)",
            field="active_listings",
            value=90,
            confidence=0.66,
            collected_at=utcnow(),
        )
    )
    await session.commit()
    run = await scorer.run_scores(session, trigger="backfill")
    first = (
        await session.execute(
            select(ProspectScore).where(
                ProspectScore.run_id == run.id, ProspectScore.prospect_id == marina.id
            )
        )
    ).scalar_one()
    assert first.p_components["inventory"]["value"] == 46  # 0,66 waits for a person

    await signed_in_as(api, integrations, session, StaffRole.OPERATIONS)
    queue = (await api.get(f"{BASE}/queue")).json()
    assert queue["needs_you"]["matches_to_review"] == 1
    body = (await api.get(f"{BASE}/prospects/{marina.id}")).json()
    pending = next(r for r in body["enrichment"] if r["needs_review"])
    url = f"{BASE}/prospects/{marina.id}/enrichment/{pending['id']}/review"
    assert (await api.post(url, json={"decision": "confirmed"})).status_code == 204
    r = await api.post(
        f"{BASE}/prospects/{marina.id}/enrichment",
        json={"field": "exclusive_share", "value": 1.4, "source_label": "Conversa"},
    )
    assert r.status_code == 422
    r = await api.post(
        f"{BASE}/prospects/{marina.id}/enrichment",
        json={
            "field": "creci_status",
            "value": {"status": "inactive"},
            "source_label": "Consulta CRECI-SP (manual)",
        },
    )
    assert r.status_code == 201
    await session.refresh(marina)
    assert marina.creci_status == ProspectCreciStatus.INACTIVE

    await signed_in_as(api, integrations, session, StaffRole.ADMIN)
    assert (await api.post(f"{BASE}/prospects/{marina.id}/rescore")).status_code == 204
    gone = (
        await session.execute(
            select(ProspectScore).where(
                ProspectScore.run_id == run.id, ProspectScore.prospect_id == marina.id
            )
        )
    ).scalar_one_or_none()
    assert gone is None  # now excluded by the CRECI gate


async def test_rescore_is_admin_only(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    rows = await base(session)
    await scorer.run_scores(session, trigger="backfill")
    await signed_in_as(api, integrations, session, StaffRole.COMMERCIAL)
    assert (await api.post(f"{BASE}/prospects/{rows['marina'].id}/rescore")).status_code == 403


# ------------------------------------------------------------------ nightly job


async def test_nightly_enriches_scores_once_a_day_and_resumes(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.domains.prospecting.models import CnpjCompany  # noqa: PLC0415

    session.add(
        CnpjCompany(
            cnpj="12345678000190",
            legal_name="Cedro Imóveis Ltda",
            trade_name="Cedro Imóveis",
            cnae="6821801",
            city="São Paulo",
            uf="SP",
            registration_status="ativa",
            opened_on=utcnow() - timedelta(days=4000),
            loaded_at=utcnow(),
        )
    )
    await session.commit()
    rows = await base(session)
    cedro = await prospect(
        session, "Imobiliária Cedro", kind=ProspectKind.PJ, cnpj="12345678000190", listings=214
    )
    settings = Settings()
    places = FakePlaces()

    monkeypatch.setattr(jobs, "CHUNK", 3)
    real = jobs.enrichment.enrich
    calls = {"n": 0}

    async def flaky(*args: Any, **kwargs: Any) -> int:
        calls["n"] += 1
        if calls["n"] == 5:
            raise RuntimeError("timeout")
        return await real(*args, **kwargs)

    monkeypatch.setattr(jobs.enrichment, "enrich", flaky)
    with pytest.raises(RuntimeError):
        await jobs.nightly(session, settings, places)
    failed = (
        (await session.execute(select(JobRun).order_by(JobRun.started_at.desc()))).scalars().first()
    )
    assert failed is not None and failed.status == "failed" and failed.cursor.get("after_id")

    monkeypatch.setattr(jobs.enrichment, "enrich", real)
    result = await jobs.nightly(session, settings, places)
    assert result["resumed"] is True and "score_run_id" in result
    enriched = (
        await session.execute(
            select(func.count(func.distinct(ProspectEvent.prospect_id))).where(
                ProspectEvent.type == "enriched"
            )
        )
    ).scalar_one()
    assert enriched == len(rows) + 1  # every prospect once, none twice
    company = (
        await session.execute(
            select(EnrichmentRecord).where(
                EnrichmentRecord.prospect_id == cedro.id, EnrichmentRecord.field == "company"
            )
        )
    ).scalar_one()
    assert company.value["found"] is True and company.confidence == pytest.approx(0.99)
    assert places.queries == []  # Places only for the top two quadrants, after a first score

    again = await jobs.nightly(session, settings, places)
    assert again["score_run"] == "already_today"
    forced = await jobs.nightly(session, settings, places, force=True)
    assert "score_run_id" in forced
    runs = (
        await session.execute(
            select(func.count()).where(ScoreRun.status == ScoreRunStatus.SUCCEEDED)
        )
    ).scalar_one()
    assert runs == 2


async def test_places_only_keeps_the_place_id(session: AsyncSession) -> None:
    from app.domains.prospecting import enrichment  # noqa: PLC0415

    row = await prospect(session, "Marina Okada", listings=46)
    row.quadrant = Quadrant.CLOSE_NOW
    places = FakePlaces()
    await enrichment.enrich(session, row, enrichment.sources_for(row, places))
    await session.commit()
    rec = (
        await session.execute(
            select(EnrichmentRecord).where(EnrichmentRecord.field == "google_business_profile")
        )
    ).scalar_one()
    assert rec.value == {"found": True, "place_id": "sandbox-place-marina"}
    assert rec.confidence == pytest.approx(1.0)  # "Marina Okada" vs "Marina Okada Imóveis"
    assert places.queries == ["Marina Okada corretor de imóveis São Paulo"]


# ------------------------------------------------------------------ sign-up handoff


async def test_signup_links_by_creci_then_email(session: AsyncSession) -> None:
    by_creci = await prospect(session, "Ana Ribeiro")
    by_creci.creci_number = "123456-F"
    await session.commit()
    broker = await add_broker(session, "Ana Ribeiro", creci=None)
    bind_workspace(session, broker.workspace_id)
    await update_broker_profile(
        session,
        broker.user_id,
        BrokerProfileUpdate(creci_number="123.456", creci_state="SP", creci_kind="F"),
    )
    await session.commit()
    await session.refresh(by_creci)
    assert (
        by_creci.status == ProspectStatus.CONVERTED
        and by_creci.converted_account_id == broker.workspace_id
    )
    note = (
        await session.execute(
            select(AccountNote).where(AccountNote.workspace_id == broker.workspace_id)
        )
    ).scalar_one()
    assert "Veio da prospecção" in note.body and "CRECI-SP 123.456-F" in note.body
    assert broker.creci_verified_at is None  # never verifies the CRECI by itself

    other = await add_broker(session, "Rafael Souza", creci=None)
    by_email = await prospect(session, "Rafael Souza", email=None)
    from app.domains.accounts.models import User  # noqa: PLC0415

    user = await session.get(User, other.user_id)
    assert user is not None
    await add_contact_point(
        session, CIPHER, by_email.id, ProspectChannel.EMAIL, user.email, source="test"
    )
    await session.commit()
    assert await handoff.reconcile(session, CIPHER) == 1
    assert await handoff.reconcile(session, CIPHER) == 0  # never linked twice
    await session.refresh(by_email)
    assert by_email.converted_account_id == other.workspace_id
    event = (
        await session.execute(
            select(ProspectEvent).where(
                ProspectEvent.prospect_id == by_email.id, ProspectEvent.type == "converted"
            )
        )
    ).scalar_one()
    assert event.payload["matched_on"] == "email"


async def test_receita_loader_keeps_real_estate_in_sao_paulo(
    session: AsyncSession, tmp_path: Any
) -> None:
    import zipfile  # noqa: PLC0415

    from app.domains.prospecting.models import CnpjCompany  # noqa: PLC0415
    from app.jobs.receita_cnpj import load  # noqa: PLC0415

    def line(basic: str, cnae: str, city: str, status: str = "02") -> str:
        cols = [
            basic,
            "0001",
            "90",
            "1",
            "CEDRO IMOVEIS",
            status,
            "20200101",
            "00",
            "",
            "",
            "20140310",
            cnae,
        ]
        cols += ["", "RUA", "X", "1", "", "TATUAPE", "03000000", "SP", city]
        return ";".join(f'"{c}"' for c in cols)

    est = tmp_path / "Estabelecimentos0.zip"
    with zipfile.ZipFile(est, "w") as archive:
        archive.writestr(
            "K3241.ESTABELE",
            "\n".join(
                [
                    line("12345678", "6821801", "7107"),
                    line("87654321", "6821801", "6291"),  # Campinas
                    line("11112222", "4711302", "7107"),  # a supermarket
                    line("33334444", "6822600", "7107", status="08"),
                ]
            ).encode("latin-1"),
        )
    emp = tmp_path / "Empresas0.csv"
    emp.write_bytes(
        '"12345678";"CEDRO IMÓVEIS LTDA";"2062";"49";"0,00";"03";""\n'.encode("latin-1")
    )
    assert await load(session, CIPHER, [est], [emp], prospects=False) == (2, 0)
    cedro = await session.get(CnpjCompany, "12345678000190")
    assert (
        cedro is not None
        and cedro.legal_name == "Cedro Imóveis LTDA"
        and cedro.registration_status == "ativa"
    )
    assert cedro.opened_on is not None and cedro.opened_on.year == 2014
    closed = await session.get(CnpjCompany, "33334444000190")
    assert closed is not None and closed.registration_status == "baixada"
    assert await load(session, CIPHER, [est], [emp], prospects=False) == (
        2,
        0,
    )  # re-run: same rows, no duplicates
