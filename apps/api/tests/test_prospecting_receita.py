"""Receita CNPJ load into prospects ("CRECI pendente") and CRECI numbers read from websites."""

from __future__ import annotations

import zipfile
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import FieldCipher
from app.core.settings import Settings
from app.domains.prospecting import creci_finder, scorer
from app.domains.prospecting.models import (
    CnpjCompany,
    EnrichmentRecord,
    Prospect,
    ProspectConsent,
    ProspectContactPoint,
    ProspectCreciStatus,
    ProspectKind,
    ProspectScore,
    ProspectStatus,
)
from app.domains.staff.models import StaffRole
from app.integrations.registry import Integrations
from app.integrations.web_pages.fake import FakeWebPages
from app.integrations.web_pages.port import WebPage
from app.jobs import creci_websites, receita_cnpj
from tests.staff_helpers import make_client, signed_in_as, staff_settings

BASE = "/v1/staff/prospecting"
CIPHER = FieldCipher.from_settings(Settings())
MODULES = ["overview", "creci", "captures", "accounts", "team", "prospecting"]


@pytest.fixture
async def api(make_session, integrations: Integrations) -> AsyncIterator[AsyncClient]:  # type: ignore[no-untyped-def]
    async with make_client(
        make_session, integrations, staff_settings(backoffice_modules=MODULES)
    ) as client:
        yield client


def _estab(  # noqa: PLR0917
    basic: str,
    trade: str,
    status: str = "02",
    cnae: str = "6821801",
    city: str = "7107",
    email: str = "",
    bairro: str = "TATUAPE",
    phone: tuple[str, str] = ("11", "26718800"),
) -> str:
    cols = [""] * 30
    cols[0], cols[1], cols[2] = basic, "0001", "91"
    cols[3], cols[4], cols[5] = "1", trade, status
    cols[10], cols[11] = "20090315", cnae
    cols[17], cols[18], cols[19], cols[20] = bairro, "03307000", "SP", city
    cols[21], cols[22] = phone
    cols[27] = email
    return ";".join(f'"{c}"' for c in cols)


