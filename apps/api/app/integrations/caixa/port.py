"""Caixa's official sale lists ("Imóveis CAIXA"): the daily list file and property detail pages.

Only the files Caixa publishes for download and the detail page of a listed property. Never the
search pages, never photos. The real adapter obeys robots.txt, identifies itself, makes one
request at a time with at least CAIXA_REQUEST_INTERVAL_SECONDS between them, and stops on any
block (403, 429, captcha): blocks are never worked around.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.integrations.base import IntegrationError

BASE_URL = "https://venda-imoveis.caixa.gov.br"
LIST_URL = f"{BASE_URL}/listaweb/Lista_imoveis_geral.csv"  # every UF in one file


def detail_url(external_id: str) -> str:
    return f"{BASE_URL}/sistema/detalhe-imovel.asp?hdnimovel={external_id}"


class CaixaBlocked(IntegrationError):
    """The portal refused automated access (403, 429, captcha) or robots.txt disallows it."""

    def __init__(self, detail: str) -> None:
        super().__init__("da CAIXA", detail)


@dataclass(frozen=True, slots=True)
class RawList:
    data: bytes
    last_modified: str | None


class CaixaSource(Protocol):
    calls_internet: bool
    is_demo: bool  # fixture data: listings are flagged is_demo (CLAUDE.md rule 7)

    async def sale_list(self) -> RawList:
        """Today's full list (all UFs)."""
        ...

    async def detail_page(self, external_id: str) -> str | None:
        """The property's detail page HTML; None when it no longer exists."""
        ...

    async def aclose(self) -> None: ...
