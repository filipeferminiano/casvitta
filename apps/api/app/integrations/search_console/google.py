"""Search Console API with a service account (read-only scope), via a signed JWT grant."""

from __future__ import annotations

import json
import time
from datetime import date
from typing import Any
from urllib.parse import quote

import httpx
import jwt

from app.integrations.search_console.port import DemandRow, SearchConsoleError

SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
API = "https://searchconsole.googleapis.com/webmasters/v3/sites/{site}/searchAnalytics/query"
ROW_LIMIT = 25_000  # the API's maximum per request; startRow pages through the rest
MAX_PAGES = 200  # 5 million rows: a guard against a runaway loop


class GoogleSearchConsole:
    def __init__(self, service_account_json: str, site: str, timeout: float = 60.0) -> None:
        try:
            self.account: dict[str, Any] = json.loads(service_account_json)
            self.account["client_email"]
            self.account["private_key"]
        except (ValueError, KeyError) as exc:
            raise SearchConsoleError(
                "GSC_SERVICE_ACCOUNT_JSON is not a service account key"
            ) from exc
        self.site = site
        self.timeout = timeout
        self._token: str | None = None
        self._token_expires = 0.0

    async def _access_token(self, client: httpx.AsyncClient) -> str:
        if self._token and time.time() < self._token_expires - 60:
            return self._token
        token_uri = self.account.get("token_uri", "https://oauth2.googleapis.com/token")
        now = int(time.time())
        assertion = jwt.encode(
            {
                "iss": self.account["client_email"],
                "scope": SCOPE,
                "aud": token_uri,
                "iat": now,
                "exp": now + 3600,
            },
            self.account["private_key"],
            algorithm="RS256",
        )
        response = await client.post(
            token_uri,
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": assertion,
            },
        )
        if response.status_code != 200:
            raise SearchConsoleError(f"token {response.status_code}")
        body = response.json()
        self._token = str(body["access_token"])
        self._token_expires = time.time() + float(body.get("expires_in", 3600))
        return self._token

    async def page_demand(self, start: date, end: date, *, with_query: bool) -> list[DemandRow]:
        dimensions = ["page", "query", "date"] if with_query else ["page", "date"]
        url = API.format(site=quote(self.site, safe=""))
        rows: list[DemandRow] = []
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for page in range(MAX_PAGES):
                token = await self._access_token(client)
                response = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {token}"},
                    json={
                        "startDate": start.isoformat(),
                        "endDate": end.isoformat(),
                        "dimensions": dimensions,
                        "rowLimit": ROW_LIMIT,
                        "startRow": page * ROW_LIMIT,
                        "dataState": "final",
                    },
                )
                if response.status_code != 200:
                    raise SearchConsoleError(f"query {response.status_code}")
                batch = response.json().get("rows", [])
                for item in batch:
                    keys = item["keys"]
                    rows.append(
                        DemandRow(
                            page_url=keys[0],
                            query=keys[1] if with_query else "",
                            day=date.fromisoformat(keys[-1]),
                            clicks=int(item.get("clicks", 0)),
                            impressions=int(item.get("impressions", 0)),
                            ctr=float(item.get("ctr", 0.0)),
                            position=float(item.get("position", 0.0)),
                        )
                    )
                if len(batch) < ROW_LIMIT:
                    break
        return rows
