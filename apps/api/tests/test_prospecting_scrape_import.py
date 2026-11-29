"""Crawled Google Maps rows into prospects (CLAUDE.md §8.5), against a fixture in the kit's format.

The fixture (tests/fixtures/scrapes/maps_kit_sample.csv) is fictitious; CI never crawls.
"""

from __future__ import annotations

import os
import shutil
import time
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import FieldCipher
from app.core.settings import Settings
from app.core.time import utcnow
from app.domains.prospecting import scrape_import
from app.domains.prospecting.contacts import add_contact_point, contact_hash, normalize_phone
from app.domains.prospecting.models import (
    EnrichmentRecord,
    EnrichmentReview,
    Prospect,
    ProspectChannel,
    ProspectContactPoint,
    ProspectCreciStatus,
    ProspectKind,
    ProspectStatus,
    ProspectSuppression,
    ScrapeMatch,
    ScrapeRun,
    ScrapeRunStatus,
)
from app.domains.staff.models import StaffRole
from app.integrations.registry import Integrations
from app.integrations.scrapes.fake import FakeScrapeSource
from app.integrations.scrapes.maps_kit import MapsKitCsv, parse_row
from app.integrations.scrapes.port import ScrapedPlace
from tests.staff_helpers import make_client, signed_in_as, staff_settings

FIXTURE = Path(__file__).parent / "fixtures" / "scrapes" / "maps_kit_sample.csv"
SETTINGS = Settings()
CIPHER = FieldCipher.from_settings(SETTINGS)
META = scrape_import.RunMeta(operator="claude_code", query="imobiliária fictícia", area="SP")
BASE = "/v1/staff/prospecting"
MODULES = ["overview", "creci", "captures", "accounts", "team", "prospecting"]


@pytest.fixture
async def api(make_session, integrations: Integrations) -> AsyncIterator[AsyncClient]:  # type: ignore[no-untyped-def]
    async with make_client(
        make_session, integrations, staff_settings(backoffice_modules=MODULES)
    ) as client:
        yield client


@pytest.fixture
def csv_file(tmp_path: Path) -> Path:
    target = tmp_path / "maps-test.csv"
    shutil.copy(FIXTURE, target)
    return target


def _exists(path: Path) -> bool:
    return path.exists()


async def _prospect(
    session: AsyncSession, name: str, hoods: list[str], *, phone: str | None = None
) -> Prospect:
    prospect = Prospect(
        kind=ProspectKind.PJ,
        name=name,
        creci_uf="SP",
        creci_number=None,
        creci_status=ProspectCreciStatus.UNKNOWN,
        city="São Paulo",
        neighborhoods=hoods,
    )
    session.add(prospect)
    await session.flush()
    if phone:
        normalized = normalize_phone(phone)
        assert normalized
        await add_contact_point(
            session, CIPHER, prospect.id, ProspectChannel.PHONE, normalized, source="receita"
        )
    return prospect


async def _base(session: AsyncSession) -> dict[str, Prospect]:
    """Existing prospects the fixture rows should find, and one suppressed phone."""
    cedro = await _prospect(session, "Imobiliaria Cedro", ["Tatuape"], phone="(11) 3000-1003")
    acacia = await _prospect(session, "Acacia Imoveis LTDA", ["Vila Mariana"])
    palmeira = await _prospect(session, "Palmeira Negocios", ["Moema"])
    session.add(
        EnrichmentRecord(
            prospect_id=palmeira.id,
            source="receita",
            field="website",
            value="palmeiraficticia.com.br",
            confidence=0.8,
            collected_at=utcnow(),
            review_status=EnrichmentReview.AUTO,
        )
    )
    phone = normalize_phone("(11) 3000-1012")
    assert phone
    session.add(
        ProspectSuppression(
            value_hash=contact_hash(CIPHER, ProspectChannel.PHONE, phone),
            channel=None,
            reason="Pediu para sair",
            source="staff",
        )
    )
    await session.commit()
    return {"cedro": cedro, "acacia": acacia, "palmeira": palmeira}


def test_kit_csv_is_parsed() -> None:
    places = list(MapsKitCsv().read(FIXTURE))
    assert len(places) == 12
    first = places[0]
    assert first.line == 2 and first.name == "Imobiliária Ipê Fictícia"
    assert first.neighborhood == "Vila Mariana" and first.city == "São Paulo"
    assert first.review_count == 11 and first.rating == 4.6
    assert first.place_id == "ChIJFicticio0000000000000001"
    assert [p.permanently_closed for p in places].count(True) == 1
    assert parse_row(5, {"title": "  "}) is None


