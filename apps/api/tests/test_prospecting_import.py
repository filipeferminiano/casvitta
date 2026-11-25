"""BO21 · CRECI import: buckets, dedup, decisions, PF -> PJ links, resume, encryption, roles."""

from __future__ import annotations

import csv
import io
import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.accounts.models import AuditLog
from app.domains.prospecting import importer
from app.domains.prospecting.models import (
    ConsentBasis,
    Hypothesis,
    Prospect,
    ProspectChannel,
    ProspectConsent,
    ProspectContactPoint,
    ProspectEvent,
    ProspectStatus,
    ProspectSuppression,
)
from app.domains.staff.models import StaffRole
from app.integrations.registry import Integrations
from tests.staff_helpers import make_client, signed_in_as, staff_settings

HEADER = [
    "Nome",
    "CRECI",
    "Tipo",
    "Situação",
    "E-mail",
    "Telefone",
    "Cidade",
    "Bairros",
    "Imobiliária",
]
BASE = "/v1/staff/prospecting"


def _row(
    name: str,
    creci: str,
    *,
    kind: str = "PF",
    status: str = "Ativo",
    email: str = "",
    phone: str = "",
    city: str = "São Paulo",
    hoods: str = "Moema",
    agency: str = "",
) -> list[str]:
    return [name, creci, kind, status, email, phone, city, hoods, agency]


def _csv(rows: list[list[str]]) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(HEADER)
    writer.writerows(rows)
    return out.getvalue().encode()


def _settings(**overrides: Any):  # type: ignore[no-untyped-def]
    return staff_settings(
        backoffice_modules=["overview", "creci", "captures", "accounts", "team", "prospecting"],
        **overrides,
    )


@pytest.fixture
async def api(make_session, integrations: Integrations) -> AsyncIterator[AsyncClient]:  # type: ignore[no-untyped-def]
    async with make_client(make_session, integrations, _settings()) as client:
        yield client


