"""Google Places (official API) for prospect enrichment.

Google's terms allow keeping a place_id indefinitely but not caching other Places content
(ratings, review counts, names). So the adapter returns the place_id plus the display name only
for matching in memory; callers store the place_id and a confidence, never the content.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class PlaceCandidate:
    place_id: str
    display_name: str  # for matching now; never stored


class PlacesPort(Protocol):
    calls_google: bool  # False for the sandbox

    async def search(self, query: str) -> list[PlaceCandidate]: ...
