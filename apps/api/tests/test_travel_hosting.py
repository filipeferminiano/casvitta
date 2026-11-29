"""Casvitta Viagens TR-C: the host's side. Verification, stays and prices, owner blocks, iCal
sync and export, the 24 h hold, conflicts, requests, publishing (IndexNow) and the dashboard."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import encode_access_token
from app.core.settings import Settings, get_settings
from app.core.tenancy import bind_workspace, cross_tenant
from app.domains.accounts.models import Membership, Role, User, Workspace
from app.domains.contacts.models import ContactSource, Person
from app.domains.travel import calendar, hosting, stays
from app.domains.travel.demo import seed_travel_demo
from app.domains.travel.ical import export_calendar, parse_busy
from app.domains.travel.models import (
    BlockSource,
    BookingRequest,
    CheckStatus,
    HostDocumentKind,
    HostKind,
    IcalPlatform,
    IcalStatus,
    RateKind,
    RequestStatus,
    StayCalendarBlock,
    StayKind,
    StayStatus,
)
from app.domains.travel.schemas import (
    BlockIn,
    HostIn,
    IcalFeedIn,
    RatePeriodIn,
    RatesIn,
    StayIn,
    normalize_cnpj,
)
from app.integrations.ical.fake import FakeIcal
from app.integrations.registry import Integrations
from app.integrations.search_index.fake import FakeSearchIndex
from app.integrations.storage.fake import FakeStorage
from app.integrations.whatsapp.fake import FakeWhatsApp
from tests.staff_helpers import make_client, staff_settings

TODAY = date(2026, 11, 28)
NOW = datetime(2026, 11, 28, 15, 0, tzinfo=UTC)
VALID_CNPJ = "11.222.333/0001-81"
AIRBNB = "https://www.airbnb.com.br/calendar/ical/123.ics?s=abc"
CAL = """BEGIN:VCALENDAR\r
VERSION:2.0\r
BEGIN:VEVENT\r
UID:airbnb-1\r
DTSTART;VALUE=DATE:20261219\r
DTEND;VALUE=DATE:20261223\r
SUMMARY:Reserved\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:airbnb-2\r
DTSTART:20270110T150000Z\r
DTEND:20270112T110000Z\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:airbnb-cancelled\r
DTSTART;VALUE=DATE:20270201\r
DTEND;VALUE=DATE:20270205\r
STATUS:CANCELLED\r
END:VEVENT\r
END:VCALENDAR\r
"""


@pytest.fixture
async def host_session(make_session) -> AsyncIterator[tuple[AsyncSession, User]]:  # type: ignore[no-untyped-def]
    """A new host account: user, workspace and membership, with a bound session."""
    setup = make_session()
    with cross_tenant(setup):
        await seed_travel_demo(setup)  # destinations and regions
        workspace = Workspace(name="Casa da Serra")
        user = User(email="host@example.com", name="Marina Souza")
        setup.add_all([workspace, user])
        await setup.flush()
        setup.add(Membership(workspace_id=workspace.id, user_id=user.id, role=Role.OWNER))
        await setup.commit()
    session = make_session()
    bind_workspace(session, workspace.id)
    yield session, user
    await session.close()
    await setup.close()


def _stay_in(**overrides: Any) -> StayIn:
    data: dict[str, Any] = {
        "destination_state": "RS",
        "destination_slug": "gramado",
        "region_slug": "planalto",
        "kind": StayKind.CHALET,
        "title": "Chalé com lareira no Planalto",
        "description": "Chalé de madeira com lareira, vista para o vale e café da manhã incluso.",
        "capacity": 4,
        "bedrooms": 2,
        "bathrooms": 1,
        "amenities": ["fireplace", "wifi"],
        "cleaning_fee_cents": 15_000,
    }
    data.update(overrides)
    return StayIn(**data)


RATES = RatesIn(
    periods=[
        RatePeriodIn(name="Padrão", kind=RateKind.BASE, nightly_cents=40_000, min_nights=2),
        RatePeriodIn(
            name="Inverno",
            kind=RateKind.SEASON,
            nightly_cents=60_000,
            starts_on=date(2027, 7, 1),
            ends_on=date(2027, 8, 1),
            min_nights=3,
        ),
    ]
)


async def _owner(session: AsyncSession, user: User) -> Any:
    host = await hosting.upsert_host(
        session,
        user.id,
        HostIn(kind=HostKind.OWNER, display_name="Marina S.", whatsapp="(54) 99999-0000"),
    )
    return host


# --- Validation ---------------------------------------------------------------------------------


def test_cnpj_check_digits() -> None:
    assert normalize_cnpj(VALID_CNPJ) == "11222333000181"
    for bad in ("11.222.333/0001-82", "00.000.000/0000-00", "123"):
        with pytest.raises(ValueError, match="invalid_cnpj"):
            normalize_cnpj(bad)


def test_company_hosts_need_their_registrations() -> None:
    with pytest.raises(ValidationError, match="cnpj_required"):
        HostIn(kind=HostKind.MANAGER, display_name="Serra Gestão", whatsapp="(54) 99999-0000")
    with pytest.raises(ValidationError, match="cadastur_required"):
        HostIn(
            kind=HostKind.INN_HOTEL,
            display_name="Pousada X",
            whatsapp="(54) 99999-0000",
            cnpj=VALID_CNPJ,
        )


def test_rates_need_one_base_and_dates_for_seasons() -> None:
    with pytest.raises(ValidationError, match="one_base_rate"):
        RatesIn(periods=[])
    with pytest.raises(ValidationError, match="dates_required"):
        RatePeriodIn(name="Alta", kind=RateKind.SEASON, nightly_cents=50_000)
    with pytest.raises(ValidationError, match="package_price_required"):
        RatePeriodIn(
            name="Réveillon",
            kind=RateKind.PACKAGE,
            starts_on=date(2026, 12, 27),
            ends_on=date(2027, 1, 2),
        )


# --- Verification -------------------------------------------------------------------------------


async def test_owner_verification_needs_both_documents(
    host_session: tuple[AsyncSession, User],
) -> None:
    session, user = host_session
    host = await _owner(session, user)
    out = await hosting.host_out(session, host, TODAY)
    assert out.required == ["identity", "ownership"]
    assert out.missing_documents == ["identity", "ownership"]
    assert out.checks.identity == CheckStatus.PENDING and not out.verified
    with pytest.raises(AppError) as missing:
        await hosting.submit_verification(session, host, NOW)
    assert missing.value.code == "travel.documents_missing"

    storage = FakeStorage()
    with pytest.raises(AppError, match=r"travel\.document_type"):
        await hosting.add_document(
            session, storage, host, HostDocumentKind.IDENTITY,
            filename="rg.docx", content_type="application/msword", data=b"x",
        )  # fmt: skip
    for kind in (HostDocumentKind.IDENTITY, HostDocumentKind.OWNERSHIP):
        await hosting.add_document(
            session, storage, host, kind,
            filename=f"{kind}.pdf", content_type="application/pdf", data=b"%PDF-1.4",
        )  # fmt: skip
    assert await hosting.submit_verification(session, host, NOW) == 2
    out = await hosting.host_out(session, host, TODAY)
    assert out.checks.identity == out.checks.ownership == CheckStatus.IN_REVIEW
    assert out.submitted_at == NOW and not out.verified
    # Documents are private: never under a public URL path.
    assert all(key.startswith("private/travel/hosts/") for key in storage.objects)


async def test_a_broker_host_needs_a_broker_profile(
    host_session: tuple[AsyncSession, User],
) -> None:
    session, user = host_session
    with pytest.raises(AppError, match="no_broker_profile"):
        await hosting.upsert_host(
            session,
            user.id,
            HostIn(kind=HostKind.BROKER, display_name="Marina", whatsapp="(54) 99999-0000"),
        )


# --- Stays, publishing and IndexNow -------------------------------------------------------------


async def test_stay_is_published_only_when_nothing_blocks(
    host_session: tuple[AsyncSession, User],
) -> None:
    session, user = host_session
    host = await _owner(session, user)
    stay = await hosting.create_stay(session, host, _stay_in(description="Curta."))
    stay = await hosting.get_stay(session, stay.code)
    assert stay.code.startswith("CV-G") and stay.status == StayStatus.DRAFT
    assert stay.ical_token and len(stay.ical_token) >= 20
    index = FakeSearchIndex()
    settings = Settings(site_url="https://casvitta.com.br", indexnow_root_domain="casvitta.com.br")

    blockers, _ = await hosting.publish(
        session, stay, host, search_index=index, settings=settings, today=TODAY, now=NOW
    )
    assert blockers == ["host_unverified", "base_rate_missing", "description_missing"]

    host.identity_status = host.ownership_status = CheckStatus.VALID
    await hosting.set_rates(session, stay, RATES)
    await hosting.update_stay(session, stay, {"description": _stay_in().description})
    stay = await hosting.get_stay(session, stay.code)
    blockers, first = await hosting.publish(
        session, stay, host, search_index=index, settings=settings, today=TODAY, now=NOW
    )
    assert blockers == [] and first and stay.status == StayStatus.PUBLISHED
    submitted = index.submissions[0][1]
    assert f"https://casvitta.com.br/viajar/hospedagem/{stay.code}" in submitted
    assert "https://casvitta.com.br/viajar/rs/gramado" in submitted

    # It shows in the public search right away (the host is verified now).
    destination = await stays.destination_by_key(session, "RS", "gramado")
    assert destination is not None
    found = await stays.search(
        session,
        get_settings(),
        destination,
        checkin=None,
        checkout=None,
        guests=2,
        filters=stays.SearchFilters(),
        today=TODAY,
        now=NOW,
        include_demo=False,
    )
    assert [item.code for item in found.items] == [stay.code]


async def test_owner_blocks_and_their_limits(host_session: tuple[AsyncSession, User]) -> None:
    session, user = host_session
    host = await _owner(session, user)
    stay = await hosting.get_stay(
        session, (await hosting.create_stay(session, host, _stay_in())).code
    )
    block = await hosting.add_block(
        session, stay, BlockIn(starts_on=date(2027, 1, 5), ends_on=date(2027, 1, 8))
    )
    out = await hosting.stay_out(session, stay, host, TODAY)
    assert [(b.source, b.starts_on) for b in out.blocks] == [("owner", date(2027, 1, 5))]
    imported = StayCalendarBlock(
        stay_id=stay.id,
        starts_on=date(2027, 2, 1),
        ends_on=date(2027, 2, 3),
        source=BlockSource.ICAL,
        platform="airbnb",
    )
    session.add(imported)
    await session.flush()
    with pytest.raises(AppError, match=r"travel\.block_not_owner"):
        await hosting.delete_block(session, stay, imported.id)
    await hosting.delete_block(session, stay, block.id)


# --- iCal ---------------------------------------------------------------------------------------


def test_ical_parse_and_export() -> None:
    busy = parse_busy(CAL)
    assert [(b.uid, b.starts_on, b.ends_on) for b in busy] == [
        ("airbnb-1", date(2026, 12, 19), date(2026, 12, 23)),
        ("airbnb-2", date(2027, 1, 10), date(2027, 1, 12)),
    ]
    text = export_calendar("CV-G101", [("b1", date(2026, 12, 27), date(2027, 1, 2))], now=NOW)
    assert "DTSTART;VALUE=DATE:20261227" in text and "DTEND;VALUE=DATE:20270102" in text
    assert "Lucas" not in text and parse_busy(text)[0].starts_on == date(2026, 12, 27)
    with pytest.raises(ValueError):
        parse_busy("<html>login</html>")


async def test_ical_sync_conflicts_and_export(host_session: tuple[AsyncSession, User]) -> None:
    session, user = host_session
    host = await _owner(session, user)
    stay = await hosting.get_stay(
        session, (await hosting.create_stay(session, host, _stay_in())).code
    )
    person = Person(
        name="Carla Dias", phone_e164="+5511900000204", source=ContactSource.LISTING_PAGE
    )
    session.add(person)
    await session.flush()
    request = BookingRequest(
        code="VP-TEST01",
        stay_id=stay.id,
        person_id=person.id,
        checkin=date(2026, 12, 20),
        checkout=date(2026, 12, 22),
        adults=2,
        total_cents=95_000,
    )
    session.add(request)
    await session.flush()

    port = FakeIcal({AIRBNB: CAL})
    await hosting.add_feed(
        session,
        stay,
        IcalFeedIn(platform=IcalPlatform.AIRBNB, url=AIRBNB),
        port,
        today=TODAY,
        now=NOW,
    )
    out = await hosting.stay_out(session, stay, host, TODAY)
    assert out.feeds[0].status == IcalStatus.OK and out.feeds[0].last_read_at == NOW
    assert [(b.platform, b.starts_on) for b in out.blocks] == [
        ("airbnb", date(2026, 12, 19)),
        ("airbnb", date(2027, 1, 10)),
    ]
    await session.refresh(request)
    assert request.status == RequestStatus.CONFLICT and request.status_reason == "airbnb"

    # A failed read keeps the previous blocks; a good one replaces them.
    port.calendars.pop(AIRBNB)
    assert not await calendar.sync_stay(session, stay.id, port, today=TODAY, now=NOW)
    out = await hosting.stay_out(session, stay, host, TODAY)
    assert len(out.blocks) == 2 and out.feeds[0].error == "http_404"
    port.calendars[AIRBNB] = CAL.replace("UID:airbnb-2", "UID:x").replace("20270110", "20270115")
    assert await calendar.sync_stay(session, stay.id, port, today=TODAY, now=NOW)
    out = await hosting.stay_out(session, stay, host, TODAY)
    assert [b.starts_on for b in out.blocks] == [date(2026, 12, 19), date(2027, 1, 15)]

    # The export carries our own dates only, never the imported ones.
    await hosting.add_block(
        session, stay, BlockIn(starts_on=date(2027, 3, 1), ends_on=date(2027, 3, 4))
    )
    with cross_tenant(session):
        text = await calendar.export_for_token(session, stay.ical_token or "", today=TODAY, now=NOW)
    assert text is not None
    assert [b.starts_on for b in parse_busy(text)] == [date(2027, 3, 1)]


# --- Requests -----------------------------------------------------------------------------------


@pytest.fixture
async def renato(make_session) -> AsyncIterator[AsyncSession]:  # type: ignore[no-untyped-def]
    """The demo broker host with the TB2 requests, as a bound session."""
    setup = make_session()
    await seed_travel_demo(setup)
    await setup.commit()
    with cross_tenant(setup):
        workspace = await setup.scalar(select(Workspace).where(Workspace.name == "Renato Lima"))
    assert workspace is not None
    session = make_session()
    bind_workspace(session, workspace.id)
    yield session
    await session.close()
    await setup.close()


async def test_host_requests_list_and_checks(renato: AsyncSession) -> None:
    rows = await hosting.list_requests(renato)
    by_code = {r.code: r for r in rows}
    assert set(by_code) == {"VP-DEMO01", "VP-DEMO02", "VP-DEMO03", "VP-DEMO04"}
    lucas = by_code["VP-DEMO01"]
    assert lucas.guest_name == "Lucas M." and lucas.nights == 6
    assert lucas.checks.dates_free and lucas.checks.within_capacity and lucas.checks.minimum_ok
    assert by_code["VP-DEMO04"].status == "conflict"
    assert [r.code for r in await hosting.list_requests(renato, RequestStatus.NEW)] == ["VP-DEMO01"]


async def test_accept_holds_24h_then_deposit_confirms(renato: AsyncSession) -> None:
    whatsapp = FakeWhatsApp()
    settings = get_settings()
    out = await hosting.accept(
        renato,
        "vp-demo01",
        ical=FakeIcal(),
        whatsapp=whatsapp,
        settings=settings,
        today=TODAY,
        now=NOW,
    )
    assert out.request.status == "contract_sent"
    assert out.request.hold_until == NOW + timedelta(hours=24)
    assert out.response_minutes >= 0
    assert whatsapp.outbox[-1].template is not None
    assert whatsapp.outbox[-1].template.name == "travel_request_accepted"
    with pytest.raises(AppError, match=r"travel\.request_not_open"):
        await hosting.accept(
            renato, "VP-DEMO01", ical=FakeIcal(), whatsapp=whatsapp, settings=settings,
            today=TODAY, now=NOW,
        )  # fmt: skip

    deposit = await hosting.register_deposit(renato, "VP-DEMO01", whatsapp=whatsapp, now=NOW)
    assert deposit.request.status == "deposit_registered" and deposit.request.hold_until is None
    assert (
        whatsapp.outbox[-1].template
        and whatsapp.outbox[-1].template.name == "travel_booking_confirmed"
    )


async def test_an_unpaid_hold_expires(renato: AsyncSession) -> None:
    settings = get_settings()
    await hosting.accept(
        renato, "VP-DEMO01", ical=FakeIcal(), whatsapp=FakeWhatsApp(), settings=settings,
        today=TODAY, now=NOW,
    )  # fmt: skip
    assert await calendar.expire_holds(renato, NOW + timedelta(hours=23)) == 0
    assert await calendar.expire_holds(renato, NOW + timedelta(hours=25)) == 1
    request = await renato.scalar(select(BookingRequest).where(BookingRequest.code == "VP-DEMO01"))
    assert request is not None and request.status == RequestStatus.EXPIRED
    with pytest.raises(AppError, match=r"travel\.request_not_accepted"):
        await hosting.register_deposit(renato, "VP-DEMO01", whatsapp=FakeWhatsApp(), now=NOW)


async def test_accept_rereads_the_other_calendars_first(renato: AsyncSession) -> None:
    stay = await hosting.get_stay(renato, "CV-U124")
    port = FakeIcal({AIRBNB: CAL.replace("20261219", "20261228").replace("20261223", "20261230")})
    await hosting.add_feed(
        renato, stay, IcalFeedIn(platform=IcalPlatform.AIRBNB, url="https://other.example/x.ics"),
        FakeIcal({"https://other.example/x.ics": CAL}), today=TODAY, now=NOW,
    )  # fmt: skip
    # Airbnb now has 28–30/12: accepting Lucas (27/12–02/01) must not confirm anything.
    feed_url = "https://other.example/x.ics"
    port.calendars[feed_url] = port.calendars.pop(AIRBNB)
    with pytest.raises(AppError, match=r"travel\.request_conflict"):
        await hosting.accept(
            renato, "VP-DEMO01", ical=port, whatsapp=FakeWhatsApp(), settings=get_settings(),
            today=TODAY, now=NOW,
        )  # fmt: skip
    request = await renato.scalar(select(BookingRequest).where(BookingRequest.code == "VP-DEMO01"))
    assert request is not None and request.status == RequestStatus.CONFLICT
    held = await renato.scalar(
        select(StayCalendarBlock).where(StayCalendarBlock.booking_request_id == request.id)
    )
    assert held is None


async def test_decline_and_propose(renato: AsyncSession) -> None:
    whatsapp = FakeWhatsApp()
    proposed = await hosting.propose_dates(
        renato, "VP-DEMO04", date(2027, 1, 5), date(2027, 1, 9), whatsapp=whatsapp, now=NOW
    )
    assert proposed.request.status_reason == "proposed:2027-01-05:2027-01-09"
    assert (
        whatsapp.outbox[-1].template
        and whatsapp.outbox[-1].template.name == "travel_request_new_dates"
    )
    declined = await hosting.decline(
        renato, "VP-DEMO02", "Casa em reforma", whatsapp=whatsapp, now=NOW
    )
    assert declined.request.status == "declined"
    # The hold of the contract-sent request goes with it.
    request = await renato.scalar(select(BookingRequest).where(BookingRequest.code == "VP-DEMO02"))
    assert request is not None
    assert (
        await renato.scalar(
            select(StayCalendarBlock).where(StayCalendarBlock.booking_request_id == request.id)
        )
        is None
    )


async def test_dashboard(renato: AsyncSession) -> None:
    board = await hosting.dashboard(renato, date(2026, 12, 15), NOW)
    assert board.stays_count == board.published_count == 6
    assert board.unanswered_count == 1
    assert board.occupancy_pct is not None and 0 < board.occupancy_pct < 100
    assert board.upcoming[0].code == "VP-DEMO01"  # new requests first


# --- API ----------------------------------------------------------------------------------------


async def test_api_needs_a_session_and_stays_in_the_workspace(
    make_session,  # type: ignore[no-untyped-def]
    integrations: Integrations,
    session: AsyncSession,
) -> None:
    await seed_travel_demo(session)
    await session.commit()
    with cross_tenant(session):
        renato = await session.scalar(select(Workspace).where(Workspace.name == "Renato Lima"))
        carla = await session.scalar(select(Workspace).where(Workspace.name == "Carla M."))
        users = {
            m.workspace_id: m.user_id for m in (await session.scalars(select(Membership))).all()
        }
    assert renato and carla
    settings = staff_settings()

    def cookie(workspace: Workspace) -> dict[str, str]:
        token = encode_access_token(settings, users[workspace.id], workspace.id)
        return {"cookie": f"cv_at={token}"}

    async with make_client(make_session, integrations, settings) as api:
        assert (await api.get("/v1/travel/host")).status_code == 401
        mine = await api.get("/v1/travel/stays", headers=cookie(renato))
        codes = {s["code"] for s in mine.json()}
        assert "CV-U124" in codes and "CV-G103" not in codes
        # Another host's stay answers 404, never its data.
        assert (await api.get("/v1/travel/stays/CV-U124", headers=cookie(carla))).status_code == 404
        detail = (await api.get("/v1/travel/stays/CV-U124", headers=cookie(renato))).json()
        assert detail["ical_export_path"] == "/ical/demo-cv-u124.ics"
        ics = await api.get("/v1/public/travel/ical/demo-cv-u124.ics")
        assert ics.status_code == 200 and ics.headers["content-type"].startswith("text/calendar")
        assert (await api.get("/v1/public/travel/ical/nope.ics")).status_code == 404
        board = await api.get("/v1/travel/dashboard", headers=cookie(renato))
        assert board.status_code == 200 and board.json()["unanswered_count"] == 1
        doc = await api.post(
            "/v1/travel/host/documents",
            headers=cookie(carla),
            data={"kind": "identity"},
            files={"file": ("rg.pdf", b"%PDF-1.4", "application/pdf")},
        )
        assert doc.status_code == 201, doc.text