def test_site_rules() -> None:
    assert scrape_import.site_domain("https://www.Cedro.com.br/x") == "cedro.com.br"
    assert scrape_import.site_domain("https://instagram.com/cedro") is None
    assert scrape_import.site_domain("https://cedro.wixsite.com/site") is None
    assert scrape_import.site_is_whole_domain("https://cedro.com.br/")
    assert not scrape_import.site_is_whole_domain("https://www.remax.com.br/square")


def test_degradation_check() -> None:
    history = [{"phone": 0.95, "address": 1.0, "category": 1.0}]
    ok = {"phone": 0.9, "address": 1.0, "category": 1.0}
    assert scrape_import.degradation(ok, history, 100) is None
    reason = scrape_import.degradation({**ok, "phone": 0.5}, history, 100)
    assert reason and reason.startswith("phone")
    # the kit's DOM fallback keeps only name and link
    zero = dict.fromkeys(scrape_import.FILL_FIELDS, 0.0)
    assert scrape_import.degradation(zero, [], 50) is not None
    assert scrape_import.degradation(zero, [], 3) is None  # too few rows to judge


async def test_import_routes_each_row(session: AsyncSession, csv_file: Path) -> None:
    base = await _base(session)
    run = await scrape_import.import_file(session, CIPHER, SETTINGS, MapsKitCsv(), csv_file, META)
    assert run.status == ScrapeRunStatus.OK
    assert run.rows_read == 12
    assert run.outcomes == {
        "created": 4,  # Ipê, João (PF), the two RE/MAX pages
        "matched": 2,  # Cedro by phone, Palmeira by its own domain
        "review": 1,  # Acácia: same name, same neighborhood
        "off_category": 1,
        "outside_sp": 1,
        "duplicate_in_file": 1,
        "closed": 1,
        "suppressed": 1,
    }
    assert run.rows_skipped == 5
    assert run.file_sha256 and run.legal_basis == SETTINGS.scrape_legal_basis
    assert not _exists(csv_file) and run.file_deleted_at is not None

    joao = (
        await session.execute(select(Prospect).where(Prospect.name == "Corretor João Fictício"))
    ).scalar_one()
    assert joao.kind == ProspectKind.PF and joao.creci_number is None
    assert joao.status == ProspectStatus.NEW and joao.neighborhoods == ["Moema"]
    point = (
        await session.execute(
            select(ProspectContactPoint).where(ProspectContactPoint.prospect_id == joao.id)
        )
    ).scalar_one()
    assert point.source == f"google_maps:{run.id}" and point.masked != "(11) 99000-1002"

    facts = {
        r.field: r
        for r in (
            await session.execute(
                select(EnrichmentRecord).where(EnrichmentRecord.prospect_id == base["cedro"].id)
            )
        ).scalars()
    }
    profile = facts["google_business_profile"]
    assert profile.scrape_run_id == run.id and profile.value["found"] is True
    assert profile.value["place_id"] == "ChIJFicticio0000000000000003"
    assert "website" not in facts  # Cedro's row has no site

    # franchise pages on one domain: neither gets a website record nor matches by domain
    remax_sites = await session.scalar(
        select(func.count())
        .select_from(EnrichmentRecord)
        .join(Prospect, Prospect.id == EnrichmentRecord.prospect_id)
        .where(Prospect.name.like("RE/MAX%"), EnrichmentRecord.field == "website")
    )
    assert remax_sites == 0
    match = (await session.execute(select(ScrapeMatch))).scalar_one()
    assert match.candidate_prospect_id == base["acacia"].id
    assert match.reason == "name_neighborhood" and match.place_ciphertext
    assert b"3000-1010" not in match.place_ciphertext  # encrypted


async def test_rerun_matches_by_place_and_creates_nothing(
    session: AsyncSession, csv_file: Path, tmp_path: Path
) -> None:
    await _base(session)
    copy = tmp_path / "again.csv"
    shutil.copy(csv_file, copy)
    await scrape_import.import_file(session, CIPHER, SETTINGS, MapsKitCsv(), csv_file, META)
    before = await session.scalar(select(func.count()).select_from(Prospect))
    again = await scrape_import.import_file(session, CIPHER, SETTINGS, MapsKitCsv(), copy, META)
    assert again.rows_created == 0
    assert await session.scalar(select(func.count()).select_from(Prospect)) == before
    assert again.outcomes["matched"] == 6


