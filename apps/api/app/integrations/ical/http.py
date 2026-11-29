"""Real iCal reads over HTTPS.

The URL comes from a host, so it is checked before every request (and every redirect): HTTPS
only, a public address only (no loopback, private, link-local or reserved networks: SSRF), at
most 2 MB, 10 s. A descriptive user agent names Casvitta.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import httpx

from app.integrations.ical.port import IcalFetchError

MAX_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 3
USER_AGENT = "CasvittaCalendarSync/1.0 (+https://casvitta.com.br/viajar/anunciar)"


async def check_public_https(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise IcalFetchError("not_https")
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(
            parts.hostname, parts.port or 443, type=socket.SOCK_STREAM
        )
    except OSError as exc:
        raise IcalFetchError("dns") from exc
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if not address.is_global:
            raise IcalFetchError("private_address")


class HttpIcal:
    async def fetch(self, url: str) -> str:
        async with httpx.AsyncClient(
            timeout=10, follow_redirects=False, headers={"User-Agent": USER_AGENT}
        ) as client:
            for _ in range(MAX_REDIRECTS + 1):
                await check_public_https(url)
                async with client.stream("GET", url) as response:
                    if response.is_redirect and response.headers.get("location"):
                        url = urljoin(url, response.headers["location"])
                        continue
                    if response.status_code != httpx.codes.OK:
                        raise IcalFetchError(f"http_{response.status_code}")
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > MAX_BYTES:
                            raise IcalFetchError("too_large")
                    return body.decode("utf-8", errors="replace")
        raise IcalFetchError("too_many_redirects")
