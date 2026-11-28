"""Parsers for Caixa's sale list (CSV) and property detail page (HTML). Pure functions.

List format (research/caixa/SOURCES.md): ISO-8859-1, ";" separator, no quoting, values padded
with spaces; blank line, preamble with "Data de geração", header, blank line, data. Money in
Brazilian format ("136.584,86"); the discount uses a dot decimal ("37.06"). "Descrição" is free
text holding type, areas ("0.00" = not informed), bedrooms and parking.

Personal data: the lists carry none. The detail page names the auctioneer ("Leiloeiro(a)"); that
field is never read.
"""

from __future__ import annotations

import html as html_lib
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from app.core.time import TZ


class CaixaFormatError(ValueError):
    """The file no longer has the layout the parser knows; nothing is applied."""


class SaleModality(StrEnum):
    DIRECT_ONLINE = "direct_online"  # Venda Direta Online
    ONLINE = "online"  # Venda Online
    OPEN_BID = "open_bid"  # Licitação Aberta
    AUCTION_SFI = "auction_sfi"  # Leilão SFI (list price = 1st-auction minimum)
    OTHER = "other"


class BankPropertyType(StrEnum):
    APARTMENT = "apartment"
    HOUSE = "house"
    LAND = "land"
    COMMERCIAL = "commercial"
    RURAL = "rural"
    OTHER = "other"


HEADER = [
    "N° do imóvel",
    "UF",
    "Cidade",
    "Bairro",
    "Endereço",
    "Preço",
    "Valor de avaliação",
    "Desconto",
    "Financiamento",
    "Descrição",
    "Modalidade de venda",
    "Link de acesso",
]
MODALITIES = {
    "Venda Direta Online": SaleModality.DIRECT_ONLINE,
    "Venda Online": SaleModality.ONLINE,
    "Licitação Aberta": SaleModality.OPEN_BID,
    "Leilão SFI - Edital Único": SaleModality.AUCTION_SFI,
    "1º Leilão SFI": SaleModality.AUCTION_SFI,
    "2º Leilão SFI": SaleModality.AUCTION_SFI,
}
TYPES = {
    "Apartamento": BankPropertyType.APARTMENT,
    "Casa": BankPropertyType.HOUSE,
    "Sobrado": BankPropertyType.HOUSE,
    "Terreno": BankPropertyType.LAND,
    "Gleba": BankPropertyType.LAND,
    "Gleba Urbana": BankPropertyType.LAND,
    "Prédio": BankPropertyType.COMMERCIAL,
    "Comercial": BankPropertyType.COMMERCIAL,
    "Loja": BankPropertyType.COMMERCIAL,
    "Sala": BankPropertyType.COMMERCIAL,
    "Galpão": BankPropertyType.COMMERCIAL,
    "Imóvel rural": BankPropertyType.RURAL,
}
_AREA = {
    "total": re.compile(r"([\d.]+)\s+de área total", re.I),
    "private": re.compile(r"([\d.]+)\s+de área privativa", re.I),
    "land": re.compile(r"([\d.]+)\s+de área do terreno", re.I),
}
_BEDROOMS = re.compile(r"(\d+)\s+qto\(s\)", re.I)
_PARKING = re.compile(r"(\d+)\s+vaga\(s\)", re.I)
_NUMBER = re.compile(r",\s*N\.?\s*([0-9]+)", re.I)
_PII = re.compile(
    r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b|\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b"
    r"|\b(CPF|CNPJ|MUTUARI[OA]|DEVEDOR)\b",
    re.I,
)
# Apartment "área total" ÷ "área privativa" outside this range is not trusted (median 1,39).
AREA_RATIO_RANGE = (Decimal("1.0"), Decimal("2.5"))