def _zip(path: Path, member: str, lines: list[str]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(member, ("\n".join(lines) + "\n").encode("latin-1"))
    return path


def _files(tmp_path: Path) -> tuple[list[Path], list[Path]]:
    estab = _zip(
        tmp_path / "Estabelecimentos0.zip",
        "K3241.ESTABELE",
        [
            _estab("12345678", "IMOBILIARIA CEDRO", email="CONTATO@IMOBCEDRO.COM.BR"),
            _estab("22222222", "PAINEIRA IMOVEIS", email="paineira@gmail.com", bairro="PERDIZES"),
            _estab("33333333", "FECHADA IMOVEIS", status="08"),
            _estab("44444444", "CAMPINAS IMOVEIS", city="6291"),
            _estab("55555555", "PADARIA SAO JOAO", cnae="1091101"),
            # Three companies on one accountant's domain, plus Cedro's own: only Cedro keeps it.
            _estab("66666661", "", email="a@contabilx.com.br", phone=("", "")),
            _estab("66666662", "SEGUNDA", email="b@contabilx.com.br"),
            _estab("66666663", "TERCEIRA", email="c@contabilx.com.br"),
            _estab("66666664", "QUARTA", email="d@contabilx.com.br"),
        ],
    )
    companies = _zip(
        tmp_path / "Empresas0.zip",
        "K3241.EMPRECSV",
        [
            '"12345678";"IMOBILIARIA CEDRO LTDA";"2062";"49";"10000,00";"03";""',
            '"66666661";"MARIA DA SILVA 12345678900";"2135";"50";"0,00";"01";""',
        ],
    )
    return [estab], [companies]


def test_parsing_helpers() -> None:
    assert receita_cnpj.tidy("IMOBILIARIA DE SAO PAULO LTDA") == "Imobiliaria de Sao Paulo LTDA"
    assert receita_cnpj.tidy("********") is None
    row = next(iter(receita_cnpj._parse(_estab("1", "X").encode("latin-1"))), None)
    assert row == "1"


async def test_load_creates_pending_prospects(session: AsyncSession, tmp_path: Path) -> None:
    estab, companies = _files(tmp_path)
    stored, created = await receita_cnpj.load(session, CIPHER, estab, companies)
    assert stored == 7  # outside São Paulo and other activities are left out; closed ones stay
    assert created == 6  # active only
    closed = await session.get(CnpjCompany, "33333333000191")
    assert closed is not None and closed.registration_status == "baixada"
    cedro_company = await session.get(CnpjCompany, "12345678000191")
    assert cedro_company is not None
    assert cedro_company.legal_name == "Imobiliaria Cedro LTDA"
    assert cedro_company.email_domain == "imobcedro.com.br"
    shared = await session.get(CnpjCompany, "66666662000191")
    assert shared is not None and shared.email_domain is None  # an accountant's domain

    cedro = (
        await session.execute(select(Prospect).where(Prospect.cnpj == "12345678000191"))
    ).scalar_one()
    assert cedro.kind == ProspectKind.PJ
    assert cedro.creci_number is None and cedro.creci_status == ProspectCreciStatus.UNKNOWN
    assert cedro.name == "Imobiliaria Cedro" and cedro.neighborhoods == ["Tatuape"]
    points = (
        (
            await session.execute(
                select(ProspectContactPoint).where(ProspectContactPoint.prospect_id == cedro.id)
            )
        )
        .scalars()
        .all()
    )
    assert {p.channel.value for p in points} == {"email", "phone"}
    assert all(b"imobcedro" not in p.value_ciphertext for p in points)  # encrypted at rest
    assert CIPHER.decrypt(next(p for p in points if p.is_primary).value_ciphertext) == (
        "contato@imobcedro.com.br"
    )
    basis = (
        await session.execute(
            select(ProspectConsent).where(ProspectConsent.prospect_id == cedro.id)
        )
    ).scalar_one()
    assert basis.proof["source"] == receita_cnpj.SOURCE_LABEL
    website = (
        await session.execute(
            select(EnrichmentRecord).where(
                EnrichmentRecord.prospect_id == cedro.id, EnrichmentRecord.field == "website"
            )
        )
    ).scalar_one()
    assert website.value == "imobcedro.com.br"

    individual = (
        await session.execute(select(Prospect).where(Prospect.cnpj == "66666661000191"))
    ).scalar_one()
    assert individual.name == "Maria da Silva"  # CPF digits dropped from the legal name
    assert individual.status == ProspectStatus.NEW  # has an e-mail

    again = await receita_cnpj.load(session, CIPHER, estab, companies)
    assert again == (7, 0)  # same CNPJ: never a second prospect


async def test_pending_creci_is_scored(session: AsyncSession, tmp_path: Path) -> None:
    estab, companies = _files(tmp_path)
    await receita_cnpj.load(session, CIPHER, estab, companies)
    run = await scorer.run_scores(session, trigger="backfill")
    cedro = (
        await session.execute(select(Prospect).where(Prospect.cnpj == "12345678000191"))
    ).scalar_one()
    score = (
        await session.execute(
            select(ProspectScore).where(
                ProspectScore.run_id == run.id, ProspectScore.prospect_id == cedro.id
            )
        )
    ).scalar_one_or_none()
    assert score is not None  # gated prospects get no score row


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Imobiliária Cedro · CRECI 28.115-J · São Paulo", ["28115-J"]),
        ("CRECI/SP nº 28115 J", ["28115-J"]),
        ("Creci-SP: J-28115 e corretor responsável CRECI 214.583-F", ["28115-J", "214583-F"]),
        ("creci 012345", ["12345-F"]),
        ("CRECI-RJ 12345-J", []),  # another state's registration
        ("Sem número aqui", []),
    ],
)
def test_extract(text: str, expected: list[str]) -> None:
    assert [c.number for c in creci_finder.extract(text)] == expected


def test_best_prefers_the_company_registration() -> None:
    found = creci_finder.extract("Responsável CRECI 214.583-F · Imobiliária CRECI 28.115-J")
    chosen = creci_finder.best(found, ProspectKind.PJ)
    assert chosen is not None and chosen.number == "28115-J"