async def _upload(
    api: AsyncClient, rows: list[list[str]], name: str = "lista.csv"
) -> dict[str, Any]:
    r = await api.post(
        f"{BASE}/imports",
        files={"file": (name, _csv(rows), "text/csv")},
        data={"source_kind": "purchased_list", "source_label": "Lista CRECI-SP nov/2026"},
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _map(api: AsyncClient, job: dict[str, Any]) -> dict[str, Any]:
    r = await api.put(
        f"{BASE}/imports/{job['id']}/mapping", json={"mapping": job["suggested_mapping"]}
    )
    assert r.status_code == 200, r.text
    return r.json()


async def _run(api: AsyncClient, job_id: str) -> dict[str, Any]:
    for _ in range(50):
        r = await api.post(f"{BASE}/imports/{job_id}/run")
        assert r.status_code == 200, r.text
        if r.json()["status"] in {"completed", "failed"}:
            return r.json()
    raise AssertionError("import did not finish")


async def _prospect(session: AsyncSession, number: str) -> Prospect:
    return (
        await session.execute(select(Prospect).where(Prospect.creci_number == number))
    ).scalar_one()


async def _existing(session: AsyncSession, name: str, number: str, **kw: Any) -> Prospect:
    prospect = Prospect(
        kind=kw.pop("kind", "pf"),
        name=name,
        creci_uf="SP",
        creci_number=number,
        creci_status=kw.pop("creci_status", "active"),
        neighborhoods=kw.pop("neighborhoods", []),
        **kw,
    )
    session.add(prospect)
    await session.commit()
    return prospect


# ------------------------------------------------------------------ upload and mapping


async def test_upload_detects_columns_and_suggests_mapping(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    await signed_in_as(api, integrations, session, StaffRole.OPERATIONS)
    job = await _upload(api, [_row("Marina Okada", "214.583-F", email="marina@exemplo.com")])
    assert job["status"] == "uploaded" and job["total_rows"] == 1
    assert job["detected_columns"] == HEADER
    assert job["suggested_mapping"] == {
        "name": "Nome",
        "creci": "CRECI",
        "kind": "Tipo",
        "creci_status": "Situação",
        "email": "E-mail",
        "phone": "Telefone",
        "city": "Cidade",
        "neighborhoods": "Bairros",
        "agency_name": "Imobiliária",
    }
    assert job["legal_basis_note"] == importer.DEFAULT_LEGAL_BASIS
    # The staged line is encrypted: the address is not readable in the database.
    raw = (
        await session.execute(text("SELECT raw_ciphertext FROM prospect_import_rows"))
    ).scalar_one()
    assert b"marina@exemplo.com" not in raw
    audit = (
        await session.execute(select(AuditLog).where(AuditLog.action == "prospect_import.uploaded"))
    ).scalar_one()
    assert audit.details["legal_basis"] == importer.DEFAULT_LEGAL_BASIS

    again = await api.post(
        f"{BASE}/imports",
        files={
            "file": (
                "lista.csv",
                _csv([_row("Marina Okada", "214.583-F", email="marina@exemplo.com")]),
                "text/csv",
            )
        },
        data={"source_kind": "purchased_list", "source_label": "Lista CRECI-SP nov/2026"},
    )
    assert (
        again.status_code == 409 and again.json()["error"]["code"] == "prospecting.import_same_file"
    )


async def test_mapping_needs_name_and_creci(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    await signed_in_as(api, integrations, session, StaffRole.ADMIN)
    job = await _upload(api, [_row("Ana", "100.200-F")])
    r = await api.put(f"{BASE}/imports/{job['id']}/mapping", json={"mapping": {"name": "Nome"}})
    assert (
        r.status_code == 422 and r.json()["error"]["code"] == "prospecting.import_mapping_missing"
    )


@pytest.mark.parametrize(
    ("role", "upload", "read"),
    [
        (StaffRole.ADMIN, 201, 200),
        (StaffRole.OPERATIONS, 201, 200),
        (StaffRole.COMMERCIAL, 403, 200),
        (StaffRole.FINANCE, 403, 403),
        (StaffRole.READ_ONLY, 403, 200),
    ],
)
async def test_import_permissions_by_role(  # noqa: PLR0917
    api: AsyncClient,
    integrations: Integrations,
    session: AsyncSession,
    role: StaffRole,
    upload: int,
    read: int,
) -> None:
    await signed_in_as(api, integrations, session, role)
    r = await api.post(
        f"{BASE}/imports",
        files={"file": (f"{role.value}.csv", _csv([_row("Ana", "100.200-F")]), "text/csv")},
        data={"source_kind": "purchased_list", "source_label": "Lista teste"},
    )
    assert r.status_code == upload
    assert (await api.get(f"{BASE}/imports")).status_code == read


async def test_module_off_is_not_found(
    make_session, integrations: Integrations, session: AsyncSession
) -> None:  # type: ignore[no-untyped-def]
    async with make_client(make_session, integrations, staff_settings()) as off:
        await signed_in_as(off, integrations, session, StaffRole.ADMIN)
        assert (await off.get(f"{BASE}/imports")).status_code == 404


# ------------------------------------------------------------------ buckets and dedup


async def test_buckets_and_import(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    existing = await _existing(session, "Bruno Santana", "205441-F")
    session.add(
        ProspectSuppression(
            creci_uf="SP", creci_number="999001-F", reason="Pediu para sair", source="staff"
        )
    )
    await session.commit()
    await signed_in_as(api, integrations, session, StaffRole.OPERATIONS)
    rows = [
        _row(
            "Marina Okada",
            "214.583-F",
            email="Marina@Exemplo.com",
            phone="(11) 98765-4342",
            hoods="Moema, Vila Mariana",
        ),
        _row("Sem Número", "abc"),
        _row("Fora de SP", "300.100-F", city="Campinas"),
        _row("Inativo", "300.200-F", status="Cancelado"),
        _row("Marina de novo", "214583F"),  # same CRECI, another way of writing it
        _row("Bruno Santana", "205.441-F", email="bruno@exemplo.com"),  # already a prospect
        _row("Sem Contato", "300.300-F"),
        _row("Suprimido", "999.001-F", email="sup@exemplo.com"),
    ]
    job = await _map(api, await _upload(api, rows))
    counts = job["counts"]
    assert counts == {
        "total": 8,
        "valid": 2,
        "invalid_creci": 1,
        "outside_sp": 1,
        "inactive": 1,
        "duplicate": 2,
        "suppressed": 1,
        "no_contact": 1,
    }
    assert job["to_process"] == 4 and job["duplicates_pending"] == 2

    dupes = (await api.get(f"{BASE}/imports/{job['id']}/duplicates")).json()
    assert dupes["total"] == 2
    by_line = {d["line"]: d for d in dupes["items"]}
    assert by_line[6]["match_on"] == "in_file" and by_line[6]["existing"]["name"] == "Marina Okada"
    assert by_line[6]["existing"]["phone"] == "(11) 9····-··42"
    assert by_line[7]["match_on"] == "creci" and by_line[7]["can_create_new"] is False

    # Not before every duplicate is decided; "create new" is refused for a CRECI match.
    r = await api.post(f"{BASE}/imports/{job['id']}/run")
    assert (
        r.status_code == 409
        and r.json()["error"]["code"] == "prospecting.import_duplicates_pending"
    )
    r = await api.post(
        f"{BASE}/imports/{job['id']}/decisions",
        json={"items": [{"line": 7, "decision": "create_new"}]},
    )
    assert r.status_code == 422
    r = await api.post(f"{BASE}/imports/{job['id']}/decisions", json={"all": "merge"})
    assert r.json()["duplicates_pending"] == 0

    done = await _run(api, job["id"])
    assert done["status"] == "completed" and done["processed_rows"] == 4

    marina = await _prospect(session, "214583-F")
    assert marina.neighborhoods == ["Moema", "Vila Mariana"] and marina.status == ProspectStatus.NEW
    points = list(
        (
            await session.execute(
                select(ProspectContactPoint).where(ProspectContactPoint.prospect_id == marina.id)
            )
        ).scalars()
    )
    assert {p.masked for p in points} == {"marina@…", "(11) 9····-··42"}
    assert all(b"exemplo" not in p.value_ciphertext for p in points)
    email_consent = (
        await session.execute(
            select(ProspectConsent).where(ProspectConsent.prospect_id == marina.id)
        )
    ).scalar_one()
    assert (
        email_consent.channel == ProspectChannel.EMAIL
        and email_consent.basis == ConsentBasis.LEGITIMATE_INTEREST
    )
    assert email_consent.proof["legal_basis_note"] == importer.DEFAULT_LEGAL_BASIS

    await session.refresh(existing)
    bruno_points = (
        await session.execute(
            select(func.count()).where(ProspectContactPoint.prospect_id == existing.id)
        )
    ).scalar_one()
    assert bruno_points == 1  # merge added the e-mail to the existing record

    parked = await _prospect(session, "300300-F")
    assert parked.status == ProspectStatus.PARKED  # no contact point at all
    total = (await session.execute(select(func.count()).select_from(Prospect))).scalar_one()
    assert total == 3  # Marina, Bruno (existing), Sem Contato; nothing for the excluded lines
    types = set(
        (
            await session.execute(
                select(ProspectEvent.type).where(ProspectEvent.prospect_id == marina.id)
            )
        ).scalars()
    )
    assert types == {"imported", "merged"}


async def test_merge_fills_without_overwriting(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    existing = await _existing(
        session, "André Kato", "176330-F", agency_name="Paineira", city="São Paulo"
    )
    await signed_in_as(api, integrations, session, StaffRole.ADMIN)
    job = await _map(
        api, await _upload(api, [_row("André K.", "176.330-F", agency="Outra", hoods="Perdizes")])
    )
    await api.post(
        f"{BASE}/imports/{job['id']}/decisions", json={"items": [{"line": 2, "decision": "merge"}]}
    )
    await _run(api, job["id"])
    await session.refresh(existing)
    assert existing.name == "André Kato" and existing.agency_name == "Paineira"
    assert existing.neighborhoods == ["Perdizes"]


async def test_create_new_for_a_contact_match(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    await signed_in_as(api, integrations, session, StaffRole.ADMIN)
    first = await _map(
        api,
        await _upload(api, [_row("Sofia Mendes", "111.111-F", phone="(11) 91111-2222")], "a.csv"),
    )
    await _run(api, first["id"])
    second = await _map(
        api,
        await _upload(api, [_row("Caio Freitas", "222.222-F", phone="(11) 91111-2222")], "b.csv"),
    )
    dupes = (await api.get(f"{BASE}/imports/{second['id']}/duplicates")).json()["items"]
    assert dupes[0]["match_on"] == "contact" and dupes[0]["can_create_new"] is True
    await api.post(
        f"{BASE}/imports/{second['id']}/decisions",
        json={"items": [{"line": 2, "decision": "create_new"}]},
    )
    await _run(api, second["id"])
    assert (await _prospect(session, "222222-F")).name == "Caio Freitas"


async def test_pf_linked_to_agency_in_the_same_file(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    await signed_in_as(api, integrations, session, StaffRole.ADMIN)
    rows = [
        _row("André Kato", "176.330-F", phone="(11) 3333-4418"),  # PF first in the file
        _row("Sofia Mendes", "188.001-F", email="sofia@paineira.com.br"),
        _row(
            "Imobiliária Paineira",
            "31.902-J",
            kind="PJ",
            phone="(11) 3333-4418",
            email="contato@paineira.com.br",
        ),
    ]
    job = await _map(api, await _upload(api, rows))
    found = (await api.get(f"{BASE}/imports/{job['id']}/suggestions")).json()["items"]
    assert {(s["name"], s["reason"], s["agency_creci"]) for s in found} == {
        ("André Kato", "same_phone", "CRECI-SP 31.902-J"),
        ("Sofia Mendes", "email_domain", "CRECI-SP 31.902-J"),
    }
    await api.post(f"{BASE}/imports/{job['id']}/links", json={"line": 2, "accept": True})
    await _run(api, job["id"])
    agency = await _prospect(session, "31902-J")
    assert (await _prospect(session, "176330-F")).agency_prospect_id == agency.id
    assert (await _prospect(session, "188001-F")).agency_prospect_id is None  # not accepted


async def test_resumes_after_failure_without_duplicates(
    api: AsyncClient,
    integrations: Integrations,
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await signed_in_as(api, integrations, session, StaffRole.OPERATIONS)
    rows = [_row(f"Corretor {i}", f"{400000 + i}-F", email=f"c{i}@exemplo.com") for i in range(7)]
    job = await _map(api, await _upload(api, rows))
    monkeypatch.setattr(importer, "CHUNK", 3)
    real = importer._commit_row
    calls = {"n": 0}

    async def flaky(*args: Any, **kwargs: Any) -> None:
        calls["n"] += 1
        if calls["n"] == 5:  # second chunk, second line
            raise RuntimeError("connection lost")
        await real(*args, **kwargs)

    monkeypatch.setattr(importer, "_commit_row", flaky)
    failed = (await api.post(f"{BASE}/imports/{job['id']}/run")).json()
    assert failed["status"] == "failed" and failed["processed_rows"] == 3
    assert (await session.execute(select(func.count()).select_from(Prospect))).scalar_one() == 3

    monkeypatch.setattr(importer, "_commit_row", real)
    done = await _run(api, job["id"])  # "Retomar"
    assert done["status"] == "completed" and done["processed_rows"] == 7
    assert (await session.execute(select(func.count()).select_from(Prospect))).scalar_one() == 7
    actions = set((await session.execute(select(AuditLog.action))).scalars())
    assert {"prospect_import.failed", "prospect_import.completed"} <= actions


async def test_time_budget_returns_progress(
    make_session, integrations: Integrations, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(importer, "CHUNK", 2)
    async with make_client(
        make_session, integrations, _settings(prospect_import_step_seconds=0)
    ) as api:
        await signed_in_as(api, integrations, session, StaffRole.ADMIN)
        rows = [
            _row(f"Corretor {i}", f"{500000 + i}-F", email=f"d{i}@exemplo.com") for i in range(5)
        ]
        job = await _map(api, await _upload(api, rows))
        step = (await api.post(f"{BASE}/imports/{job['id']}/run")).json()
        assert step["status"] == "running" and step["processed_rows"] == 2
        assert (await _run(api, job["id"]))["processed_rows"] == 5


# ------------------------------------------------------------------ LGPD and the experiment


async def test_reveal_needs_permission_reason_and_is_audited(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    await signed_in_as(api, integrations, session, StaffRole.ADMIN)
    job = await _map(
        api, await _upload(api, [_row("Marina Okada", "214.583-F", email="marina@exemplo.com")])
    )
    await _run(api, job["id"])
    marina = await _prospect(session, "214583-F")
    point = (
        await session.execute(
            select(ProspectContactPoint).where(ProspectContactPoint.prospect_id == marina.id)
        )
    ).scalar_one()
    url = f"{BASE}/prospects/{marina.id}/contact-points/{point.id}/reveal"

    await signed_in_as(api, integrations, session, StaffRole.OPERATIONS)
    assert (await api.post(url, json={"reason": "Ligar para confirmar"})).status_code == 403
    await signed_in_as(api, integrations, session, StaffRole.COMMERCIAL)
    assert (await api.post(url, json={"reason": ""})).status_code == 422
    r = await api.post(url, json={"reason": "Ligar para confirmar a demo"})
    assert r.status_code == 200 and r.json()["value"] == "marina@exemplo.com"
    audit = (
        await session.execute(
            select(AuditLog).where(AuditLog.action == "prospect.contact_revealed")
        )
    ).scalar_one()
    assert audit.reason == "Ligar para confirmar a demo" and audit.entity_id == str(marina.id)
    assert "marina@exemplo.com" not in str(audit.details)
    wrong = f"{BASE}/prospects/{uuid.uuid4()}/contact-points/{point.id}/reveal"
    assert (await api.post(wrong, json={"reason": "Ligar para confirmar"})).status_code == 404


async def test_holdout_is_stored_and_deterministic(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    from app.domains.prospecting.holdout import holdout_salt, is_holdout  # noqa: PLC0415

    await signed_in_as(api, integrations, session, StaffRole.ADMIN)
    rows = [_row(f"Corretor {i}", f"{600000 + i}-F", email=f"h{i}@exemplo.com") for i in range(40)]
    await _run(api, (await _map(api, await _upload(api, rows)))["id"])
    salt = await holdout_salt(session)
    assert salt == await holdout_salt(session)  # written once
    prospects = list((await session.execute(select(Prospect))).scalars())
    assert all(p.holdout == is_holdout(p.id, salt) for p in prospects)
    ids = [uuid.UUID(int=i) for i in range(5000)]
    share = sum(is_holdout(i, "fixed-salt") for i in ids) / len(ids)
    assert 0.085 < share < 0.115
    assert [is_holdout(i, "fixed-salt") for i in ids[:50]] == [
        is_holdout(i, "fixed-salt") for i in ids[:50]
    ]


async def test_hypotheses_lock_after_the_first_contact(session: AsyncSession) -> None:
    keys = set((await session.execute(select(Hypothesis.key))).scalars())
    assert keys == {"H1", "H2", "H3"}
    await session.execute(
        text("UPDATE prospecting_hypotheses SET statement = statement || '' WHERE key = 'H1'")
    )
    prospect = await _existing(session, "Primeiro Contato", "700001-F")
    session.add(
        ProspectEvent(prospect_id=prospect.id, type="message_sent", actor_type="staff", payload={})
    )
    await session.commit()
    async with session.begin_nested():
        await session.execute(
            text(
                "UPDATE prospecting_hypotheses SET status = 'confirmed', result_value = 2.4"
                " WHERE key = 'H2'"
            )
        )
    with pytest.raises(DBAPIError, match="immutable"):
        async with session.begin_nested():
            await session.execute(
                text("UPDATE prospecting_hypotheses SET threshold = 1 WHERE key = 'H2'")
            )
    with pytest.raises(DBAPIError, match="cannot be deleted"):
        async with session.begin_nested():
            await session.execute(text("DELETE FROM prospecting_hypotheses WHERE key = 'H3'"))


async def test_city_is_required_unless_the_list_is_all_sao_paulo(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    await signed_in_as(api, integrations, session, StaffRole.OPERATIONS)
    job = await _upload(api, [_row("Ana Lima", "100.200-F", email="ana@exemplo.com", city="")])
    mapping = {k: v for k, v in job["suggested_mapping"].items() if k != "city"}
    r = await api.put(f"{BASE}/imports/{job['id']}/mapping", json={"mapping": mapping})
    assert (
        r.status_code == 422 and r.json()["error"]["code"] == "prospecting.import_mapping_missing"
    )
    r = await api.put(
        f"{BASE}/imports/{job['id']}/mapping",
        json={"mapping": mapping, "all_in_sao_paulo": True},
    )
    assert r.status_code == 200 and r.json()["counts"]["valid"] == 1
    assert r.json()["missing_required"] == [] and r.json()["all_in_sao_paulo"] is True
    await _run(api, job["id"])
    assert (await _prospect(session, "100200-F")).city == "São Paulo"


async def test_samples_mask_contact_values(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    await signed_in_as(api, integrations, session, StaffRole.ADMIN)
    job = await _upload(
        api, [_row("Marina Okada", "214583", email="marina@exemplo.com", phone="11 98765-4342")]
    )
    assert job["samples"]["Nome"] == "Marina Okada"
    assert job["samples"]["CRECI"] == "214583"
    assert job["samples"]["E-mail"] == "m····@…"
    assert job["samples"]["Telefone"] == "11 9····-··42"


async def test_report_lists_every_line_without_contacts(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    await signed_in_as(api, integrations, session, StaffRole.ADMIN)
    rows = [
        _row("Marina Okada", "214.583-F", email="marina@exemplo.com"),
        _row("Sem Número", "abc"),
        _row("Fora", "300.100-F", city="Campinas"),
    ]
    job = await _map(api, await _upload(api, rows))
    await _run(api, job["id"])
    await signed_in_as(api, integrations, session, StaffRole.READ_ONLY)
    r = await api.get(f"{BASE}/imports/{job['id']}/report.csv")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    lines = r.text.strip().splitlines()
    assert lines[0] == "linha;nome;creci;resultado;motivo;decisao"
    assert lines[1].startswith("2;Marina Okada;CRECI-SP 214.583-F;importada")
    assert "CRECI inválido" in lines[2] and "fora de São Paulo" in lines[3]
    assert "exemplo.com" not in r.text


async def test_failure_reason_is_a_code(
    api: AsyncClient,
    integrations: Integrations,
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sqlalchemy.exc import OperationalError  # noqa: PLC0415

    await signed_in_as(api, integrations, session, StaffRole.ADMIN)
    job = await _map(api, await _upload(api, [_row("Ana", "100.300-F", email="a@exemplo.com")]))

    async def broken(*_: Any, **__: Any) -> None:
        raise OperationalError("SELECT 1", {}, Exception("server closed the connection"))

    monkeypatch.setattr(importer, "_commit_row", broken)
    failed = (await api.post(f"{BASE}/imports/{job['id']}/run")).json()
    assert failed["status"] == "failed" and failed["error"] == "database"
