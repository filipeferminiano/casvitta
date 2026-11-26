"""CRECI numbers in prospect records: parsing what lists contain and the canonical form.

Lists write the same registration many ways: "214.583-F", "CRECI-SP 214583F", "214583",
"28.115-J". The canonical stored form is digits + "-" + kind letter ("214583-F"); the display form
is "CRECI-SP 214.583-F". PF and PJ numbers are separate series, so the letter is part of the key.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import overload

from app.domains.prospecting.models import ProspectKind

UFS = frozenset(
    "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()  # noqa: SIM905
)
_PATTERN = re.compile(
    r"^\s*(?:CRECI\s*[-/ ]?\s*(?P<uf>[A-Z]{2})?\s*)?"
    r"(?P<digits>\d{1,3}(?:\.?\d{3})?)\s*[-/ ]?\s*(?P<kind>[FJ])?\s*$",
    re.IGNORECASE,
)
MIN_DIGITS = 3
MAX_DIGITS = 6


@dataclass(frozen=True, slots=True)
class ParsedCreci:
    number: str  # canonical "214583-F"
    kind: ProspectKind
    uf: str | None  # when the value itself carries it ("CRECI-SP ...")


def parse_creci(value: str, kind_hint: ProspectKind | None = None) -> ParsedCreci | None:
    """None when the value is not a CRECI number (the "CRECI inválido" bucket)."""
    match = _PATTERN.match(value or "")
    if not match:
        return None
    digits = match.group("digits").replace(".", "")
    if not MIN_DIGITS <= len(digits) <= MAX_DIGITS or set(digits) == {"0"}:
        return None
    letter = (match.group("kind") or "").upper()
    if letter:
        kind = ProspectKind.PJ if letter == "J" else ProspectKind.PF
        if kind_hint is not None and kind_hint != kind:
            return None  # "PJ" in the type column but an F registration: ask a person
    elif kind_hint is not None:
        kind = kind_hint
    else:
        kind = ProspectKind.PF
    uf = match.group("uf")
    return ParsedCreci(
        number=f"{int(digits)}-{'J' if kind == ProspectKind.PJ else 'F'}",
        kind=kind,
        uf=uf.upper() if uf else None,
    )


@overload
def display_creci(uf: str, number: str) -> str: ...
@overload
def display_creci(uf: str, number: None) -> None: ...
@overload
def display_creci(uf: str, number: str | None) -> str | None: ...


def display_creci(uf: str, number: str | None) -> str | None:
    """("SP", "214583-F") -> "CRECI-SP 214.583-F". None while the CRECI is pending."""
    if number is None:
        return None
    digits, _, letter = number.partition("-")
    grouped = f"{int(digits):,}".replace(",", ".")
    return f"CRECI-{uf} {grouped}-{letter}"
