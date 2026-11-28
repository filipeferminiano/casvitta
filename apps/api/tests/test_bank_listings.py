"""Bank listings (Caixa): parsers, the polite HTTP adapter, the daily sync and the endpoints.

Uses the fictitious fixture of the fake adapter and the demo market seed (no real data).
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from decimal import Decimal

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings import Settings, get_settings
from app.domains.bank_listings.models import (
    BankListing,
    BankListingEvent,
    BankListingEventKind,
    BankListingStatus,
    BankListSnapshot,
    EstimateConfidence,
    MatchLevel,
)
from app.domains.prospecting.models import JobRun, JobRunStatus
from app.integrations.base import IntegrationNotConfigured
from app.integrations.caixa.fake import FIXTURES, FakeCaixa
from app.integrations.caixa.http import HttpCaixa, parse_robots
from app.integrations.caixa.parse import (
    BankPropertyType,
    CaixaFormatError,
    SaleModality,
    looks_personal,
    parse_detail,
    parse_list,
)
from app.integrations.caixa.port import BASE_URL, LIST_URL, CaixaBlocked
from app.integrations.registry import Integrations, build_caixa
from app.jobs.caixa import daily
from app.scripts.seed_market_demo import seed_demo
from tests.staff_helpers import make_client, staff_settings

LIST = (FIXTURES / "lista_demonstrativa.csv").read_bytes()
NOW = datetime(2026, 11, 27, 10, 0, tzinfo=UTC)
LATER = datetime(2026, 11, 28, 10, 0, tzinfo=UTC)
ADMIN = {"X-Admin-Token": "script-secret"}
LIST_API = "/v1/public/bank-listings"
SP = {"state": "SP", "city": "sao-paulo"}


def edited_list(edit: dict[str, tuple[str, str]], drop: set[str] = frozenset()) -> bytes:  # type: ignore[assignment]
    """The fixture with prices/modalities replaced per id and some ids removed."""
    out = []
    for raw in LIST.decode("latin-1").split("\r\n"):
        ext_id = raw.split(";")[0].strip()
        if ext_id in drop:
            continue
        old, new = edit.get(ext_id, ("", ""))
        out.append(raw.replace(old, new) if old else raw)
    return "\r\n".join(out).encode("latin-1")


# --- parsers -------------------------------------------------------------------------------


def test_parse_list_reads_the_layout_and_area_basis() -> None:
    parsed = parse_list(LIST)
    assert parsed.generated_on is not None and parsed.generated_on.isoformat() == "2026-11-26"
    assert len(parsed.rows) == 7 and parsed.skipped_lines == 0 and parsed.pii_lines == 0
    first = parsed.rows[0]
    assert first.external_id == "9000000000001"
    assert first.price_cents == 45_000_000 and first.appraisal_cents == 70_000_000
    assert first.modality == SaleModality.DIRECT_ONLINE
    assert first.street_raw == "AVENIDA DOS IPES FICTICIOS" and first.street_number == 45
    # apartments are valued on "área total" (ITBI's built area includes common areas)
    assert first.area_for_valuation_m2 == Decimal("68.00")
    land = parsed.rows[4]
    assert land.property_type == BankPropertyType.LAND and land.street_number is None
    assert land.area_total_m2 is None  # "0.00" means not informed


def test_parse_list_flags_suspect_area_and_rejects_a_new_layout() -> None:
    suspect = edited_list({"9000000000001": ("68.00 de área total", "939.97 de área total")})
    row = parse_list(suspect).rows[0]
    assert row.area_suspect and row.area_for_valuation_m2 is None
    with pytest.raises(CaixaFormatError):
        parse_list(LIST.replace("Modalidade de venda".encode("latin-1"), b"Modalidade"))


def test_rows_with_personal_data_are_detected() -> None:
    with_cpf = edited_list(
        {"9000000000004": ("RUA SEM CADASTRO FICTICIA", "RUA X CPF 123.456.789-09")}
    )
    rows = {r.external_id: r for r in parse_list(with_cpf).rows}
    assert looks_personal(rows["9000000000004"])
    assert not looks_personal(rows["9000000000001"])


def test_parse_detail_auction_page() -> None:
    raw = (FIXTURES / "detalhe_9000000000002.html").read_text(encoding="utf-8")
    detail = parse_detail(raw, BASE_URL)
    assert (detail.min_price_1st_cents, detail.min_price_2nd_cents) == (82_000_000, 61_000_000)
    assert [e.label for e in detail.events] == ["1º Leilão", "2º Leilão"]
    assert detail.events[0].starts_at.isoformat() == "2026-12-15T10:00:00-03:00"
    assert detail.edital_url == f"{BASE_URL}/editais/EL00000000DEMO.PDF"
    assert detail.payment_informed and detail.cash_only and not detail.accepts_fgts
    assert detail.photo_count == 2 and detail.cep == "04101002"
    assert "LEILOEIRO" not in repr(detail).upper()  # the auctioneer's name is never read


# --- HTTP adapter --------------------------------------------------------------------------


def _transport(routes: dict[str, httpx.Response], log: list[str]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        log.append(str(request.url))
        return routes.get(str(request.url), httpx.Response(404))

    return httpx.MockTransport(handler)


def _caixa(routes: dict[str, httpx.Response], log: list[str], interval: float = 0.0) -> HttpCaixa:
    return HttpCaixa(interval, client=httpx.AsyncClient(transport=_transport(routes, log)))


def test_robots_blank_line_after_user_agent_still_disallows() -> None:
    robots = parse_robots("User-agent: *\r\n\r\nDisallow: /_layouts/\r\n")
    assert not robots.can_fetch("CasvittaBot", "https://www.caixa.gov.br/_layouts/x")
    assert robots.can_fetch("CasvittaBot", "https://www.caixa.gov.br/voce/")


async def test_http_downloads_the_list_without_robots_file() -> None:
    log: list[str] = []
    routes = {LIST_URL: httpx.Response(200, content=LIST, headers={"last-modified": "x"})}
    raw = await _caixa(routes, log).sale_list()
    assert raw.data == LIST and raw.last_modified == "x"
    assert log == [f"{BASE_URL}/robots.txt", LIST_URL]  # robots.txt first (404: no rules)


async def test_http_stops_on_robots_disallow_and_on_blocks() -> None:
    log: list[str] = []
    robots = httpx.Response(200, text="User-agent: *\nDisallow: /listaweb/\n")
    with pytest.raises(CaixaBlocked):
        await _caixa({f"{BASE_URL}/robots.txt": robots}, log).sale_list()
    assert LIST_URL not in log
    for blocked in (
        httpx.Response(403),
        httpx.Response(429),
        httpx.Response(
            200, text="<html>Radware Captcha</html>", headers={"content-type": "text/html"}
        ),
    ):
        with pytest.raises(CaixaBlocked):
            await _caixa({LIST_URL: blocked}, []).sale_list()


async def test_http_follows_the_cookie_redirect_and_waits_between_requests() -> None:
    url = f"{BASE_URL}/sistema/detalhe-imovel.asp?hdnimovel=9000000000001"
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        calls["n"] += 1
        if "security=true" not in request.headers.get("cookie", ""):
            return httpx.Response(
                302, headers={"location": url, "set-cookie": "security=true; path=/"}
            )
        return httpx.Response(200, text="<html>ok</html>", headers={"content-type": "text/html"})

    caixa = HttpCaixa(0.05, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    start = time.monotonic()
    assert await caixa.detail_page("9000000000001") == "<html>ok</html>"
    assert calls["n"] == 2
    assert time.monotonic() - start >= 0.1  # robots + 2 hops, 0,05 s apart


def test_production_never_loads_the_fixture() -> None:
    assert isinstance(build_caixa(Settings()), FakeCaixa)
    assert isinstance(build_caixa(Settings(caixa_http_enabled=True)), HttpCaixa)
    with pytest.raises(IntegrationNotConfigured):
        build_caixa(
            Settings.model_construct(**{**Settings().model_dump(), "app_env": "production"})
        )


def test_request_interval_cannot_be_lowered_below_two_seconds() -> None:
    with pytest.raises(ValueError, match="greater than or equal to 2"):
        Settings(caixa_request_interval_seconds=1)


# --- daily sync ----------------------------------------------------------------------------


@pytest.fixture
async def demo(session: AsyncSession) -> None:
    await seed_demo(session)


async def _listings(session: AsyncSession) -> dict[str, BankListing]:
    rows = await session.scalars(select(BankListing).execution_options(populate_existing=True))
    return {x.external_id: x for x in rows}


@pytest.mark.usefixtures("demo")
async def test_daily_applies_locates_reads_details_and_values(session: AsyncSession) -> None:
    source = FakeCaixa()
    report = await daily(session, get_settings(), source, now=NOW)
    assert report["list"]["listed"] == 7 and report["list"]["applied"]
    listings = await _listings(session)
    assert all(x.is_demo for x in listings.values())  # fixture data is flagged (rule 7)

    vila = listings["9000000000001"]
    assert vila.match_level == MatchLevel.BUILDING and vila.building_id is not None
    assert vila.estimate_confidence is not None and vila.estimate_center_cents
    assert vila.estimate_low_cents <= vila.estimate_center_cents <= vila.estimate_high_cents  # type: ignore[operator]
    assert vila.accepts_fgts is True and vila.cash_only is False

    auction = listings["9000000000002"]
    assert auction.min_price_2nd_cents == 61_000_000 and len(auction.events) == 2

    assert listings["9000000000004"].match_level == MatchLevel.UNMATCHED
    land = listings["9000000000005"]
    assert land.match_level != MatchLevel.NOT_COVERED and land.estimate_center_cents is None
    assert listings["9000000000007"].match_level == MatchLevel.NOT_COVERED  # RJ: no market data
    # a listing without a detail page keeps "Não informado"
    assert listings["9000000000004"].accepts_fgts is None
    # covered cities and auctions are read first
    assert source.detail_calls[0] == "9000000000002"
    job = await session.scalar(select(JobRun).where(JobRun.name == "caixa_daily"))
    assert job is not None and job.status == JobRunStatus.SUCCEEDED


@pytest.mark.usefixtures("demo")
async def test_next_day_records_changes_and_delistings(session: AsyncSession) -> None:
    await daily(session, get_settings(), FakeCaixa(), now=NOW)
    next_day = edited_list(
        {
            "9000000000001": ("450.000,00", "430.000,00"),
            "9000000000003": ("Licitação Aberta", "Venda Direta Online"),
        },
        drop={"9000000000006"},
    )
    report = await daily(session, get_settings(), FakeCaixa(list_data=next_day), now=LATER)
    assert report["list"]["rows"] == 6
    assert (report["list"]["price_changed"], report["list"]["modality_changed"]) == (1, 1)
    assert report["list"]["delisted"] == 1
    listings = await _listings(session)
    assert listings["9000000000001"].list_price_cents == 43_000_000
    assert listings["9000000000006"].status == BankListingStatus.DELISTED
    kinds = {
        (e.kind, e.payload.get("before"), e.payload.get("after"))
        for e in await session.scalars(
            select(BankListingEvent).where(BankListingEvent.kind != BankListingEventKind.LISTED)
        )
    }
    assert (BankListingEventKind.PRICE_CHANGED, 45_000_000, 43_000_000) in kinds
    assert (BankListingEventKind.MODALITY_CHANGED, "open_bid", "direct_online") in kinds
    assert (BankListingEventKind.DELISTED, None, None) in kinds

    back = await daily(session, get_settings(), FakeCaixa(), now=LATER.replace(day=29))
    assert back["list"]["relisted"] == 1


@pytest.mark.usefixtures("demo")
async def test_a_list_that_shrinks_too_much_is_not_applied(session: AsyncSession) -> None:
    await daily(session, get_settings(), FakeCaixa(), now=NOW)
    keep_one = edited_list({}, drop={f"900000000000{i}" for i in range(2, 8)})
    with_one = await daily(session, get_settings(), FakeCaixa(list_data=keep_one), now=LATER)
    assert not with_one["list"]["applied"] and with_one["list"]["reason"] == "count_jump"
    listings = await _listings(session)
    assert all(x.status == BankListingStatus.ACTIVE for x in listings.values())
    snapshot = await session.scalar(
        select(BankListSnapshot).order_by(BankListSnapshot.created_at.desc())
    )
    assert snapshot is not None and not snapshot.applied
    runs = list(await session.scalars(select(JobRun).order_by(JobRun.started_at)))
    assert runs[-1].status == JobRunStatus.FAILED and runs[-1].error == "count_jump"


async def test_a_block_stops_the_run_and_keeps_the_list(session: AsyncSession) -> None:
    class Blocking(FakeCaixa):
        async def detail_page(self, external_id: str) -> str | None:
            raise CaixaBlocked("HTTP 403")

    with pytest.raises(CaixaBlocked):
        await daily(session, get_settings(), Blocking(), now=NOW)
    assert len(await _listings(session)) == 7
    job = await session.scalar(select(JobRun).where(JobRun.name == "caixa_daily"))
    assert (
        job is not None
        and job.status == JobRunStatus.FAILED
        and "CaixaBlocked" in (job.error or "")
    )


# --- endpoints -----------------------------------------------------------------------------


@pytest.mark.usefixtures("demo")
async def test_public_endpoints_are_off_by_default(
    client: AsyncClient, session: AsyncSession
) -> None:
    await daily(session, get_settings(), FakeCaixa(), now=NOW)
    assert (await client.get(LIST_API, params=SP)).status_code == 404
    assert (await client.get("/v1/public/bank-listings/caixa/9000000000001")).status_code == 404


@pytest.mark.usefixtures("demo")
async def test_public_endpoints_gate_estimates(
    make_session,
    integrations: Integrations,
    session: AsyncSession,  # type: ignore[no-untyped-def]
) -> None:
    await daily(session, get_settings(), FakeCaixa(), now=NOW)
    async with make_client(
        make_session, integrations, staff_settings(bank_listings_public=True)
    ) as api:
        page = (await api.get(LIST_API, params=SP)).json()
        ids = {item["external_id"] for item in page["items"]}
        assert "9000000000007" not in ids and "9000000000001" in ids  # only the city's listings
        assert (await api.get(LIST_API, params={**SP, "neighborhood": "nada"})).status_code == 404

        detail = (await api.get("/v1/public/bank-listings/caixa/9000000000001")).json()
        assert detail["occupancy"] is None and detail["is_demo"] is True
        assert detail["history"] == [
            {"on": "2026-11-27", "kind": "listed", "before": None, "after": 45_000_000}
        ]
        assert detail["market_source"]["window_end"] == "2026-08-31"
        assert detail["estimate"]["area_band"] == "50-80"
        assert detail["estimate"]["confidence"] == "alta"
        assert detail["estimate"]["low_cents"] > 45_000_000
        assert detail["price_vs_estimate"] == "below_range"

        auction = (await api.get("/v1/public/bank-listings/caixa/9000000000002")).json()
        assert auction["list_price_cents"] == 82_000_000
        assert auction["compared_price_cents"] == 61_000_000  # 2nd-auction minimum

        listing = (await _listings(session))["9000000000001"]
        listing.estimate_confidence = EstimateConfidence.LOW
        listing.estimate_center_cents = listing.estimate_low_cents = listing.estimate_high_cents = 1
        await session.commit()
        low = (await api.get("/v1/public/bank-listings/caixa/9000000000001")).json()
        assert low["estimate"] is None and low["price_vs_estimate"] is None  # baixa: never public


@pytest.mark.usefixtures("demo")
async def test_staff_endpoints(
    make_session,
    integrations: Integrations,
    session: AsyncSession,  # type: ignore[no-untyped-def]
) -> None:
    await daily(session, get_settings(), FakeCaixa(), now=NOW)
    async with make_client(make_session, integrations, staff_settings()) as api:
        assert (await api.get("/v1/staff/bank-listings/summary")).status_code == 401
        summary = (await api.get("/v1/staff/bank-listings/summary", headers=ADMIN)).json()
        assert summary["active"] == 7 and summary["runs"][0]["status"] == "succeeded"
        assert summary["public_enabled"] is False
        assert summary["snapshots"][0]["rows"] == 7
        rows = (
            await api.get("/v1/staff/bank-listings", params={"state": "rj"}, headers=ADMIN)
        ).json()
        assert rows["total"] == 1 and rows["items"][0]["match_level"] == "not_covered"


@pytest.mark.usefixtures("demo")
async def test_public_list_filters_counts_and_uncovered_cities(
    make_session,  # type: ignore[no-untyped-def]
    integrations: Integrations,
    session: AsyncSession,
) -> None:
    await daily(session, get_settings(), FakeCaixa(), now=NOW)
    async with make_client(
        make_session, integrations, staff_settings(bank_listings_public=True)
    ) as api:
        page = (await api.get(LIST_API, params=SP)).json()
        assert page["total"] == 5 and page["estimates_available"] is True
        assert page["list_generated_on"] == "2026-11-26"
        counts = {c["key"]: c["count"] for c in page["modality_counts"]}
        assert counts == {"direct_online": 2, "open_bid": 2, "auction_sfi": 1}

        only_bids = (await api.get(LIST_API, params={**SP, "modality": "open_bid"})).json()
        assert only_bids["total"] == 2
        assert only_bids["modality_counts"] == page["modality_counts"]  # chips keep numbers

        below = (await api.get(LIST_API, params={**SP, "below_range": "true"})).json()
        assert {i["external_id"] for i in below["items"]} == {
            "9000000000001",
            "9000000000002",
            "9000000000003",
        }
        fgts = (await api.get(LIST_API, params={**SP, "fgts": "true"})).json()
        assert [i["external_id"] for i in fgts["items"]] == ["9000000000001"]
        cheap = (await api.get(LIST_API, params={**SP, "max_price_cents": 30_000_000})).json()
        assert {i["external_id"] for i in cheap["items"]} == {"9000000000004", "9000000000005"}
        by_date = (await api.get(LIST_API, params={**SP, "sort": "date"})).json()
        assert by_date["items"][0]["external_id"] == "9000000000003"  # licitação 10/12

        reasons = {i["external_id"]: i["no_estimate_reason"] for i in page["items"]}
        assert reasons["9000000000001"] is None
        assert reasons["9000000000004"] == "unmatched"
        assert reasons["9000000000005"] == "kind_not_valued"
        auction = next(i for i in page["items"] if i["external_id"] == "9000000000002")
        assert auction["next_event"]["label"] == "1º Leilão"

        ribeirao = (
            await api.get(LIST_API, params={"state": "SP", "city": "ribeirao-preto"})
        ).json()
        assert ribeirao["total"] == 1 and ribeirao["estimates_available"] is False
        assert ribeirao["items"][0]["no_estimate_reason"] == "not_covered"
        empty = (await api.get(LIST_API, params={"state": "SP", "city": "nada"})).json()
        assert empty["total"] == 0

        cities = (await api.get(f"{LIST_API}/cities")).json()
        assert {(c["slug"], c["count"], c["estimates_available"]) for c in cities} == {
            ("sao-paulo", 5, True),
            ("ribeirao-preto", 1, False),
            ("rio-de-janeiro", 1, False),
        }
