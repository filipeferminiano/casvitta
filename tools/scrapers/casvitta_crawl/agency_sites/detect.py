"""Which website platform an agency site runs on, measured rather than assumed.

Signals: the generator meta tag, third-party hosts that serve the page's scripts, styles and
images, script file names, and schema.org JSON-LD types. The platform is the generator's product
name, else the registrable domain of the busiest third-party asset host that is not a generic
CDN, analytics or social host (a site-builder's own CDN, e.g. cdn.<builder>.com → <builder>.com).
No platform names are hard-coded: the ranking in SUP-2 decides which parsers to build.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any
from urllib.parse import urljoin, urlsplit

from selectolax.parser import HTMLParser

GENERIC_HOSTS = (
    "googleapis.com",
    "gstatic.com",
    "google.com",
    "googletagmanager.com",
    "google-analytics.com",
    "doubleclick.net",
    "googlesyndication.com",
    "cloudflare.com",
    "cloudflareinsights.com",
    "jsdelivr.net",
    "unpkg.com",
    "cdnjs.com",
    "bootstrapcdn.com",
    "jquery.com",
    "fontawesome.com",
    "facebook.net",
    "facebook.com",
    "fbcdn.net",
    "instagram.com",
    "youtube.com",
    "ytimg.com",
    "vimeo.com",
    "hotjar.com",
    "clarity.ms",
    "tiktok.com",
    "linkedin.com",
    "twitter.com",
    "wa.me",
    "whatsapp.com",
    "amazonaws.com",
    "cloudfront.net",
    "akamaihd.net",
    "typekit.net",
    "recaptcha.net",
    "rdstation.com.br",
    "hubspot.com",
    "zendesk.com",
    "tawk.to",
    "jivosite.com",
)
TWO_LEVEL_SUFFIXES = ("com.br", "net.br", "org.br", "co.uk", "com.ar")


def registrable(host: str) -> str:
    """'cdn.exemplo.com.br' -> 'exemplo.com.br'; 'static.exemplo.com' -> 'exemplo.com'."""
    parts = host.lower().strip(".").split(".")
    keep = 3 if any(host.endswith("." + s) for s in TWO_LEVEL_SUFFIXES) else 2
    return ".".join(parts[-keep:])


def _generic(domain: str) -> bool:
    return any(domain == g or domain.endswith("." + g) for g in GENERIC_HOSTS)


def _generator_product(content: str) -> str | None:
    words = re.findall(r"[A-Za-z][A-Za-z0-9.+-]*", content)
    return words[0].lower().rstrip(".") if words else None


def _json_ld_types(tree: HTMLParser) -> list[str]:
    types: set[str] = set()
    for node in tree.css('script[type="application/ld+json"]'):
        try:
            data = json.loads(node.text() or "null")
        except ValueError:
            continue
        stack: list[Any] = [data]
        while stack:
            item = stack.pop()
            if isinstance(item, list):
                stack.extend(item)
            elif isinstance(item, dict):
                kind = item.get("@type")
                if isinstance(kind, str):
                    types.add(kind)
                elif isinstance(kind, list):
                    types.update(str(k) for k in kind)
                stack.extend(v for v in item.values() if isinstance(v, (dict, list)))
    return sorted(types)


def fingerprint(html: str, url: str) -> dict[str, Any]:
    """Signals from a page; the page text itself is not kept."""
    tree = HTMLParser(html)
    own = registrable(urlsplit(url).hostname or "")
    generator = None
    for meta in tree.css('meta[name="generator"], meta[name="Generator"]'):
        generator = (meta.attributes.get("content") or "").strip()[:80] or None
        break
    hosts: Counter[str] = Counter()
    scripts: list[str] = []
    for node in tree.css("script[src], link[href], img[src]"):
        attr = "href" if node.tag == "link" else "src"
        raw = node.attributes.get(attr) or ""
        full = urljoin(url, raw)
        host = urlsplit(full).hostname or ""
        if not host:
            continue
        domain = registrable(host)
        if domain != own and not _generic(domain):
            hosts[domain] += 1
        if node.tag == "script":
            name = urlsplit(full).path.rsplit("/", 1)[-1]
            if name:
                scripts.append(name[:60])
    return {
        "generator": generator,
        "asset_hosts": dict(hosts.most_common(8)),
        "scripts": sorted(set(scripts))[:20],
        "json_ld_types": _json_ld_types(tree),
    }


def platform_from(signals: dict[str, Any]) -> str | None:
    generator = signals.get("generator")
    if isinstance(generator, str) and generator:
        product = _generator_product(generator)
        if product:
            return product
    hosts = signals.get("asset_hosts")
    if isinstance(hosts, dict) and hosts:
        top, count = max(hosts.items(), key=lambda kv: kv[1])
        if count >= 2:
            return str(top)
    return None


LISTING_TYPES = {"RealEstateListing", "Offer", "Product", "Apartment", "House", "Residence"}


def has_listing_json_ld(signals: dict[str, Any]) -> bool:
    return bool(LISTING_TYPES & set(signals.get("json_ld_types") or []))
