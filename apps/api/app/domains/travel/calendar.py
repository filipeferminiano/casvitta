"""Stay calendars: iCal sync, the 24 h hold of an accepted request, conflicts and the export.

A read that fails changes nothing (the previous blocks stay). After every read, open requests
whose dates the other platform now holds become conflicts: nothing is confirmed (TB3).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenancy import cross_tenant
from app.domains.travel.ical import NotACalendar, export_calendar, parse_busy
from app.domains.travel.models import (
    BlockSource,
    BookingRequest,
    IcalFeed,
    IcalStatus,
    RequestStatus,
    Stay,
    StayCalendarBlock,
)
from app.integrations.ical.port import IcalFetchError, IcalPort

OPEN_REQUESTS = (RequestStatus.NEW, RequestStatus.CONTRACT_SENT)


async def sync_feed(
    session: AsyncSession, feed: IcalFeed, port: IcalPort, *, today: date, now: datetime
) -> bool:
    """Reads one feed and replaces its blocks. Returns whether the read worked."""
    try:
        ranges = parse_busy(await port.fetch(feed.url))
    except IcalFetchError as exc:
        feed.status, feed.error = IcalStatus.ERROR, exc.reason
        return False
    except NotACalendar:
        feed.status, feed.error = IcalStatus.ERROR, "not_a_calendar"
        return False
    await session.execute(
        delete(StayCalendarBlock).where(StayCalendarBlock.ical_feed_id == feed.id)
    )
    for busy in ranges:
        if busy.ends_on <= today:
            continue
        session.add(
            StayCalendarBlock(
                workspace_id=feed.workspace_id,
                stay_id=feed.stay_id,
                starts_on=busy.starts_on,
                ends_on=busy.ends_on,
                source=BlockSource.ICAL,
                platform=feed.platform.value,
                external_uid=busy.uid[:255],
                ical_feed_id=feed.id,
            )
        )
    feed.status, feed.error, feed.last_read_at = IcalStatus.OK, None, now
    await session.flush()
    await mark_conflicts(session, feed.stay_id)
    return True


async def sync_stay(
    session: AsyncSession, stay_id: uuid.UUID, port: IcalPort, *, today: date, now: datetime
) -> bool:
    """Re-reads every feed of a stay (before accepting a request). False if any read failed."""
    feeds = (await session.scalars(select(IcalFeed).where(IcalFeed.stay_id == stay_id))).all()
    results = [await sync_feed(session, f, port, today=today, now=now) for f in feeds]
    return all(results)


async def mark_conflicts(session: AsyncSession, stay_id: uuid.UUID) -> list[BookingRequest]:
    """Open requests overlapping another platform's dates become conflicts."""
    blocks = (
        await session.scalars(
            select(StayCalendarBlock).where(
                StayCalendarBlock.stay_id == stay_id,
                StayCalendarBlock.source == BlockSource.ICAL,
            )
        )
    ).all()
    requests = (
        await session.scalars(
            select(BookingRequest).where(
                BookingRequest.stay_id == stay_id, BookingRequest.status.in_(OPEN_REQUESTS)
            )
        )
    ).all()
    conflicted = []
    for request in requests:
        clash = next(
            (b for b in blocks if b.starts_on < request.checkout and b.ends_on > request.checkin),
            None,
        )
        if clash is None:
            continue
        request.status = RequestStatus.CONFLICT
        request.status_reason = clash.platform
        # Its 24 h hold (if any) goes: nothing is confirmed on a conflict.
        await session.execute(
            delete(StayCalendarBlock).where(StayCalendarBlock.booking_request_id == request.id)
        )
        conflicted.append(request)
    await session.flush()
    return conflicted


async def expire_holds(session: AsyncSession, now: datetime) -> int:
    """Accepted requests whose 24 h passed without a deposit go back to free dates."""
    held = (
        await session.scalars(
            select(StayCalendarBlock).where(
                StayCalendarBlock.hold_until.is_not(None), StayCalendarBlock.hold_until <= now
            )
        )
    ).all()
    for block in held:
        if block.booking_request_id:
            request = await session.get(BookingRequest, block.booking_request_id)
            if request and request.status == RequestStatus.CONTRACT_SENT:
                request.status = RequestStatus.EXPIRED
        await session.delete(block)
    await session.flush()
    return len(held)


async def export_for_token(
    session: AsyncSession, token: str, *, today: date, now: datetime
) -> str | None:
    """The stay's own busy dates (Casvitta holds, confirmed requests, owner blocks) as iCal.
    Imported blocks are left out so a cancelled Airbnb stay never echoes back."""
    stay = await session.scalar(select(Stay).where(Stay.ical_token == token))
    if stay is None:
        return None
    blocks = (
        await session.scalars(
            select(StayCalendarBlock).where(
                StayCalendarBlock.stay_id == stay.id,
                StayCalendarBlock.source != BlockSource.ICAL,
                StayCalendarBlock.ends_on > today,
                or_(StayCalendarBlock.hold_until.is_(None), StayCalendarBlock.hold_until > now),
            )
        )
    ).all()
    return export_calendar(
        stay.code, [(str(b.id), b.starts_on, b.ends_on) for b in blocks], now=now
    )


async def run_sync(
    session: AsyncSession, port: IcalPort, *, today: date, now: datetime
) -> dict[str, int]:
    """The 15-minute job: read every feed, then free the expired 24 h holds. Cross-tenant (a
    system job); each feed only writes blocks of its own stay and workspace."""
    with cross_tenant(session):
        feeds = (await session.scalars(select(IcalFeed))).all()
        ok = 0
        for feed in feeds:
            ok += await sync_feed(session, feed, port, today=today, now=now)
        expired = await expire_holds(session, now)
        await session.commit()
    return {"feeds": len(feeds), "ok": ok, "failed": len(feeds) - ok, "holds_expired": expired}