@dataclass(frozen=True, slots=True)
class CaixaRow:
    external_id: str
    uf: str
    city: str
    neighborhood_raw: str | None
    address_raw: str
    street_raw: str | None
    street_number: int | None
    price_cents: int
    appraisal_cents: int
    discount_pct: Decimal | None
    financing_accepted: bool | None
    description_raw: str
    property_type: BankPropertyType
    property_type_raw: str
    modality: SaleModality
    modality_raw: str
    area_total_m2: Decimal | None
    area_private_m2: Decimal | None
    area_land_m2: Decimal | None
    bedrooms: int | None
    parking: int | None
    detail_url: str

    @property
    def area_suspect(self) -> bool:
        if self.property_type != BankPropertyType.APARTMENT:
            return False
        if not (self.area_total_m2 and self.area_private_m2):
            return False
        ratio = self.area_total_m2 / self.area_private_m2
        return not (AREA_RATIO_RANGE[0] <= ratio <= AREA_RATIO_RANGE[1])

    @property
    def area_for_valuation_m2(self) -> Decimal | None:
        """The area the ITBI estimate multiplies. ITBI's built area is the IPTU area with common
        areas, so apartments use "área total" (median ITBI ÷ total = 0,94 in the same building;
        ÷ privativa = 1,36). Houses use the larger of the two. None when the area is suspect."""
        if self.area_suspect:
            return None
        if self.property_type == BankPropertyType.APARTMENT:
            return self.area_total_m2 or self.area_private_m2
        values = [a for a in (self.area_total_m2, self.area_private_m2) if a]
        return max(values) if values else None


@dataclass(frozen=True, slots=True)
class CaixaList:
    generated_on: date | None
    rows: list[CaixaRow]
    skipped_lines: int
    pii_lines: int  # lines whose free text looked like personal data (expected 0)


def money_cents(text: str) -> int | None:
    text = text.strip()
    if not text:
        return None
    try:
        return int(Decimal(text.replace(".", "").replace(",", ".")) * 100)
    except InvalidOperation:
        return None


def _decimal(text: str) -> Decimal | None:
    try:
        return Decimal(text.strip().rstrip(".")) if text.strip() else None
    except InvalidOperation:
        return None


def _area(desc: str, key: str) -> Decimal | None:
    match = _AREA[key].search(desc)
    value = _decimal(match.group(1)) if match else None
    return value if value and value > 0 else None  # "0.00" means not informed


def _int(pattern: re.Pattern[str], text: str) -> int | None:
    match = pattern.search(text)
    return int(match.group(1)) if match else None


def looks_personal(row: CaixaRow) -> bool:
    """CPF/CNPJ patterns or debtor words in the free text: such a row is never stored."""
    return bool(
        _PII.search(" ".join((row.neighborhood_raw or "", row.address_raw, row.description_raw)))
    )


def parse_list(data: bytes) -> CaixaList:
    lines = data.decode("latin-1").splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if "Lista de Im" in line)
    except StopIteration as exc:
        raise CaixaFormatError("preamble not found") from exc
    preamble = [c.strip() for c in lines[start].split(";")]
    generated = None
    if len(preamble) > 3 and re.fullmatch(r"\d{2}/\d{2}/\d{4}", preamble[3]):
        generated = datetime.strptime(preamble[3], "%d/%m/%Y").replace(tzinfo=TZ).date()
    header = [c.strip() for c in lines[start + 1].split(";")] if len(lines) > start + 1 else []
    if header != HEADER:
        raise CaixaFormatError(f"unexpected header: {header}")
    rows: list[CaixaRow] = []
    skipped = pii = 0
    for line in lines[start + 2 :]:
        if not line.strip():
            continue
        cells = [c.strip() for c in line.split(";")]
        row = _row(cells) if len(cells) == len(HEADER) else None
        if row is None:
            skipped += 1
            continue
        if looks_personal(row):
            pii += 1
        rows.append(row)
    return CaixaList(generated, rows, skipped, pii)


def _row(cells: list[str]) -> CaixaRow | None:
    (ext_id, uf, city, hood, address, price, appraisal, discount, fin, desc, modality, link) = cells
    price_cents, appraisal_cents = money_cents(price), money_cents(appraisal)
    if not ext_id.isdigit() or price_cents is None or appraisal_cents is None or not link:
        return None
    type_raw = desc.split(",")[0].strip()
    return CaixaRow(
        external_id=ext_id,
        uf=uf.upper(),
        city=city,
        neighborhood_raw=hood or None,
        address_raw=address,
        street_raw=address.split(",")[0].strip() or None,
        street_number=_int(_NUMBER, address),
        price_cents=price_cents,
        appraisal_cents=appraisal_cents,
        discount_pct=_decimal(discount),
        financing_accepted={"Sim": True, "Não": False}.get(fin),
        description_raw=desc,
        property_type=TYPES.get(type_raw, BankPropertyType.OTHER),
        property_type_raw=type_raw,
        modality=MODALITIES.get(modality, SaleModality.OTHER),
        modality_raw=modality,
        area_total_m2=_area(desc, "total"),
        area_private_m2=_area(desc, "private"),
        area_land_m2=_area(desc, "land"),
        bedrooms=_int(_BEDROOMS, desc),
        parking=_int(_PARKING, desc),
        detail_url=link,
    )


