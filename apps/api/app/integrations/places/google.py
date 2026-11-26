"""Places API (New) Text Search. Used only with GOOGLE_PLACES_API_KEY and PROSPECT_PLACES_ENABLED.

Field mask: id and displayName (Text Search Pro SKU). Calls are limited to the top two quadrants
(about 600 a month), inside the monthly free usage at the prices checked on 25/11/2026.
"""

from __future__ import annotations

import httpx

from app.core.logging import get_logger
from app.integrations.base import IntegrationError
from app.integrations.places.port import PlaceCandidate

log = get_logger(__name__)

URL = "https://places.googleapis.com/v1/places:searchText"


class GooglePlaces:
    calls_google = True

    def __init__(self, api_key: str, client: httpx.AsyncClient | None = None) -> None:
        self._key = api_key
        self._client = client or httpx.AsyncClient(timeout=10)

    async def search(self, query: str) -> list[PlaceCandidate]:
        try:
            response = await self._client.post(
                URL,
                json={
                    "textQuery": query,
                    "languageCode": "pt-BR",
                    "regionCode": "BR",
                    "pageSize": 3,
                },
                headers={
                    "X-Goog-Api-Key": self._key,
                    "X-Goog-FieldMask": "places.id,places.displayName",
                },
            )
        except httpx.HTTPError as exc:
            raise IntegrationError("do Google", str(exc)) from exc
        if response.status_code >= 400:
            log.error("places_search_failed", status=response.status_code)
            raise IntegrationError("do Google", f"status {response.status_code}")
        return [
            PlaceCandidate(place["id"], place.get("displayName", {}).get("text", ""))
            for place in response.json().get("places", [])
        ]
