"""Casvitta Viagens TR-B: verification, search ranking, peak dates, medians, the stay page and
booking requests in WhatsApp-request mode."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.settings import get_settings
from app.core.tenancy import cross_tenant
from app.core.time import today_local
from app.domains.conversations.models import Conversation, Message
from app.domains.leads.models import Lead
from app.domains.travel import requests, service, stays
from app.domains.travel.demo import seed_travel_demo
from app.domains.travel.models import (
    BlockSource,
    BookingRequest,
    CheckStatus,
    Host,
    HostKind,
    Stay,
    StayCalendarBlock,
)
from app.domains.travel.schemas import StayRequestIn
from app.integrations.registry import Integrations
from app.integrations.whatsapp.fake import FakeWhatsApp
from tests.staff_helpers import make_client, staff_settings

TODAY = date(2026, 11, 28)
NOW = datetime(2026, 11, 28, 15, 0, tzinfo=UTC)
KW: dict[str, Any] = {"today": TODAY, "now": NOW, "include_demo": True}


@pytest.fixture
async def demo(session: AsyncSession) -> None:
    await seed_travel_demo(session)


async def _destination(session: AsyncSession, state: str, slug: str):  # type: ignore[no-untyped-def]
    destination = await stays.destination_by_key(session, state, slug)
    assert destination is not None
    return destination


async def _search(session: AsyncSession, slug: str = "gramado", state: str = "RS", **kwargs: Any):  # type: ignore[no-untyped-def]
    args: dict[str, Any] = {"checkin": None, "checkout": None, "guests": 2}
    args["filters"] = kwargs.pop("filters", stays.SearchFilters())
    args.update(kwargs)
    return await stays.search(
        session, get_settings(), await _destination(session, state, slug), **args, **KW
    )


def _request(**overrides: Any) -> StayRequestIn:
    data: dict[str, Any] = {
        "name": "Júlia P.",
        "phone": "(11) 92740-8912",
        "checkin": date(2027, 2, 15),
        "checkout": date(2027, 2, 19),
        "adults": 2,
        "children": 1,
        "consent_whatsapp": True,
        "consent_text": (
            "Aceito que o anfitrião e a Casvitta me chamem no WhatsApp sobre este pedido."
        ),
        "page_url": "/viajar/hospedagem/CV-U124",
    }
    data.update(overrides)
    return StayRequestIn(**data)


# --- Verification -------------------------------------------------------------------------------


@pytest.mark.usefixtures("demo")
async def test_unverified_hosts_are_never_in_search(session: AsyncSession) -> None:
    results = await _search(session)
    codes = [item.code for item in results.items]
    assert len(codes) == 12 and "CV-G190" not in codes  # Paulo R. is waiting for verification
    assert results.verified_count == results.results_count == 12


@pytest.mark.usefixtures("demo")
async def test_an_inn_without_a_valid_cadastur_drops_out(session: AsyncSession) -> None:
    with cross_tenant(session):
        inn = await session.scalar(select(Host).where(Host.kind == HostKind.INN_HOTEL))
        assert inn is not None
        inn.cadastur_expires_on = TODAY - timedelta(days=1)
        await session.flush()
    codes = {item.code for item in (await _search(session)).items}
    assert not codes & {"CV-G102", "CV-G107", "CV-G112"}
    with cross_tenant(session):
        inn.cadastur_expires_on = None
        inn.cadastur_status = CheckStatus.INVALID
        await session.flush()
    assert not {item.code for item in (await _search(session)).items} & {"CV-G102"}


@pytest.mark.usefixtures("demo")
async def test_badges_follow_the_host_kind(session: AsyncSession) -> None:
    results = await _search(session)
    by_code = {item.code: item for item in results.items}
    assert by_code["CV-G101"].host.source_kind == "verified_host"
    assert by_code["CV-G101"].host.creci == "CRECI-RS 99.001-F"
    assert by_code["CV-G102"].host.source_kind == "inn_cadastur"
    assert by_code["CV-G103"].host.source_kind == "owner"
    assert by_code["CV-G104"].host.source_kind == "manager"
    # CRECI only for broker hosts (rule 1).
    assert all(item.host.creci is None for item in results.items if item.host.kind != "broker")
    assert all(not item.sponsored for item in results.items)


# --- Search -------------------------------------------------------------------------------------


@pytest.mark.usefixtures("demo")
async def test_dates_rank_free_stays_by_total_price(session: AsyncSession) -> None:
    results = await _search(session, checkin=date(2027, 7, 16), checkout=date(2027, 7, 20))
    codes = [item.code for item in results.items]
    assert "CV-G101" not in codes  # 16–18/07 taken (iCal)
    assert "CV-G106" not in codes  # the whole of July taken
    totals = [item.quote.total_cents for item in results.items if item.quote]
    assert len(totals) == len(codes) and totals == sorted(totals)
    assert results.indexable is False  # dates: noindex, canonical to the destination
    first = results.items[0]
    assert first.quote is not None and first.quote.nights == 4


@pytest.mark.usefixtures("demo")
async def test_filters(session: AsyncSession) -> None:
    pets = await _search(session, filters=stays.SearchFilters(pets=True))
    assert pets.items and all(item.accepts_pets for item in pets.items)
    fireplace = await _search(
        session, filters=stays.SearchFilters(amenities=frozenset({"fireplace"}))
    )
    assert fireplace.items and all("fireplace" in item.amenities for item in fireplace.items)
    houses = await _search(session, filters=stays.SearchFilters(house_or_chalet=True))
    assert {item.kind for item in houses.items} <= {"house", "chalet"}
    inns = await _search(
        session, filters=stays.SearchFilters(host_kinds=frozenset({HostKind.INN_HOTEL}))
    )
    assert {item.host.kind for item in inns.items} == {"inn_hotel"}
    cheap = await _search(
        session,
        checkin=date(2027, 3, 9),
        checkout=date(2027, 3, 11),
        filters=stays.SearchFilters(max_total_cents=100_000),
    )
    assert cheap.items and all(i.quote and i.quote.total_cents <= 100_000 for i in cheap.items)
    assert cheap.filters == ["max_total"]
    groups = await _search(session, guests=7)
    assert {item.code for item in groups.items} == {"CV-G104"}


@pytest.mark.usefixtures("demo")
async def test_zero_results_suggest_nearby_dates(session: AsyncSession) -> None:
    # Only CV-G104 hosts 8, and its July is free: block it to empty the search.
    with cross_tenant(session):
        stay = await session.scalar(select(Stay).where(Stay.code == "CV-G104"))
        assert stay is not None
        session.add(
            StayCalendarBlock(
                workspace_id=stay.workspace_id,
                stay_id=stay.id,
                starts_on=date(2027, 7, 10),
                ends_on=date(2027, 7, 20),
                source=BlockSource.OWNER,
            )
        )
        await session.flush()
    results = await _search(
        session, checkin=date(2027, 7, 14), checkout=date(2027, 7, 17), guests=8
    )
    assert results.results_count == 0
    assert results.alternatives
    for alt in results.alternatives:
        assert alt.checkout <= date(2027, 7, 10) or alt.checkin >= date(2027, 7, 20)
        assert alt.available_count == 1 and (alt.checkout - alt.checkin).days == 3


# --- Peak dates ---------------------------------------------------------------------------------


@pytest.mark.usefixtures("demo")
async def test_reveillon_states(session: AsyncSession) -> None:
    destination = await _destination(session, "SP", "ubatuba")
    peak = await stays.upcoming_peak(session, "reveillon", TODAY)
    assert peak is not None
    page = await stays.peak_page(session, get_settings(), destination, peak, guests=2, **KW)
    states = {item.card.code: (item.availability, item.free_from) for item in page.items}
    # Taken for the whole window: free again from the check-out day.
    assert states["CV-U161"] == ("free_from", date(2027, 1, 2))
    assert states["CV-U152"] == ("free_from", date(2027, 1, 6))
    assert states["CV-U140"][0] == "last_dates"  # 24–27/12 taken right before
    assert states["CV-U131"][0] == "available"
    # Held by an accepted request (VP-DEMO02, 30/12–03/01).
    assert states["CV-U101"] == ("free_from", date(2027, 1, 3))
    order = [item.availability for item in page.items]
    assert order == sorted(order, key=["available", "last_dates", "free_from"].index)
    u124 = next(item for item in page.items if item.card.code == "CV-U124")
    assert (u124.package_cents, u124.package_nights) == (690_000, 6)
    assert page.available_count == sum(1 for s, _ in states.values() if s != "free_from")
    assert page.indexable  # at least TRAVEL_INDEX_PEAK_MIN_STAYS free


# --- Destination page and medians ---------------------------------------------------------------


@pytest.mark.usefixtures("demo")
async def test_destination_medians_need_enough_stays(session: AsyncSession) -> None:
    settings = get_settings()
    gramado = await stays.destination_page(
        session, settings, await _destination(session, "RS", "gramado"), **KW
    )
    assert gramado.stays_count == 12
    assert gramado.nightly_median_cents is not None and gramado.nightly_median_cents % 1_000 == 0
    assert len(gramado.months) == 12 and all(m.n == 12 for m in gramado.months)
    assert len(gramado.busiest_months) == 2
    assert gramado.indexable
    assert [r.slug for r in gramado.regions] == ["centro", "planalto", "bavaria", "lago-negro"]
    # Four stays per region at most: below the threshold, no region median.
    assert all(r.nightly_median_cents is None for r in gramado.regions)
    assert len(gramado.stays) == 3 and gramado.access is not None

    floripa = await stays.destination_page(
        session, settings, await _destination(session, "SC", "florianopolis"), **KW
    )
    assert floripa.stays_count == 4
    assert floripa.nightly_median_cents is None and floripa.busiest_months == []
    assert all(m.nightly_median_cents is None for m in floripa.months)
    assert not floripa.indexable

    # Without the demo, the demo content and stays never show.
    hidden = await stays.destination_page(
        session,
        settings,
        await _destination(session, "RS", "gramado"),
        today=TODAY,
        now=NOW,
        include_demo=False,
    )
    assert hidden.stays_count == 0 and hidden.access is None and hidden.regions == []


@pytest.mark.usefixtures("demo")
async def test_home_counts_stays(session: AsyncSession) -> None:
    home = await service.home(session, get_settings(), TODAY, include_demo=True, now=NOW)
    assert [(c.slug, c.stays_count) for c in home.trending] == [
        ("gramado", 12),
        ("ubatuba", 11),
        ("florianopolis", 4),
        ("porto-de-galinhas", 3),
    ]
    assert home.trending[0].nightly_median_cents is not None
    assert home.trending[2].nightly_median_cents is None
    reveillon = home.peak_dates[0]
    assert reveillon.key == "reveillon" and reveillon.free_stays_count is not None


# --- Stay page ----------------------------------------------------------------------------------


@pytest.mark.usefixtures("demo")
async def test_stay_page_quotes_the_board_example(session: AsyncSession) -> None:
    detail = await stays.stay_detail(
        session, "cv-u124", checkin=date(2026, 12, 27), checkout=date(2027, 1, 2), guests=6, **KW
    )
    assert detail is not None
    quote = detail.card.quote
    assert quote is not None
    assert [(line.name, line.amount_cents) for line in quote.lines] == [("Réveillon", 690_000)]
    assert quote.total_cents == 715_000 and quote.deposit_cents == 100_000
    assert detail.requests_open and detail.indexable
    assert detail.condo_statement == "allows" and detail.condo_statement_on == date(2025, 3, 1)
    assert detail.checkin_time == "14h" and detail.quiet_from == "22h"
    assert [p.kind for p in detail.rate_periods] == [
        "base",
        "weekdays",
        "season",
        "package",
        "package",
    ]
    assert detail.blocked[0].starts_on == date(2026, 12, 12)
    assert detail.tourism_tax_cents is None  # "Não informado"


@pytest.mark.usefixtures("demo")
async def test_stay_page_problems(session: AsyncSession) -> None:
    async def problem(checkin: date, checkout: date, guests: int = 2) -> str | None:
        detail = await stays.stay_detail(
            session, "CV-U124", checkin=checkin, checkout=checkout, guests=guests, **KW
        )
        assert detail is not None
        return detail.quote_problem.code if detail.quote_problem else None

    assert await problem(date(2026, 12, 29), date(2027, 1, 4)) == "package_partial"
    assert await problem(date(2027, 1, 4), date(2027, 1, 8)) == "dates_taken"
    assert await problem(date(2027, 2, 15), date(2027, 2, 16)) == "min_nights"
    assert await problem(date(2027, 2, 15), date(2027, 2, 19), guests=9) == "too_many_guests"

    pending = await stays.stay_detail(
        session, "CV-G190", checkin=None, checkout=None, guests=2, **KW
    )
    assert pending is not None
    assert not pending.requests_open and not pending.indexable
    assert pending.card.host.verified is False


# --- Requests -----------------------------------------------------------------------------------


@pytest.mark.usefixtures("demo")
async def test_request_reaches_the_host_through_the_contact_flow(session: AsyncSession) -> None:
    whatsapp = FakeWhatsApp()
    out = await requests.submit(session, "CV-U124", _request(), whatsapp=whatsapp, **KW)
    assert out.code.startswith("VP-") and out.guests == 3
    assert out.total_cents == 4 * 78_000 + 25_000  # high season, cleaning fee
    assert out.whatsapp_url.startswith("https://wa.me/5512900000102?text=")
    assert "CV-U124" in out.whatsapp_url and out.code in out.whatsapp_url

    host_msg, guest_msg = whatsapp.outbox
    assert host_msg.to_e164 == "+5512900000102"
    assert host_msg.template and host_msg.template.name == "travel_request_new_host"
    assert guest_msg.to_e164 == "+5511927408912"
    assert guest_msg.template and guest_msg.template.name == "travel_request_received"
    # Reminders and requests never carry the guest's name.
    assert "Júlia" not in str(host_msg.template.parameters)

    request = await session.scalar(select(BookingRequest).where(BookingRequest.code == out.code))
    assert request is not None and request.status == "new" and request.is_demo
    stay = await session.scalar(select(Stay).where(Stay.id == request.stay_id))
    assert stay is not None and request.workspace_id == stay.workspace_id
    lead = await session.scalar(select(Lead).where(Lead.id == request.lead_id))
    assert lead is not None and lead.source == "travel_request"
    conversation = await session.scalar(
        select(Conversation).where(Conversation.id == request.conversation_id)
    )
    assert conversation is not None
    message = await session.scalar(
        select(Message).where(Message.conversation_id == conversation.id)
    )
    assert message is not None and out.code in message.body

    summary = await requests.summary(session, out.code.lower(), **KW)
    assert summary is not None and summary.stay.code == "CV-U124"
    assert "Júlia" not in summary.model_dump_json()


@pytest.mark.usefixtures("demo")
async def test_requests_are_refused_when_they_cannot_be_honoured(session: AsyncSession) -> None:
    whatsapp = FakeWhatsApp()
    with pytest.raises(AppError) as unverified:
        await requests.submit(session, "CV-G190", _request(), whatsapp=whatsapp, **KW)
    assert unverified.value.status_code == 403
    with pytest.raises(AppError) as taken:
        await requests.submit(
            session,
            "CV-U124",
            _request(checkin=date(2027, 1, 4), checkout=date(2027, 1, 8)),
            whatsapp=whatsapp,
            **KW,
        )
    assert taken.value.code == "travel.dates_taken" and taken.value.status_code == 409
    with pytest.raises(AppError) as partial:
        await requests.submit(
            session,
            "CV-U124",
            _request(checkin=date(2026, 12, 29), checkout=date(2027, 1, 4)),
            whatsapp=whatsapp,
            **KW,
        )
    assert partial.value.code == "travel.dates_invalid"
    assert whatsapp.outbox == []
    with pytest.raises(ValueError, match="consent"):
        _request(consent_whatsapp=False)


# --- API ----------------------------------------------------------------------------------------


async def test_api(
    make_session,  # type: ignore[no-untyped-def]
    integrations: Integrations,
    session: AsyncSession,
) -> None:
    await seed_travel_demo(session)
    await session.commit()
    async with make_client(make_session, integrations, staff_settings()) as api:
        assert (await api.get("/v1/public/travel/destinations/rs/gramado")).status_code == 404

    on = staff_settings(travel_public=True, travel_include_demo=True)
    async with make_client(make_session, integrations, on) as api:
        page = await api.get("/v1/public/travel/destinations/rs/gramado")
        assert page.status_code == 200 and page.json()["stays_count"] == 12
        assert (await api.get("/v1/public/travel/destinations/rs/nada")).status_code == 404
        only_checkin = await api.get(
            "/v1/public/travel/destinations/rs/gramado/stays", params={"checkin": "2027-07-16"}
        )
        assert only_checkin.status_code == 422
        filtered = await api.get(
            "/v1/public/travel/destinations/rs/gramado/stays",
            params={"pets": "true", "amenity": ["fireplace", "unknown"], "host_kind": "broker"},
        )
        assert filtered.status_code == 200
        assert filtered.json()["filters"] == ["pet", "fireplace", "host_kind"]
        peak = await api.get("/v1/public/travel/destinations/sp/ubatuba/peak/reveillon")
        assert peak.status_code == 200 and peak.json()["peak"]["key"] == "reveillon"
        assert (
            await api.get("/v1/public/travel/destinations/sp/ubatuba/peak/natal")
        ).status_code == 404
        stay = await api.get("/v1/public/travel/stays/CV-U124")
        assert stay.status_code == 200 and stay.json()["card"]["code"] == "CV-U124"
        assert (await api.get("/v1/public/travel/stays/CV-XXXX")).status_code == 404
        sitemap = (await api.get("/v1/public/travel/sitemap")).json()
        assert {(d["state"], d["slug"]) for d in sitemap["destinations"]} == {
            ("RS", "gramado"),
            ("SP", "ubatuba"),
        }
        assert "CV-G190" not in sitemap["stays"] and "CV-U124" in sitemap["stays"]

        start = today_local() + timedelta(days=60)
        sent = await api.post(
            "/v1/public/travel/stays/CV-G110/requests",
            json=_request(checkin=start, checkout=start + timedelta(days=3), children=0).model_dump(
                mode="json"
            )
            | {"phone": "(11) 92740-8912"},
        )
        assert sent.status_code == 201, sent.text
        code = sent.json()["code"]
        assert (await api.get(f"/v1/public/travel/requests/{code}")).status_code == 200