# --- detail page -----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SaleEvent:
    label: str  # "1º Leilão", "2º Leilão", "Licitação Aberta"
    starts_at: datetime  # America/Sao_Paulo


@dataclass(frozen=True, slots=True)
class CaixaDetail:
    min_price_cents: int | None  # single minimum (sales, licitações)
    min_price_1st_cents: int | None  # Leilão SFI
    min_price_2nd_cents: int | None  # Leilão SFI
    events: list[SaleEvent] = field(default_factory=list)
    edital_url: str | None = None
    has_registry_pdf: bool = False
    cep: str | None = None
    municipal_registration: str | None = None  # IPTU registration (SQL in São Paulo)
    failed_auctions_registered: bool | None = None
    payment_informed: bool = False  # False: FGTS / cash-only stay "Não informado"
    accepts_fgts: bool = False
    accepts_financing: bool = False
    cash_only: bool = False
    condo_debt_rule: str | None = None  # who pays condomínio debts (no amounts are published)
    tax_debt_rule: str | None = None
    photo_count: int = 0


def _page_text(raw: str) -> str:
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    text = html_lib.unescape(re.sub(r"(?s)<[^>]+>", "\n", text))
    return re.sub(r"\n\s*\n+", "\n", text)


def _labelled(text: str, label: str) -> str | None:
    match = re.search(rf"\n\s*{re.escape(label)}:\s*\n?\s*([^\n]+)", text)
    return match.group(1).strip() if match else None


def _price(text: str | None) -> int | None:
    match = re.search(r"R\$\s*([\d.]+,\d{2})", text or "")
    return money_cents(match.group(1)) if match else None


def parse_detail(raw: str, base_url: str) -> CaixaDetail:
    text = _page_text(raw)
    events = [
        SaleEvent(
            label=label.strip(),
            starts_at=datetime.strptime(f"{day} {time}", "%d/%m/%Y %Hh%M").replace(tzinfo=TZ),
        )
        for label, day, time in re.findall(
            r"Data d[oa] ([^\n]+?) - (\d{2}/\d{2}/\d{4}) - (\d{2}h\d{2})", text
        )
    ]
    edital = re.search(r"ExibeDoc\('(/editais/(?!matricula/)[^']+\.pdf)'\)", raw, re.I)
    cep = re.search(r"CEP: ?(\d{5})-?(\d{3})", text)
    pay = re.search(r"FORMAS DE PAGAMENTO ACEITAS:\s*\n(.+?)\nREGRAS PARA PAGAMENTO", text, re.S)
    pay_text = " ".join(pay.group(1).split()) if pay else ""
    condo = re.search(r"Condomínio:\s*([^\n]+)", text)
    tax = re.search(r"Tributos:\s*([^\n]+)", text)
    failed = _labelled(text, "Averbação dos leilões negativos")
    return CaixaDetail(
        min_price_cents=_price(_labelled(text, "Valor mínimo de venda")),
        min_price_1st_cents=_price(_labelled(text, "Valor mínimo de venda 1º Leilão")),
        min_price_2nd_cents=_price(_labelled(text, "Valor mínimo de venda 2º Leilão")),
        events=events,
        edital_url=f"{base_url}{edital.group(1)}" if edital else None,
        has_registry_pdf=bool(re.search(r"/editais/matricula/[A-Z]{2}/\d+\.pdf", raw)),
        cep=f"{cep.group(1)}{cep.group(2)}" if cep else None,
        municipal_registration=_labelled(text, "Inscrição imobiliária"),
        failed_auctions_registered=None if failed is None else failed.lower() == "averbado",
        payment_informed=bool(pay_text),
        accepts_fgts="FGTS" in pay_text,
        accepts_financing="financiamento" in pay_text.lower(),
        cash_only="Exclusivamente à vista" in pay_text,
        condo_debt_rule=condo.group(1).strip() if condo else None,
        tax_debt_rule=tax.group(1).strip() if tax else None,
        photo_count=len(set(re.findall(r"/fotos/F\d+\.jpe?g", raw, re.I))),
    )
