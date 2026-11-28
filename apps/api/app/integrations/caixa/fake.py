"""Sandbox adapter: a fictitious list and detail pages in Caixa's layout (fixtures/).

Streets and buildings match the demo market seed (app/scripts/seed_market_demo.py), so matching
and valuation run end to end in development. Every listing it produces is flagged is_demo.
"""

from __future__ import annotations

from pathlib import Path

from app.integrations.caixa.port import RawList

FIXTURES = Path(__file__).parent / "fixtures"


class FakeCaixa:
    calls_internet = False
    is_demo = True

    def __init__(
        self, list_data: bytes | None = None, details: dict[str, str] | None = None
    ) -> None:
        self.list_data = list_data or (FIXTURES / "lista_demonstrativa.csv").read_bytes()
        self.details = (
            details
            if details is not None
            else {
                p.stem.removeprefix("detalhe_"): p.read_text(encoding="utf-8")
                for p in FIXTURES.glob("detalhe_*.html")
            }
        )
        self.detail_calls: list[str] = []

    async def sale_list(self) -> RawList:
        return RawList(self.list_data, "Fri, 27 Nov 2026 01:00:56 GMT")

    async def detail_page(self, external_id: str) -> str | None:
        self.detail_calls.append(external_id)
        return self.details.get(external_id)

    async def aclose(self) -> None:
        return None
