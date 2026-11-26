"""Sandbox Places: a fixed fixture, no network. Default outside production."""

from __future__ import annotations

from app.integrations.places.port import PlaceCandidate

FIXTURE: dict[str, list[PlaceCandidate]] = {
    "marina okada": [PlaceCandidate("sandbox-place-marina", "Marina Okada Imóveis")],
    "imobiliaria cedro": [PlaceCandidate("sandbox-place-cedro", "Cedro Imóveis")],
    "andre kato": [PlaceCandidate("sandbox-place-kato", "A. Kato Consultoria")],
}


class FakePlaces:
    calls_google = False

    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(self, query: str) -> list[PlaceCandidate]:
        from app.domains.prospecting.files import fold  # noqa: PLC0415 - fixture key only

        self.queries.append(query)
        key = fold(query.split(" corretor", maxsplit=1)[0].split(" imoveis", maxsplit=1)[0])
        return list(FIXTURE.get(key, []))
