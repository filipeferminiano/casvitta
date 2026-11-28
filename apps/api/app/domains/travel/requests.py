"""Booking requests in WhatsApp-request mode (TP3, plan §4).

Reuses the listing-contact flow: the guest becomes a contact in the host's workspace (consent with
the exact text shown), with a lead and a "page" conversation, so the request shows in the host's
Conversas and in Viagens › Pedidos (TR-C). The host is told on WhatsApp through an approved
template; the guest gets a wa.me link with the stay code, dates and guests already written.
Casvitta takes no payment: the contract and the deposit are agreed between guest and host.
"""

from __future__ import annotations

import secrets
from datetime import date, datetime
from urllib.parse import quote as url_quote

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.i18n import translate
from app.core.tenancy import bind_workspace, cross_tenant
from app.core.time import format_date, utcnow
from app.domains.activity.models import EventActor
from app.domains.contacts import service as contacts
from app.domains.contacts.models import (
    ConsentPurpose,
    ContactChannel,
    ContactKind,
    ContactSource,
    ProofSource,
)
from app.domains.contacts.schemas import ContactConsentIn, ContactIn
from app.domains.conversations import service as conversations
from app.domains.conversations.models import ConversationChannel
from app.domains.leads import service as leads
from app.domains.travel.models import BookingRequest, Stay
from app.domains.travel.schemas import QuoteProblem, RequestSummary, StayRequestIn, StayRequestOut
from app.domains.travel.stays import _load, card, host_verified, quote_for
from app.integrations.whatsapp.port import TemplateMessage, WhatsAppPort

LEAD_SOURCE = "travel_request"
# Request codes: no 0/O or 1/I, so they can be read out over the phone.
_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def new_request_code() -> str:
    return "VP-" + "".join(secrets.choice(_ALPHABET) for _ in range(6))


def _money(cents: int) -> str:
    reais = f"{cents // 100:,}".replace(",", ".")
    return f"R$ {reais}" if cents % 100 == 0 else f"R$ {reais},{cents % 100:02d}"


def whatsapp_url(host_e164: str, text: str) -> str:
    return f"https://wa.me/{host_e164.lstrip('+')}?text={url_quote(text)}"


def request_text(stay_code: str, checkin: date, checkout: date, guests: int, code: str) -> str:
    return translate(
        "travel.request.whatsapp_text",
        {
            "stay": stay_code,
            "checkin": format_date(checkin),
            "checkout": format_date(checkout),
            "guests": guests,
            "code": code,
        },
    )


async def submit(
    session: AsyncSession,
    stay_code: str,
    data: StayRequestIn,
    *,
    whatsapp: WhatsAppPort,
    today: date,
    now: datetime,
    include_demo: bool,
) -> StayRequestOut:
    found = await _load(
        session,
        today=today,
        now=now,
        include_demo=include_demo,
        code=stay_code.upper(),
        verified_only=False,
    )
    if not found:
        raise AppError("not_found", status_code=404)
    item = found[0]
    stay, host = item.stay, item.host
    # VG13: an unverified host's listing takes no requests.
    if not host_verified(host, item.broker, today):
        raise AppError("travel.host_unverified", status_code=403)
    if not host.whatsapp_e164:
        raise AppError("travel.host_unreachable", status_code=409)
    guests = data.adults + data.children
    result = quote_for(item, data.checkin, data.checkout, guests)
    if isinstance(result, QuoteProblem):
        code = "travel.dates_taken" if result.code == "dates_taken" else "travel.dates_invalid"
        raise AppError(code, status_code=409)

    bind_workspace(session, stay.workspace_id)
    started = utcnow()
    person, _ = await contacts.upsert_contact(
        session,
        ContactIn(
            name=data.name,
            phone=data.phone,
            kind=ContactKind.TENANT,
            source=ContactSource.LISTING_PAGE,
            source_detail=stay.code,
            property_id=stay.property_id,
            consents=[
                ContactConsentIn(
                    channel=ContactChannel.WHATSAPP,
                    purpose=ConsentPurpose.CONTACT_ABOUT_PROPERTIES,
                    granted=True,
                    proof_source=ProofSource.FORM,
                    proof_location=data.page_url,
                    proof_text=data.consent_text,
                )
            ],
        ),
        actor=EventActor.CONTACT,
    )
    lead = await leads.open_lead(session, person, property_id=stay.property_id, source=LEAD_SOURCE)
    # upsert_contact opens the lead as a listing contact; one opened by this request is a travel
    # request. An earlier open lead keeps its origin.
    if lead.stage_changed_at >= started and lead.source == ContactSource.LISTING_PAGE.value:
        lead.source = LEAD_SOURCE
    conversation = await conversations.get_or_open(
        session, person, ConversationChannel.PAGE, lead_id=lead.id
    )
    code = await _unique_code(session)
    text = request_text(stay.code, data.checkin, data.checkout, guests, code)
    await conversations.record_inbound(session, conversation, text)
    request = BookingRequest(
        code=code,
        stay_id=stay.id,
        person_id=person.id,
        lead_id=lead.id,
        conversation_id=conversation.id,
        checkin=data.checkin,
        checkout=data.checkout,
        adults=data.adults,
        children=data.children,
        total_cents=result.total_cents,
        deposit_cents=result.deposit_cents,
        origin=data.page_url[:200],
        is_demo=stay.is_demo,
    )
    session.add(request)
    await session.flush()

    dates = (format_date(data.checkin), format_date(data.checkout))
    await whatsapp.send_template(
        host.whatsapp_e164,
        TemplateMessage(
            name="travel_request_new_host",
            parameters=(stay.code, *dates, str(guests), _money(result.total_cents)),
        ),
    )
    await whatsapp.send_template(
        data.phone,
        TemplateMessage(
            name="travel_request_received", parameters=(stay.code, *dates, str(guests))
        ),
    )
    return StayRequestOut(
        code=code,
        stay_code=stay.code,
        checkin=data.checkin,
        checkout=data.checkout,
        guests=guests,
        total_cents=result.total_cents,
        whatsapp_url=whatsapp_url(host.whatsapp_e164, text),
    )


async def _unique_code(session: AsyncSession) -> str:
    while True:
        code = new_request_code()
        with cross_tenant(session):
            taken = await session.scalar(
                select(BookingRequest.id).where(BookingRequest.code == code)
            )
        if taken is None:
            return code


async def summary(
    session: AsyncSession, code: str, *, today: date, now: datetime, include_demo: bool
) -> RequestSummary | None:
    """The "pedido enviado" page, by the opaque request code. Shows no guest data."""
    with cross_tenant(session):
        row = (
            await session.execute(
                select(BookingRequest, Stay.code)
                .join(Stay, Stay.id == BookingRequest.stay_id)
                .where(BookingRequest.code == code.upper())
            )
        ).first()
    if row is None:
        return None
    request, stay_code = row
    if request.is_demo and not include_demo:
        return None
    found = await _load(
        session,
        today=today,
        now=now,
        include_demo=include_demo,
        code=stay_code,
        verified_only=False,
    )
    if not found or not found[0].host.whatsapp_e164:
        return None
    item = found[0]
    guests = request.adults + request.children
    text = request_text(stay_code, request.checkin, request.checkout, guests, request.code)
    return RequestSummary(
        code=request.code,
        stay=card(item, today),
        checkin=request.checkin,
        checkout=request.checkout,
        guests=guests,
        total_cents=request.total_cents,
        status=request.status,
        whatsapp_url=whatsapp_url(item.host.whatsapp_e164 or "", text),
    )
