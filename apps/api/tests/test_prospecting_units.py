"""Prospecting building blocks: CRECI parsing, mapping guesses, crypto, consent rules, isolation."""

from __future__ import annotations

import ast
import importlib.util
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import CipherError, FieldCipher
from app.core.errors import AppError
from app.core.settings import Settings
from app.domains.prospecting import consent, ddl
from app.domains.prospecting.contacts import add_contact_point, is_mobile, normalize_email
from app.domains.prospecting.creci import display_creci, parse_creci
from app.domains.prospecting.files import read_file, suggest_mapping
from app.domains.prospecting.models import (
    ConsentSource,
    ConsentStatus,
    Prospect,
    ProspectChannel,
    ProspectConsent,
    ProspectCreciStatus,
    ProspectKind,
    ProspectStatus,
    ProspectSuppression,
)

PACKAGE = Path(__file__).resolve().parents[1] / "app" / "domains" / "prospecting"
MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "versions"
    / "20261125_0027_prospecting_core_and_import.py"
)


@pytest.mark.parametrize(
    ("value", "hint", "number", "kind"),
    [
        ("214.583-F", None, "214583-F", ProspectKind.PF),
        ("CRECI-SP 214583F", None, "214583-F", ProspectKind.PF),
        ("214583", None, "214583-F", ProspectKind.PF),
        ("28.115-J", None, "28115-J", ProspectKind.PJ),
        ("28115", ProspectKind.PJ, "28115-J", ProspectKind.PJ),
        ("012.345-F", None, "12345-F", ProspectKind.PF),
    ],
)
def test_parse_creci(
    value: str, hint: ProspectKind | None, number: str, kind: ProspectKind
) -> None:
    parsed = parse_creci(value, hint)
    assert parsed is not None and parsed.number == number and parsed.kind == kind


@pytest.mark.parametrize("value", ["", "abc", "12", "1234567", "000.000-F", "214.583-X"])
def test_parse_creci_refuses(value: str) -> None:
    assert parse_creci(value) is None


def test_parse_creci_kind_conflict_goes_to_a_person() -> None:
    assert parse_creci("214.583-F", ProspectKind.PJ) is None
    assert parse_creci("CRECI-RJ 12.345-F").uf == "RJ"  # type: ignore[union-attr]


def test_display_creci() -> None:
    assert display_creci("SP", "214583-F") == "CRECI-SP 214.583-F"
    assert display_creci("SP", "28115-J") == "CRECI-SP 28.115-J"


def test_mapping_guesses_with_accents_and_second_phone() -> None:
    header = [
        "NOME COMPLETO",
        "Nº CRECI",
        "Situação",
        "Telefone",
        "Telefone 2",
        "Município",
        "Bairro",
    ]
    assert suggest_mapping(header) == {
        "name": "NOME COMPLETO",
        "creci": "Nº CRECI",
        "creci_status": "Situação",
        "phone": "Telefone",
        "phone_2": "Telefone 2",
        "city": "Município",
        "neighborhoods": "Bairro",
    }


def test_read_file_errors() -> None:
    with pytest.raises(AppError, match="import_file_type"):
        read_file("lista.pdf", b"x", 10)
    with pytest.raises(AppError, match="import_file_empty"):
        read_file("lista.csv", b"Nome;CRECI\n", 10)
    with pytest.raises(AppError, match="import_too_many_rows"):
        read_file("lista.csv", b"Nome;CRECI\na;1\nb;2\n", 1)
    parsed = read_file("lista.csv", "Nome;CRECI\nJoão;123.456\n".encode("cp1252"), 10)
    assert parsed.rows == [["João", "123.456"]]


def test_contact_normalisation() -> None:
    assert normalize_email(" Ana@Exemplo.COM ") == "ana@exemplo.com"
    assert normalize_email("sem-arroba") is None
    assert is_mobile("+5511927408912") and not is_mobile("+551133334418")


def test_cipher_round_trip_and_tamper() -> None:
    cipher = FieldCipher.from_settings(Settings())
    blob = cipher.encrypt("ana@exemplo.com")
    assert b"ana" not in blob and cipher.decrypt(blob) == "ana@exemplo.com"
    assert cipher.encrypt("x") != cipher.encrypt("x")  # random nonce
    assert cipher.blind_index("email", "x") == cipher.blind_index("email", "x")
    with pytest.raises(CipherError):
        cipher.decrypt(blob[:-1] + bytes([blob[-1] ^ 1]))


