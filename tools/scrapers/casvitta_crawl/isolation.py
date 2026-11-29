"""Checks that the crawler runs apart from Casvitta's services (CLAUDE.md §8.3).

A block on the crawling IP must not reach Casvitta's Google accounts, so the crawl host holds no
API secrets: no database, no Google/Meta keys or tokens. Local runs on a developer machine can
set CRAWL_ALLOW_SHARED_HOST=1 to proceed with a warning.
"""

from __future__ import annotations

from collections.abc import Mapping

FORBIDDEN_PREFIXES = ("GOOGLE_ADS_", "META_", "STRIPE_", "WHATSAPP_")
FORBIDDEN = frozenset(
    {
        "DATABASE_URL",
        "JWT_SECRET",
        "ANTHROPIC_API_KEY",
        "GOOGLE_PLACES_API_KEY",
        "STREET_VIEW_API_KEY",
        "GSC_SERVICE_ACCOUNT_JSON",
        "PROSPECT_DATA_KEY",
        "PROSPECT_INDEX_KEY",
        "STORAGE_SECRET_ACCESS_KEY",
        "EMAIL_API_KEY",
        "SMS_API_KEY",
        "ADMIN_TOKEN",
        "WEB_REVALIDATE_SECRET",
        "GOOGLE_APPLICATION_CREDENTIALS_API",
    }
)


def shared_secrets(env: Mapping[str, str]) -> list[str]:
    """Names of API secrets present (and non-empty) in this environment."""
    return sorted(
        name
        for name, value in env.items()
        if value and (name in FORBIDDEN or name.startswith(FORBIDDEN_PREFIXES))
    )


def allowed_to_run(env: Mapping[str, str]) -> tuple[bool, list[str]]:
    found = shared_secrets(env)
    if not found:
        return True, []
    return env.get("CRAWL_ALLOW_SHARED_HOST") == "1", found
