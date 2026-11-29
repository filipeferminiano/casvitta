"""The supply staff script against the real API app (in process); no network, no Google."""

from __future__ import annotations

import argparse
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.staff.models import StaffRole
from app.integrations.registry import Integrations
from app.scripts import supply_staff
from app.scripts.supply_staff import ApiError, SupplyClient, token_from_link
from tests.staff_helpers import LINK, add_staff, make_client, outbox, staff_settings
from tests.test_supply_targets import MODULES, make_places

STREET_URL = "https://casvitta.com.br/imoveis/venda/sao-paulo/vila-mariana/rua-domingos-de-morais"


@pytest.fixture
async def api(make_session, integrations: Integrations) -> AsyncIterator[AsyncClient]:  # type: ignore[no-untyped-def]
    async with make_client(
        make_session, integrations, staff_settings(backoffice_modules=MODULES)
    ) as client:
        yield client


def ns(**kwargs: object) -> argparse.Namespace:
    return argparse.Namespace(**kwargs)


def test_the_token_comes_from_the_pasted_link() -> None:
    token = "a" * 32
    assert token_from_link(f"https://admin.casvitta.com.br/entrar/confirmar#t={token}\n") == token
    assert token_from_link(token) == token
    with pytest.raises(ValueError):
        token_from_link("https://exemplo.com/")


async def test_login_by_pasted_link_then_manage_targets(  # noqa: PLR0917
    api: AsyncClient,
    integrations: Integrations,
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    await make_places(session)
    staff = await add_staff(session, "ops-script@casvitta.com.br", StaffRole.OPERATIONS)
    client = SupplyClient(api)

    # The script asks for the link from the e-mail; here the fake outbox "is" the e-mail.
    def paste(_prompt: str) -> str:
        match = LINK.search(outbox(integrations).outbox[-1].text)
        assert match
        return f"http://admin.localhost:3000/entrar/confirmar#t={match.group(1)}"

    monkeypatch.setattr("builtins.input", paste)
    assert await supply_staff.run(ns(command="login", email=staff.email), client) == 0
    assert "Signed in as" in capsys.readouterr().out

    await supply_staff.run(
        ns(command="add", street=STREET_URL, reason="pedido", transaction=None), client
    )
    out = capsys.readouterr().out
    assert "is now manual" in out
    target_id = out.split()[1]

    csv_file = tmp_path / "Paginas.csv"
    csv_file.write_text(
        "Top pages,Clicks,Impressions,CTR,Position\n" + STREET_URL + ",30,900,3.3%,4.1\n"
    )
    await supply_staff.run(
        ns(command="import-csv", file=csv_file, period_end="2026-11-28", period_days=28), client
    )
    assert "1 pages imported" in capsys.readouterr().out

    listing_csv = tmp_path / "targets.csv"
    await supply_staff.run(
        ns(command="targets", status=None, gap=True, limit=50, csv=listing_csv), client
    )
    out = capsys.readouterr().out
    assert "Rua Domingos de Morais *" in out and "manual" in out
    assert listing_csv.read_text().startswith("id,street")

    await supply_staff.run(ns(command="pause", target=target_id, reason="sem estoque"), client)
    assert "is now paused" in capsys.readouterr().out
    await supply_staff.run(ns(command="resume", target=target_id, reason="voltou"), client)
    assert "is now active" in capsys.readouterr().out  # 900 impressions ≥ 300

    await supply_staff.run(ns(command="recompute"), client)
    assert "created" in capsys.readouterr().out
    await supply_staff.run(ns(command="status"), client)
    assert "newest CSV day: 2026-11-28" in capsys.readouterr().out


async def test_errors_come_back_with_the_api_message(
    api: AsyncClient, integrations: Integrations, session: AsyncSession
) -> None:
    await make_places(session)
    client = SupplyClient(api)
    with pytest.raises(ApiError) as unsigned:
        await client.targets()
    assert unsigned.value.status == 401

    from tests.staff_helpers import signed_in_as  # noqa: PLC0415

    await signed_in_as(api, integrations, session, StaffRole.OPERATIONS)
    with pytest.raises(ApiError) as unknown:
        await client.add(
            "https://casvitta.com.br/rua/sao-paulo/moema/rua-que-nao-existe", "x y", None
        )
    assert unknown.value.code == "supply_target_page_unknown"


def test_cookies_are_saved_readable_only_by_the_user(tmp_path: Path) -> None:
    path = tmp_path / "staff.cookies"
    jar = supply_staff.load_jar(path)
    supply_staff.save_jar(jar, path)
    assert path.stat().st_mode & 0o777 == 0o600
