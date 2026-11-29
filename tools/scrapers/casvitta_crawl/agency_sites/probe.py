"""Probe agency homepages: robots.txt, platform signals, sitemaps (SUP-2).

One homepage per agency (plus its robots.txt). A site that blocks us or shows a CAPTCHA is
recorded as blocked and not requested again in the run; the run itself goes on with the other
agencies (each site is independent), and stops entirely only when the daily budget is spent.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import httpx

from casvitta_crawl.agency_sites.detect import fingerprint, has_listing_json_ld, platform_from
from casvitta_crawl.manifest import RunWriter
from casvitta_crawl.politeness import PoliteClient, RunStopped, Skipped


@dataclass
class ProbeStats:
    probed: int = 0
    statuses: dict[str, int] = field(default_factory=dict)
    stopped_reason: str | None = None


async def probe_sites(
    rows: Sequence[Mapping[str, Any]], client: PoliteClient, writer: RunWriter
) -> ProbeStats:
    stats = ProbeStats()
    for row in rows:
        domain = str(row.get("domain") or "").strip().lower()
        if not domain:
            continue
        record: dict[str, Any] = {"domain": domain, "prospect_id": row.get("prospect_id")}
        url = f"https://{domain}/"
        try:
            response = await client.get(url)
            final = str(response.url)
            signals = fingerprint(response.text, final)
            record.update(
                status="ok" if response.status_code < 400 else "unreachable",
                final_url=final,
                platform=platform_from(signals),
                signals=signals,
                has_json_ld=has_listing_json_ld(signals),
                sitemap_urls=client.sitemaps(domain) or client.sitemaps(f"www.{domain}"),
            )
        except Skipped as skip:
            record["status"] = "robots_disallowed" if skip.reason == "robots" else "unreachable"
        except RunStopped as stop:
            if stop.reason == "budget":
                stats.stopped_reason = "budget"
                break
            record["status"] = "blocked"
            record["blocked_reason"] = stop.reason
        except httpx.HTTPError:
            record["status"] = "unreachable"
        writer.add_record(record)
        stats.probed += 1
        stats.statuses[record["status"]] = stats.statuses.get(record["status"], 0) + 1
    return stats
