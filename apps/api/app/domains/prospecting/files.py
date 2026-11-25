"""Reading an import file (CSV or XLSX) into header + rows of strings, and guessing the mapping.

Nothing here touches the database. Values stay strings; normalisation happens in the importer.
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime

from app.core.errors import AppError

# Fields the import understands. "name" and "creci" are required.
TARGETS = (
    "name",
    "creci",
    "creci_uf",
    "kind",
    "creci_status",
    "email",
    "phone",
    "phone_2",
    "city",
    "neighborhoods",
    "cnpj",
    "agency_name",
    "registered_year",
    "team_size",
)
REQUIRED = ("name", "creci", "creci_status", "city")
# "city" is not required when staff confirm the whole list is from São Paulo.
REQUIRED_UNLESS_ALL_SP = ("city",)
_EMAILISH = re.compile(r"@")
_PHONEISH = re.compile(r"\d[\d\s().-]{7,}\d")

_HINTS: dict[str, tuple[str, ...]] = {
    "name": ("nome", "nome completo", "corretor", "razao social", "name"),
    "creci": (
        "creci",
        "n creci",
        "no creci",
        "numero creci",
        "numero do creci",
        "inscricao",
        "registro",
        "n inscricao",
    ),
    "creci_uf": ("uf", "estado", "creci uf", "uf creci"),
    "kind": ("tipo", "pf/pj", "pessoa", "tipo pessoa"),
    "creci_status": ("situacao", "status", "situacao creci"),
    "email": ("email", "e-mail", "e mail"),
    "phone": ("telefone", "celular", "fone", "whatsapp", "telefone 1"),
    "phone_2": ("telefone 2", "telefone comercial", "fone 2"),
    "city": ("cidade", "municipio"),
    "neighborhoods": ("bairro", "bairros", "regiao", "regioes"),
    "cnpj": ("cnpj",),
    "agency_name": ("imobiliaria", "empresa", "agencia"),
    "registered_year": ("ano", "inscrito desde", "data inscricao", "data de inscricao", "desde"),
    "team_size": ("corretores", "equipe", "n corretores"),
}


@dataclass(frozen=True, slots=True)
class ParsedFile:
    header: list[str]
    rows: list[list[str]]


def fold(value: str) -> str:
    """Lowercase, no accents, single spaces: "Situação  CRECI" -> "situacao creci"."""
    text = unicodedata.normalize("NFKD", value or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(text.replace("_", " ").replace(".", " ").lower().split())


def _cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _read_csv(data: bytes) -> list[list[str]]:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:  # pragma: no cover - cp1252 decodes almost anything
        raise AppError("prospecting.import_file_unreadable", status_code=422)
    sample = text[:4096]
    try:
        dialect: type[csv.Dialect] | csv.Dialect = csv.Sniffer().sniff(sample, delimiters=";,\t|")
    except csv.Error:
        dialect = csv.excel
    return [[c.strip() for c in row] for row in csv.reader(io.StringIO(text), dialect)]


def _read_xlsx(data: bytes) -> list[list[str]]:
    from openpyxl import load_workbook  # noqa: PLC0415 - only for XLSX uploads

    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # zip or XML errors: not a workbook
        raise AppError("prospecting.import_file_unreadable", status_code=422) from exc
    sheet = workbook.worksheets[0]
    rows = [[_cell(v) for v in row] for row in sheet.iter_rows(values_only=True)]
    workbook.close()
    return rows


def read_file(name: str, data: bytes, max_rows: int) -> ParsedFile:
    lower = name.lower()
    if lower.endswith(".xlsx"):
        rows = _read_xlsx(data)
    elif lower.endswith((".csv", ".txt")):
        rows = _read_csv(data)
    else:
        raise AppError("prospecting.import_file_type", status_code=422)
    rows = [r for r in rows if any(c for c in r)]
    if len(rows) < 2:
        raise AppError("prospecting.import_file_empty", status_code=422)
    header = [h.strip() or f"Coluna {i + 1}" for i, h in enumerate(rows[0])]
    if len(set(header)) != len(header):
        raise AppError("prospecting.import_duplicate_headers", status_code=422)
    body = rows[1:]
    if len(body) > max_rows:
        raise AppError("prospecting.import_too_many_rows", status_code=422, max=max_rows)
    width = len(header)
    return ParsedFile(header, [(r + [""] * width)[:width] for r in body])


def suggest_mapping(header: list[str]) -> dict[str, str]:
    """target -> column, by header name. Each column is used once; exact hints win."""
    folded = {column: fold(column) for column in header}
    mapping: dict[str, str] = {}
    used: set[str] = set()
    for exact in (True, False):
        for target in TARGETS:
            if target in mapping:
                continue
            for column, name in folded.items():
                if column in used:
                    continue
                hints = _HINTS[target]
                hit = name in hints if exact else any(name.startswith(h) for h in hints)
                if hit:
                    mapping[target] = column
                    used.add(column)
                    break
    return mapping


def masked_sample(value: str) -> str:
    """An example for the column mapper that never shows a contact value in full."""
    text = value.strip()[:60]
    if _EMAILISH.search(text):
        local = text.partition("@")[0]
        return f"{local[:1]}····@…"
    if _PHONEISH.fullmatch(text):
        digits = re.sub(r"\D", "", text)
        return f"{digits[:2]} {digits[2:3]}····-··{digits[-2:]}"
    return text


def samples(parsed: ParsedFile) -> dict[str, str]:
    out: dict[str, str] = {}
    for index, column in enumerate(parsed.header):
        value = next((row[index] for row in parsed.rows[:50] if row[index].strip()), "")
        out[column] = masked_sample(value)
    return out
