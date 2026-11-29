"""Reading another platform's iCal calendar (Airbnb, Booking.com…) for Casvitta Viagens."""

from __future__ import annotations

from typing import Protocol


class IcalFetchError(Exception):
    """The calendar could not be read. `reason` is a short code shown to the host."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class IcalPort(Protocol):
    async def fetch(self, url: str) -> str:
        """The calendar text. Raises IcalFetchError."""
        ...
