"""CRECI numbers that companies publish on their own websites.

Brokers and agencies must show their CRECI in their advertising, so most agency websites print it
("CRECI 28.115-J"). For a prospect with "CRECI pendente" and a website (the domain of the e-mail it
registered at Receita), this reads the homepage and, if needed, a few "contato" / "sobre" pages,
and stores what it finds as a `creci_candidate` enrichment record with the page it came from.

A candidate is never trusted on its own: it waits in "correspondências para revisar" until a
person checks the number on CRECI-SP's public search (by hand) and confirms it. Only then does the
prospect get its CRECI number and status "active".
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from app.domains.prospecting.creci import parse_creci
from app.domains.prospecting.files import fold
from app.domains.prospecting.models import (
    EnrichmentRecord,
    EnrichmentReview,
    Prospect,
    ProspectKind,
)
from app.integrations.web_pages.port import WebPage, WebPagesPort

FIELD = "creci_candidate"
SOURCE = "website"
MAX_EXTRA_PAGES = 3
_EXTRA_PAGE = re.compile(r"contato|fale|sobre|quem-?somos|empresa|institucional", re.IGNORECASE)
_MENTION = re.compile(
    r"CRECI\s*(?:[-/]?\s*(?P<uf>[A-Z]{2})\b)?\s*(?:2\s*[ªa]\s*regi[aã]o)?\s*"
    r"(?:n[º°o]?\s*\.?)?\s*[:\-–]?\s*"
    r"(?:(?P<pre>[FJ])\s*[-–]?\s*)?"
    r"(?P<digits>\d{1,3}\.\d{3}|\d{3,6})"
    r"(?:\s*[-–/]?\s*(?P<post>[FJ])(?![A-Za-z]))?",
    re.IGNORECASE,
)
_NOISE = {"imoveis", "imobiliaria", "corretor", "corretora", "consultoria", "ltda", "negocios"}
# Confidence stays below the review threshold (0.70) on purpose: always a person's call.
CONFIDENCE_NAME_ON_PAGE = 0.65
CONFIDENCE_DEFAULT = 0.5
SNIPPET = 60


@dataclass(frozen=True, slots=True)
class Candidate:
    number: str  # canonical "28115-J"
    kind: ProspectKind
    snippet: str


def extract(text: str) -> list[Candidate]:
    """CRECI-SP numbers mentioned in a page (other states' registrations are left out)."""
    found: dict[str, Candidate] = {}
    for match in _MENTION.finditer(text):
        uf = (match.group("uf") or "SP").upper()
        if uf != "SP":
            continue
        letter = (match.group("pre") or match.group("post") or "").upper()
        parsed = parse_creci(f"{match.group('digits')}{'-' + letter if letter else ''}")
        if parsed is None or parsed.number in found:
            continue
        start, end = max(0, match.start() - SNIPPET), min(len(text), match.end() + SNIPPET)
        found[parsed.number] = Candidate(
            parsed.number, parsed.kind, " ".join(text[start:end].split())
        )
    return list(found.values())


def best(candidates: list[Candidate], kind: ProspectKind) -> Candidate | None:
    """The company's own registration first (J for a PJ), then the first one mentioned."""
    same = [c for c in candidates if c.kind == kind]
    ordered = same or candidates
    return ordered[0] if ordered else None


def name_on_page(name: str, text: str) -> bool:
    tokens = [t for t in fold(name).split() if len(t) >= 4 and t not in _NOISE]
    page = fold(text)
    return bool(tokens) and any(t in page for t in tokens)


def _extra_pages(page: WebPage) -> list[str]:
    seen: list[str] = []
    for link in page.links:
        path = urlsplit(link).path
        if _EXTRA_PAGE.search(path) and link not in seen and link != page.url:
            seen.append(link)
    return seen[:MAX_EXTRA_PAGES]


async def look_up(web: WebPagesPort, domain: str) -> tuple[list[WebPage], list[str]]:
    """Pages read (homepage first, stopping at the first that mentions a CRECI) and URLs tried."""
    tried: list[str] = []
    home: WebPage | None = None
    for url in (f"https://{domain}/", f"https://www.{domain}/"):
        tried.append(url)
        home = await web.fetch(url)
        if home is not None:
            break
    if home is None:
        return [], tried
    pages = [home]
    if extract(home.text):
        return pages, tried
    for url in _extra_pages(home):
        tried.append(url)
        page = await web.fetch(url)
        if page is None:
            continue
        pages.append(page)
        if extract(page.text):
            break
    return pages, tried


def record_for(
    prospect: Prospect, pages: list[WebPage], tried: list[str], now: datetime
) -> EnrichmentRecord:
    """The candidate found (waiting for review), or a "not found" record so it is not retried."""
    for page in pages:
        candidate = best(extract(page.text), prospect.kind)
        if candidate is None:
            continue
        confidence = (
            CONFIDENCE_NAME_ON_PAGE
            if name_on_page(prospect.name, page.text)
            else CONFIDENCE_DEFAULT
        )
        value: dict[str, Any] = {
            "found": True,
            "number": candidate.number,
            "kind": candidate.kind.value,
            "url": page.url,
            "snippet": candidate.snippet,
        }
        return EnrichmentRecord(
            prospect_id=prospect.id,
            source=SOURCE,
            source_label=urlsplit(page.url).netloc,
            field=FIELD,
            value=value,
            confidence=confidence,
            collected_at=now,
            review_status=EnrichmentReview.AUTO,
        )
    return EnrichmentRecord(
        prospect_id=prospect.id,
        source=SOURCE,
        source_label=urlsplit(tried[0]).netloc if tried else None,
        field=FIELD,
        value={"found": False, "reachable": bool(pages), "tried": tried},
        confidence=1.0,
        collected_at=now,
        review_status=EnrichmentReview.AUTO,
    )
