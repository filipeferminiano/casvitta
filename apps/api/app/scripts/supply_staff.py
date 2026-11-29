"""Supply targets from the terminal, through the staff API (what BO32 will do on screen).

    cd apps/api
    uv run python -m app.scripts.supply_staff --env prod login voce@casvitta.com.br
    uv run python -m app.scripts.supply_staff --env prod status
    uv run python -m app.scripts.supply_staff --env prod targets --gap --limit 20
    uv run python -m app.scripts.supply_staff --env prod add \
        https://casvitta.com.br/rua/sao-paulo/vila-mariana/rua-domingos-de-morais --reason "..."
    uv run python -m app.scripts.supply_staff --env prod pause 3f2a --reason "..."
    uv run python -m app.scripts.supply_staff --env prod resume 3f2a --reason "..."
    uv run python -m app.scripts.supply_staff --env prod import-csv Paginas.csv \
        --period-end 2026-11-28
    uv run python -m app.scripts.supply_staff --env prod recompute
    uv run python -m app.scripts.supply_staff --env prod logout

Signs in like a person: the API e-mails a link, you paste it here, and the session cookies are
kept in ~/.config/casvitta/ (mode 600) until they expire (STAFF_SESSION_MAX_HOURS). Every action
is audited under your name. Locally, --admin-token (or CASVITTA_ADMIN_TOKEN) works instead,
while ADMIN_TOKEN_ENABLED is on there. Talks only HTTP to the API; imports nothing from app.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import os
import re
import sys
from collections.abc import Callable
from http.cookiejar import MozillaCookieJar
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

ENVS = {
    "local": "http://localhost:3000/api",
    "prod": "https://admin.casvitta.com.br/api",
}
TRANSACTIONS = {"venda": "sale", "aluguel": "rent", "ambos": "both"}
LINK_TOKEN = re.compile(r"[#?&]t=([\w-]{20,200})")
SUPPLY = "/v1/staff/supply"


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code


def token_from_link(text: str) -> str:
    """The sign-in token from the e-mailed link (or the bare token)."""
    text = text.strip()
    match = LINK_TOKEN.search(text)
    if match:
        return match.group(1)
    if re.fullmatch(r"[\w-]{20,200}", text):
        return text
    raise ValueError("this is not a Casvitta sign-in link")


def cookie_file(base_url: str) -> Path:
    host = urlsplit(base_url).netloc.replace(":", "_") or "api"
    return Path.home() / ".config" / "casvitta" / f"staff-{host}.cookies"


def load_jar(path: Path) -> MozillaCookieJar:
    jar = MozillaCookieJar(str(path))
    if path.exists():
        jar.load(ignore_discard=True, ignore_expires=False)
    return jar


def save_jar(jar: MozillaCookieJar, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    jar.save(ignore_discard=True)
    path.chmod(0o600)


class SupplyClient:
    """Thin wrapper over the staff API; one method per action."""

    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http

    async def _call(self, method: str, path: str, **kwargs: Any) -> Any:
        response = await self.http.request(method, path, **kwargs)
        if response.status_code == 401 and not path.startswith("/v1/staff/auth"):
            refreshed = await self.http.post("/v1/staff/auth/refresh")
            if refreshed.status_code == 204:
                response = await self.http.request(method, path, **kwargs)
        if response.status_code >= 400:
            try:
                error = response.json()["error"]
                raise ApiError(response.status_code, error["code"], error["message"])
            except (ValueError, KeyError, TypeError):
                raise ApiError(response.status_code, "http_error", response.text[:200]) from None
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    async def request_link(self, email: str) -> None:
        await self._call("POST", "/v1/staff/auth/email-link", json={"email": email})

    async def confirm(self, token: str) -> None:
        await self._call("POST", "/v1/staff/auth/confirm", json={"token": token})

    async def me(self) -> dict[str, Any]:
        result: dict[str, Any] = await self._call("GET", "/v1/staff/me")
        return result

    async def demand(self) -> dict[str, Any]:
        result: dict[str, Any] = await self._call("GET", f"{SUPPLY}/demand")
        return result

    async def targets(
        self, *, status: str | None = None, gap: bool = False, limit: int = 100
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": limit, "gap": str(gap).lower()}
        if status:
            params["status"] = status
        result: dict[str, Any] = await self._call("GET", f"{SUPPLY}/targets", params=params)
        return result

    async def add(self, street: str, reason: str, transaction: str | None) -> dict[str, Any]:
        body: dict[str, Any] = {"reason": reason}
        if street.startswith(("http://", "https://", "/")):
            body["page_url"] = street
        else:
            body["street_id"] = street
        if transaction:
            body["transaction"] = transaction
        result: dict[str, Any] = await self._call("POST", f"{SUPPLY}/targets", json=body)
        return result

    async def resolve_id(self, prefix: str) -> dict[str, Any]:
        """A target by its id or the start of it (the `targets` listing shows 8 characters)."""
        page = await self.targets(limit=500)
        found = [t for t in page["items"] if t["id"].startswith(prefix.lower())]
        if len(found) != 1:
            raise ApiError(404, "not_found", f"{len(found)} targets start with {prefix!r}")
        target: dict[str, Any] = found[0]
        return target

    async def set_status(self, target_id: str, status: str, reason: str) -> dict[str, Any]:
        result: dict[str, Any] = await self._call(
            "PATCH", f"{SUPPLY}/targets/{target_id}", json={"status": status, "reason": reason}
        )
        return result

    async def import_csv(
        self, path: Path, period_end: str | None, period_days: int
    ) -> dict[str, Any]:
        data: dict[str, Any] = {"period_days": str(period_days)}
        if period_end:
            data["period_end"] = period_end
        content = await asyncio.to_thread(path.read_bytes)
        files = {"file": (path.name, content, "text/csv")}
        result: dict[str, Any] = await self._call(
            "POST", f"{SUPPLY}/demand/csv", files=files, data=data
        )
        return result

    async def recompute(self) -> dict[str, Any]:
        result: dict[str, Any] = await self._call("POST", f"{SUPPLY}/targets/recompute")
        return result


# ------------------------------------------------------------------ output


def short(target_id: str) -> str:
    return target_id[:8]


def target_rows(items: list[dict[str, Any]]) -> list[list[str]]:
    rows = [
        ["id", "street", "neighborhood", "tx", "status", "impr 28d", "pos", "client", "priority"]
    ]
    for t in items:
        rows.append(
            [
                short(t["id"]),
                t["street_name"] + (" *" if t["gap"] else ""),
                t["neighborhood_name"],
                t["transaction"],
                t["status"],
                str(t["impressions_28d"]),
                "" if t["avg_position"] is None else f"{t['avg_position']:.1f}",
                str(t["client_live"]),
                f"{t['priority']:.0f}",
            ]
        )
    return rows


def print_table(rows: list[list[str]], out: Callable[[str], None] = print) -> None:
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    for n, row in enumerate(rows):
        out("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)).rstrip())
        if n == 0:
            out("  ".join("-" * w for w in widths))


# ------------------------------------------------------------------ CLI


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.scripts.supply_staff")
    parser.add_argument("--env", choices=sorted(ENVS), default="local")
    parser.add_argument("--base-url", help="API base, e.g. https://admin.casvitta.com.br/api")
    parser.add_argument("--admin-token", default=os.environ.get("CASVITTA_ADMIN_TOKEN"))
    sub = parser.add_subparsers(dest="command", required=True)
    login = sub.add_parser("login", help="sign in with the e-mailed link")
    login.add_argument("email")
    sub.add_parser("logout", help="forget the saved session")
    sub.add_parser("whoami")
    sub.add_parser("status", help="Search Console data status")
    listing = sub.add_parser("targets", help="target streets, highest priority first")
    listing.add_argument("--status", choices=["active", "manual", "paused"])
    listing.add_argument(
        "--gap", action="store_true", help="only gaps: demand, < 3 client listings"
    )
    listing.add_argument("--limit", type=int, default=50)
    listing.add_argument("--csv", type=Path, help="also write the list to this CSV file")
    add = sub.add_parser("add", help="add a street by page URL or street id")
    add.add_argument("street")
    add.add_argument("--reason", required=True)
    add.add_argument("--transaction", choices=sorted(TRANSACTIONS))
    for name in ("pause", "resume"):
        cmd = sub.add_parser(name)
        cmd.add_argument("target")
        cmd.add_argument("--reason", required=True)
    upload = sub.add_parser("import-csv", help="Search Console Pages export")
    upload.add_argument("file", type=Path)
    upload.add_argument("--period-end", help="last day of the export, YYYY-MM-DD")
    upload.add_argument("--period-days", type=int, default=28)
    sub.add_parser("recompute", help="recompute targets now")
    return parser


async def run(args: argparse.Namespace, client: SupplyClient) -> int:
    match args.command:
        case "login":
            await client.request_link(args.email)
            print(f"If {args.email} is on the staff list, a sign-in link is on its way.")
            link = await asyncio.to_thread(input, "Paste the link from the e-mail: ")
            await client.confirm(token_from_link(link))
            me = await client.me()
            print(f"Signed in as {me.get('name')} ({me.get('role')}).")
        case "whoami":
            me = await client.me()
            print(f"{me.get('name')} <{me.get('email')}> · {me.get('role')}")
        case "status":
            d = await client.demand()
            print(f"Search Console API: {'on' if d['gsc_enabled'] else 'off (fixture)'}")
            print(f"newest API day: {d['newest_api_day'] or '-'}")
            print(f"newest CSV day: {d['newest_csv_day'] or '-'}")
            print(f"page rows: {d['page_rows']} · query rows: {d['query_rows']}")
        case "targets":
            page = await client.targets(status=args.status, gap=args.gap, limit=args.limit)
            print(
                f"{page['total']} targets · threshold {page['threshold']} impressions/28 days · "
                f"data until {page['window_end']} · * = gap"
            )
            rows = target_rows(page["items"])
            print_table(rows)
            if args.csv:
                with args.csv.open("w", newline="", encoding="utf-8") as handle:
                    csv.writer(handle).writerows(rows)
                print(f"written to {args.csv}")
        case "add":
            tx = TRANSACTIONS.get(args.transaction) if args.transaction else None
            ref = await client.add(args.street, args.reason, tx)
            print(f"target {short(ref['id'])} is now {ref['status']}")
        case "pause":
            target = await client.resolve_id(args.target)
            ref = await client.set_status(target["id"], "paused", args.reason)
            print(f"{target['street_name']} ({target['transaction']}) is now {ref['status']}")
        case "resume":
            target = await client.resolve_id(args.target)
            page = await client.targets(limit=1)
            status = "active" if target["impressions_28d"] >= page["threshold"] else "manual"
            ref = await client.set_status(target["id"], status, args.reason)
            print(f"{target['street_name']} ({target['transaction']}) is now {ref['status']}")
        case "import-csv":
            result = await client.import_csv(args.file, args.period_end, args.period_days)
            print(
                f"{result['rows']} pages imported ({result['skipped']} repeated) for the "
                f"{result['period_days']} days up to {result['period_end']}; targets recomputed"
            )
        case "recompute":
            r = await client.recompute()
            print(
                f"{r['window_start']}..{r['window_end']}: {r['pages']} pages "
                f"({r['unresolved_pages']} street pages not found), {r['created']} created, "
                f"{r['updated']} updated, {r['dropped']} dropped"
            )
        case _:
            return 2
    return 0


async def _main(argv: list[str]) -> int:
    args = _parser().parse_args(argv)
    base = (args.base_url or ENVS[args.env]).rstrip("/")
    jar_path = cookie_file(base)
    if args.command == "logout":
        jar_path.unlink(missing_ok=True)
        print("session forgotten")
        return 0
    jar = load_jar(jar_path)
    headers = {"User-Agent": "casvitta-supply-staff/1.0"}
    if args.admin_token:
        headers["X-Admin-Token"] = args.admin_token
    async with httpx.AsyncClient(
        base_url=base, cookies=jar, headers=headers, timeout=120.0
    ) as http:
        try:
            code = await run(args, SupplyClient(http))
        except ApiError as exc:
            if exc.status == 401:
                print("Not signed in (or the session expired). Run: login <your e-mail>")
            else:
                print(f"error {exc.status} ({exc.code}): {exc}")
            code = 1
        except httpx.TransportError as exc:
            print(f"Could not reach the API at {base} ({exc.__class__.__name__}). Is it running?")
            code = 1
        except ValueError as exc:
            print(f"error: {exc}")
            code = 1
        finally:
            if not args.admin_token:
                save_jar(jar, jar_path)
    return code


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1:])))
