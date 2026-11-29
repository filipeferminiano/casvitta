"""Agency names and CRECI-J as portals print them → PJ prospects (CLAUDE.md §8.4 matching).

CRECI-J first (digits, São Paulo), then the normalized name when exactly one PJ prospect has it.
Ambiguous or unknown agencies stay unmatched (never auto-merged); SUP-2 counts them and a later
step offers them as new prospects.
"""

from __future__ import annotations

import re
import uuid
from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.prospecting.models import Prospect, ProspectKind
from app.integrations.itbi.layouts import normalize_text

NOISE = {
    "IMOBILIARIA",
    "IMOVEIS",
    "IMOVEL",
    "NEGOCIOS",
    "IMOBILIARIOS",
    "CONSULTORIA",
    "LTDA",
    "ME",
    "EIRELI",
    "EPP",
    "SA",
    "S",
    "A",
    "E",
    "DE",
    "DA",
    "DO",
    "CRECI",
    "J",
}


def agency_key(name: str | None) -> str:
    """'Imobiliária Cedro Ltda.' → 'CEDRO'."""
    words = re.sub(r"[^A-Z0-9 ]", " ", normalize_text(name)).split()
    kept = [w for w in words if w not in NOISE and not w.isdigit()]
    return " ".join(kept)


def creci_digits(value: str | None) -> str | None:
    digits = re.sub(r"\D", "", value or "")
    return digits.lstrip("0") or None


@dataclass(frozen=True, slots=True)
class AgencyMatch:
    prospect_id: uuid.UUID | None
    how: str  # creci, name, ambiguous, none


@dataclass(slots=True)
class AgencyIndex:
    by_creci: dict[str, uuid.UUID] = field(default_factory=dict)
    by_name: dict[str, list[uuid.UUID]] = field(default_factory=dict)

    @classmethod
    async def load(cls, session: AsyncSession) -> AgencyIndex:
        index = cls()
        names: dict[str, list[uuid.UUID]] = defaultdict(list)
        for prospect_id, name, agency_name, number, uf in await session.execute(
            select(
                Prospect.id,
                Prospect.name,
                Prospect.agency_name,
                Prospect.creci_number,
                Prospect.creci_uf,
            ).where(Prospect.kind == ProspectKind.PJ, Prospect.is_demo.is_(False))
        ):
            digits = creci_digits(number)
            if digits and uf == "SP":
                index.by_creci.setdefault(digits, prospect_id)
            for key in {agency_key(name), agency_key(agency_name)} - {""}:
                names[key].append(prospect_id)
        index.by_name = dict(names)
        return index

    def match(self, name: str | None, creci: str | None) -> AgencyMatch:
        digits = creci_digits(creci)
        if digits and digits in self.by_creci:
            return AgencyMatch(self.by_creci[digits], "creci")
        found = self.by_name.get(agency_key(name), []) if name else []
        if len(set(found)) == 1:
            return AgencyMatch(found[0], "name")
        return AgencyMatch(None, "ambiguous" if found else "none")