async def test_degraded_run_imports_nothing_and_keeps_the_file(
    session: AsyncSession, tmp_path: Path
) -> None:
    session.add(
        ScrapeRun(
            source="google_maps",
            tool="google-maps-scraper-kit",
            operator="claude_code",
            legal_basis="x",
            status=ScrapeRunStatus.OK,
            started_at=utcnow() - timedelta(days=1),
            outcomes={},
            fill_rates={"phone": 0.95, "address": 1.0, "category": 1.0},
        )
    )
    await session.commit()
    places = [
        ScrapedPlace(
            line=i + 2,
            name=f"Imobiliária Sem Fone {i}",
            category="Imobiliária",
            phone=None,
            street="Rua X",
            neighborhood="Moema",
            city="São Paulo",
        )
        for i in range(20)
    ]
    path = tmp_path / "degraded.csv"
    path.write_text("x")
    before = await session.scalar(select(func.count()).select_from(Prospect))
    run = await scrape_import.import_file(
        session, CIPHER, SETTINGS, FakeScrapeSource(places), path, META
    )
    assert run.status == ScrapeRunStatus.DEGRADED and run.error and "phone" in run.error
    assert await session.scalar(select(func.count()).select_from(Prospect)) == before
    assert _exists(path)


async def test_wrong_file_fails(session: AsyncSession, tmp_path: Path) -> None:
    path = tmp_path / "other.csv"
    path.write_text("name,phone\nA,1\n", encoding="utf-8")
    run = await scrape_import.import_file(session, CIPHER, SETTINGS, MapsKitCsv(), path, META)
    assert run.status == ScrapeRunStatus.FAILED and run.error and "colunas ausentes" in run.error


async def test_daily_cap(session: AsyncSession, csv_file: Path) -> None:
    capped = Settings(scrape_maps_daily_cap=3)
    run = await scrape_import.import_file(session, CIPHER, capped, MapsKitCsv(), csv_file, META)
    assert run.rows_created + run.rows_matched + run.rows_review == 3
    assert run.outcomes["daily_cap"] == 5  # 8 rows passed the filters


async def test_staff_review(
    api: AsyncClient, session: AsyncSession, integrations: Integrations, csv_file: Path
) -> None:
    base = await _base(session)
    acacia_id = base["acacia"].id
    await scrape_import.import_file(session, CIPHER, SETTINGS, MapsKitCsv(), csv_file, META)
    await signed_in_as(api, integrations, session, StaffRole.READ_ONLY)
    runs = (await api.get(f"{BASE}/scrape-runs")).json()
    assert runs[0]["pending_review"] == 1 and runs[0]["source_label"] == "Google Maps (varredura)"
    matches = (await api.get(f"{BASE}/scrape-matches")).json()
    assert matches[0]["candidate_name"] == "Acacia Imoveis LTDA"
    assert matches[0]["phone_masked"] and "1010" not in matches[0]["phone_masked"][:-2]
    match_id = matches[0]["id"]
    denied = await api.post(f"{BASE}/scrape-matches/{match_id}/decision", json={"decision": "same"})
    assert denied.status_code == 403

    await signed_in_as(api, integrations, session, StaffRole.OPERATIONS)
    ok = await api.post(f"{BASE}/scrape-matches/{match_id}/decision", json={"decision": "same"})
    assert ok.status_code == 204, ok.text
    again = await api.post(f"{BASE}/scrape-matches/{match_id}/decision", json={"decision": "same"})
    assert again.status_code == 409
    session.expire_all()
    match = await session.get(ScrapeMatch, uuid.UUID(match_id))
    assert match is not None and match.place_ciphertext == b""
    assert match.prospect_id == acacia_id
    points = await session.scalar(
        select(func.count())
        .select_from(ProspectContactPoint)
        .where(ProspectContactPoint.prospect_id == acacia_id)
    )
    assert points == 1
    assert (await api.get(f"{BASE}/scrape-matches")).json() == []


async def test_review_can_create_a_new_prospect(
    session: AsyncSession, csv_file: Path, integrations: Integrations, api: AsyncClient
) -> None:
    await _base(session)
    await scrape_import.import_file(session, CIPHER, SETTINGS, MapsKitCsv(), csv_file, META)
    await signed_in_as(api, integrations, session, StaffRole.OPERATIONS)
    match_id = (await api.get(f"{BASE}/scrape-matches")).json()[0]["id"]
    response = await api.post(
        f"{BASE}/scrape-matches/{match_id}/decision", json={"decision": "different"}
    )
    assert response.status_code == 204
    created = (
        await session.execute(select(Prospect).where(Prospect.name == "Acácia Imóveis"))
    ).scalar_one()
    assert created.creci_number is None


async def test_purge_deletes_old_files(session: AsyncSession, tmp_path: Path) -> None:
    old = tmp_path / "old.csv"
    new = tmp_path / "new.csv"
    old.write_text("x")
    new.write_text("x")
    stamp = time.time() - 8 * 24 * 3600
    os.utime(old, (stamp, stamp))
    assert await scrape_import.purge_files(session, SETTINGS, tmp_path) == 1
    assert not _exists(old) and _exists(new)