async def test_websites_job_then_staff_confirm(
    session: AsyncSession,
    tmp_path: Path,
    api: AsyncClient,
    integrations: Integrations,
) -> None:
    estab, companies = _files(tmp_path)
    await receita_cnpj.load(session, CIPHER, estab, companies)
    web = FakeWebPages()
    counts = await creci_websites.run(session, web, limit=100, concurrency=2)
    assert counts == {"looked_up": 1, "found": 1, "unreachable": 0}  # only Cedro has a site
    assert web.fetched == ["https://imobcedro.com.br/", "https://imobcedro.com.br/contato"]
    again = await creci_websites.run(session, web, limit=100, concurrency=2)
    assert again["looked_up"] == 0  # never read twice

    cedro = (
        await session.execute(select(Prospect).where(Prospect.cnpj == "12345678000191"))
    ).scalar_one()
    await signed_in_as(api, integrations, session, StaffRole.OPERATIONS)
    body = (await api.get(f"{BASE}/prospects/{cedro.id}")).json()
    assert body["creci"] is None
    candidate = next(r for r in body["enrichment"] if r["field"] == "creci_candidate")
    assert candidate["needs_review"] and candidate["value"]["number"] == "28115-J"
    assert candidate["value"]["url"] == "https://imobcedro.com.br/contato"

    await scorer.run_scores(session, trigger="backfill")
    lists = [
        {"insufficient": "true"},
        *({"quadrant": q} for q in ("close_now", "win_attention", "self_serve", "park")),
    ]
    pending_names: set[str] = set()
    confirmed_names: set[str] = set()
    for extra in lists:
        for creci, names in (("pending", pending_names), ("confirmed", confirmed_names)):
            params = {"creci": creci, "q": "Cedro", **extra}
            got = (await api.get(f"{BASE}/queue", params=params)).json()
            names.update(item["name"] for item in got["items"])
    assert "Imobiliaria Cedro" in pending_names
    assert "Imobiliaria Cedro" not in confirmed_names

    url = f"{BASE}/prospects/{cedro.id}/enrichment/{candidate['id']}/review"
    assert (await api.post(url, json={"decision": "confirmed"})).status_code == 204
    await session.refresh(cedro)
    assert cedro.creci_number == "28115-J"
    assert cedro.creci_status == ProspectCreciStatus.ACTIVE
    after = (await api.get(f"{BASE}/prospects/{cedro.id}")).json()
    assert after["creci"] == "CRECI-SP 28.115-J"


async def test_confirm_refuses_a_creci_already_in_the_base(
    session: AsyncSession,
    api: AsyncClient,
    integrations: Integrations,
) -> None:
    owner = Prospect(
        kind=ProspectKind.PJ,
        name="Cedro antiga",
        creci_uf="SP",
        creci_number="28115-J",
        creci_status=ProspectCreciStatus.ACTIVE,
        city="São Paulo",
        neighborhoods=[],
    )
    pending = Prospect(
        kind=ProspectKind.PJ,
        name="Imobiliária Cedro",
        creci_uf="SP",
        creci_number=None,
        creci_status=ProspectCreciStatus.UNKNOWN,
        city="São Paulo",
        neighborhoods=[],
    )
    session.add_all([owner, pending])
    await session.flush()
    page = WebPage("https://imobcedro.com.br/", "Imobiliária Cedro CRECI 28.115-J", [])
    rec = creci_finder.record_for(pending, [page], ["https://imobcedro.com.br/"], owner.created_at)
    session.add(rec)
    await session.commit()
    await signed_in_as(api, integrations, session, StaffRole.OPERATIONS)
    url = f"{BASE}/prospects/{pending.id}/enrichment/{rec.id}/review"
    r = await api.post(url, json={"decision": "confirmed"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "prospecting.creci_taken"
    await session.refresh(pending)
    assert pending.creci_number is None


async def test_staff_type_the_creci_after_checking_creci_sp(
    session: AsyncSession,
    api: AsyncClient,
    integrations: Integrations,
) -> None:
    pending = Prospect(
        kind=ProspectKind.PJ,
        name="Paineira Imóveis",
        creci_uf="SP",
        creci_number=None,
        creci_status=ProspectCreciStatus.UNKNOWN,
        city="São Paulo",
        neighborhoods=[],
    )
    session.add(pending)
    await session.commit()
    await signed_in_as(api, integrations, session, StaffRole.OPERATIONS)
    url = f"{BASE}/prospects/{pending.id}/enrichment"
    source = "Consulta CRECI-SP (manual)"
    bad = await api.post(
        url, json={"field": "creci_number", "value": "CRECI-RJ 1234-J", "source_label": source}
    )
    assert bad.status_code == 422
    r = await api.post(
        url, json={"field": "creci_number", "value": "31.207-J", "source_label": source}
    )
    assert r.status_code == 201
    await session.refresh(pending)
    assert pending.creci_number == "31207-J"
    assert pending.creci_status == ProspectCreciStatus.ACTIVE
