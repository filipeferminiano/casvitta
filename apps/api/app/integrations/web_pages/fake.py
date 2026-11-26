"""Sandbox websites: a fixed fixture, no network. Default outside production."""

from __future__ import annotations

from app.integrations.web_pages.port import WebPage

FIXTURE: dict[str, WebPage] = {
    "https://imobcedro.com.br/": WebPage(
        "https://imobcedro.com.br/",
        "Imobiliária Cedro · Tatuapé · Fale conosco",
        ["https://imobcedro.com.br/contato"],
    ),
    "https://imobcedro.com.br/contato": WebPage(
        "https://imobcedro.com.br/contato",
        "Imobiliária Cedro Ltda · CRECI 28.115-J · Rua Tuiuti, São Paulo",
        [],
    ),
}


class FakeWebPages:
    calls_internet = False

    def __init__(self, pages: dict[str, WebPage] | None = None) -> None:
        self.pages = FIXTURE if pages is None else pages
        self.fetched: list[str] = []

    async def fetch(self, url: str) -> WebPage | None:
        self.fetched.append(url)
        return self.pages.get(url)