def test_production_needs_real_keys() -> None:
    with pytest.raises(ValueError, match="PROSPECT_DATA_KEY"):
        Settings(
            app_env="production",
            jwt_secret="x" * 40,
            backoffice_modules=["prospecting"],
            prospect_data_key=None,
        )


def test_migration_keeps_the_ddl_copy() -> None:
    spec = importlib.util.spec_from_file_location("m0027", MIGRATION)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.LOCK_FUNCTION == ddl.LOCK_FUNCTION
    assert module.HYPOTHESES == ddl.HYPOTHESES


def test_prospecting_never_imports_the_broker_crm() -> None:
    """Prospects are Casvitta's own records: no reads of brokers' contacts or conversations."""
    forbidden = ("app.domains.contacts", "app.domains.conversations", "app.domains.appointments")
    for path in PACKAGE.rglob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            names = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else []
            )
            for name in names:
                assert not name.startswith(forbidden), f"{path.name} imports {name}"


# ------------------------------------------------------------------ consent rules


async def _prospect(session: AsyncSession) -> Prospect:
    prospect = Prospect(
        kind=ProspectKind.PF,
        name="Marina Okada",
        creci_uf="SP",
        creci_number=f"{uuid.uuid4().int % 900000 + 100000}-F",
        creci_status=ProspectCreciStatus.ACTIVE,
        neighborhoods=[],
    )
    session.add(prospect)
    await session.flush()
    return prospect


async def test_whatsapp_opt_in_needs_a_valid_source_and_full_proof(session: AsyncSession) -> None:
    prospect = await _prospect(session)
    proof = {
        "who": "Marina Okada",
        "when": "2026-11-25T13:02:00-03:00",
        "where": "casvitta.com.br/para-corretores/whatsapp",
        "text_shown": "Quero receber mensagens da Casvitta no WhatsApp.",
    }
    with pytest.raises(AppError, match="opt_in_source_invalid"):
        await consent.grant_opt_in(
            session, prospect, ProspectChannel.WHATSAPP, ConsentSource.IMPORT, proof, None
        )
    with pytest.raises(AppError, match="opt_in_proof_missing"):
        await consent.grant_opt_in(
            session,
            prospect,
            ProspectChannel.WHATSAPP,
            ConsentSource.EMAIL_LINK,
            {**proof, "text_shown": ""},
            None,
        )
    granted = await consent.grant_opt_in(
        session, prospect, ProspectChannel.WHATSAPP, ConsentSource.EMAIL_LINK, proof, None
    )
    assert granted.status == ConsentStatus.GRANTED and granted.proof == proof


async def test_channel_opt_out_and_full_suppression(session: AsyncSession) -> None:
    cipher = FieldCipher.from_settings(Settings())
    prospect = await _prospect(session)
    await add_contact_point(
        session, cipher, prospect.id, ProspectChannel.EMAIL, "m@exemplo.com", source="test"
    )
    await add_contact_point(
        session, cipher, prospect.id, ProspectChannel.PHONE, "+5511987654342", source="test"
    )
    await session.flush()

    await consent.revoke_channel(
        session, prospect, ProspectChannel.EMAIL, ConsentSource.BOUNCE, None, "Hard bounce"
    )
    await session.flush()
    email = (
        await session.execute(
            select(ProspectConsent).where(ProspectConsent.prospect_id == prospect.id)
        )
    ).scalar_one()
    assert email.status == ConsentStatus.REVOKED and email.revoked_source == ConsentSource.BOUNCE
    assert prospect.suppressed_at is None  # only the channel

    await consent.suppress_prospect(
        session, prospect, ConsentSource.WHATSAPP_STOP, None, "Respondeu SAIR"
    )
    await session.flush()
    assert prospect.status == ProspectStatus.SUPPRESSED and prospect.suppressed_at is not None
    rows = list(
        (
            await session.execute(
                select(ProspectSuppression).where(ProspectSuppression.prospect_id == prospect.id)
            )
        ).scalars()
    )
    assert any(r.creci_number == prospect.creci_number and r.channel is None for r in rows)
    assert await consent.suppressed_crecis(session, {("SP", prospect.creci_number)}) == {
        ("SP", prospect.creci_number)
    }
    with pytest.raises(AppError, match="suppressed"):
        await consent.grant_opt_in(
            session,
            prospect,
            ProspectChannel.WHATSAPP,
            ConsentSource.PHONE_REQUEST,
            {"who": "a", "when": "b", "where": "c", "text_shown": "d"},
            None,
        )
