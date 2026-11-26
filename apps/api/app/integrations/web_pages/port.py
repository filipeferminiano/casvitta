"""Reading a company's own public website (prospecting: the CRECI number it publishes).

Only the company's own site, found from the domain of the e-mail it registered at Receita. Never
the listing portals (ZAP, Viva Real, OLX, QuintoAndar, Imovelweb) and never CRECI-SP's search.
The real adapter obeys robots.txt, identifies itself, waits between requests to the same host and
reads at most a few pages per site.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class WebPage:
    url: str  # after redirects
    text: str  # visible text, tags stripped
    links: list[str]  # absolute URLs on the same site


class WebPagesPort(Protocol):
    calls_internet: bool  # False for the sandbox

    async def fetch(self, url: str) -> WebPage | None:
        """None when robots.txt forbids it, or the page is missing, too big or not HTML."""
        ...
