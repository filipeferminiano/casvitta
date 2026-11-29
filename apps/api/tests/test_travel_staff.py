"""Casvitta Viagens TR-C3: the staff host verification queue (permissions, documents, decisions,
audit) and its effect on search."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenancy import cross_tenant
from app.domains.accounts.models import AuditLog
from app.domains.staff.models import StaffRole
from app.domains.travel.demo import seed_travel_demo
from app.domains.travel.models import CheckStatus, Host, HostDocument, HostDocumentKind
from app.integrations.registry import Integrations
from tests.staff_helpers import make_client, signed_in_as, staff_settings


async def _pending_host(session: AsyncSession, integrations: Integrations) -> Host:
    """The demo's Paulo R. (owner, in review) with his two documents in storage."""
    await seed_travel_demo(session)
    with cross_tenant(session):
        host = await session.scalar(select(Host).where(Host.display_name == "Paulo R."))
        assert host is not None
        host.submitted_at = datetime(2026, 11, 27, 10, 0, tzinfo=UTC)
        for kind in (HostDocumentKind.IDENTITY, HostDocumentKind.OWNERSHIP):
            key = f"private/travel/hosts/{host.id}/{kind}.pdf"
            await integrations.storage.put(key, b"%PDF-1.4 " + kind.encode(), "application/pdf")
            session.add(
                HostDocument(
                    workspace_id=host.workspace_id,
                    host_id=host.id,
                    kind=kind,
                    storage_key=key,
                    filename=f"{kind}.pdf",
                    content_type="application/pdf",
                    size_bytes=12,
                )
            )
        await session.commit()
    return host


async def test_queue_decide_and_audit(
    make_session,  # type: ignore[no-untyped-def]
    integrations: Integrations,
    session: AsyncSession,
) -> None:
    host = await _pending_host(session, integrations)
    async with make_client(
        make_session, integrations, staff_settings(travel_public=True, travel_include_demo=True)
    ) as api:
        await signed_in_as(api, integrations, session, StaffRole.OPERATIONS)
        queue = (await api.get("/v1/staff/travel/hosts")).json()
        assert [i["display_name"] for i in queue["items"]] == ["Paulo R."]
        assert queue["counts"]["in_review"] == 1 and queue["counts"]["verified"] >= 6

        detail = (await api.get(f"/v1/staff/travel/hosts/{host.id}")).json()
        assert detail["required"] == ["identity", "ownership"]
        assert [d["kind"] for d in detail["documents"]] == ["identity", "ownership"]
        assert detail["stays"][0]["code"] == "CV-G190"

        doc_id = detail["documents"][0]["id"]
        opened = await api.get(f"/v1/staff/travel/hosts/{host.id}/documents/{doc_id}")
        assert opened.status_code == 200 and opened.content.startswith(b"%PDF")
        assert opened.headers["cache-control"] == "no-store"

        refused = await api.post(
            f"/v1/staff/travel/hosts/{host.id}/checks",
            json={"check": "ownership", "status": "invalid"},
        )
        assert refused.status_code == 422  # a refusal needs a reason
        refused = await api.post(
            f"/v1/staff/travel/hosts/{host.id}/checks",
            json={"check": "ownership", "status": "invalid", "reason": "Escritura ilegível"},
        )
        assert refused.json()["checks"]["ownership"] == "invalid"
        assert refused.json()["review_reason"] == "Escritura ilegível"
        assert (await api.get("/v1/staff/travel/hosts?tab=rejected")).json()["counts"][
            "rejected"
        ] == 1
        wrong = await api.post(
            f"/v1/staff/travel/hosts/{host.id}/checks",
            json={"check": "cadastur", "status": "valid"},
        )
        assert wrong.status_code == 409  # an owner has no Cadastur check

        # Approving both checks makes the host verified: the stay appears in search.
        for check in ("identity", "ownership"):
            r = await api.post(
                f"/v1/staff/travel/hosts/{host.id}/checks", json={"check": check, "status": "valid"}
            )
            assert r.status_code == 200
        assert r.json()["verified"] is True
        search = (await api.get("/v1/public/travel/destinations/rs/gramado/stays")).json()
        assert "CV-G190" in {item["code"] for item in search["items"]}

        history = (await api.get(f"/v1/staff/travel/hosts/{host.id}")).json()["history"]
        assert [h["action"] for h in history].count("travel_host.check_decided") == 3
        assert "travel_host.document_opened" in {h["action"] for h in history}

    with cross_tenant(session):
        refreshed = await session.scalar(select(Host).where(Host.id == host.id))
        assert refreshed is not None
        await session.refresh(refreshed)
        assert refreshed.ownership_status == CheckStatus.VALID
        entries = (
            await session.scalars(select(AuditLog).where(AuditLog.entity == "travel_host"))
        ).all()
    assert any(e.reason == "Escritura ilegível" for e in entries)


async def test_roles(
    make_session,  # type: ignore[no-untyped-def]
    integrations: Integrations,
    session: AsyncSession,
) -> None:
    host = await _pending_host(session, integrations)
    with cross_tenant(session):
        doc = await session.scalar(select(HostDocument).where(HostDocument.host_id == host.id))
    assert doc is not None
    documents = f"/v1/staff/travel/hosts/{host.id}/documents/{doc.id}"
    async with make_client(make_session, integrations, staff_settings()) as api:
        assert (await api.get("/v1/staff/travel/hosts")).status_code == 401
        for role, can_view, can_verify in (
            (StaffRole.READ_ONLY, True, False),
            (StaffRole.COMMERCIAL, True, False),
            (StaffRole.FINANCE, False, False),
            (StaffRole.ADMIN, True, True),
        ):
            await signed_in_as(api, integrations, session, role)
            assert ((await api.get("/v1/staff/travel/hosts")).status_code == 200) is can_view, role
            assert ((await api.get(documents)).status_code == 200) is can_verify, role
