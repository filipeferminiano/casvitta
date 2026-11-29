"""Builds the set of integration adapters for the running app.

FAKE_INTEGRATIONS=true (the default) wires every port to its fake adapter. Real adapters are not
implemented yet; asking for them fails fast at startup instead of silently calling nothing.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from fastapi import Request

from app.core.catalog import paid_price_cents
from app.core.settings import Settings
from app.integrations.ads.fake import FakeAdPlatform
from app.integrations.ads.port import AdPlatform, AdPlatformPort
from app.integrations.base import IntegrationNotConfigured
from app.integrations.caixa.fake import FakeCaixa
from app.integrations.caixa.http import HttpCaixa
from app.integrations.caixa.port import CaixaSource
from app.integrations.crawl_inbox.filesystem import FilesystemCrawlInbox
from app.integrations.crawl_inbox.port import CrawlInboxPort
from app.integrations.domains.fake import FakeDomains
from app.integrations.domains.port import DomainsPort
from app.integrations.ical.fake import FakeIcal
from app.integrations.ical.http import HttpIcal
from app.integrations.ical.port import IcalPort
from app.integrations.llm.fake import FakeLLM
from app.integrations.llm.port import LLMPort
from app.integrations.llm.service import LLMService
from app.integrations.messaging.fake import FakeEmail, FakeSms
from app.integrations.messaging.port import EmailPort, SmsPort
from app.integrations.messaging.resend import ResendEmail
from app.integrations.payments.fake import FakePayments
from app.integrations.payments.port import PaymentsPort
from app.integrations.payments.stripe import StripePayments
from app.integrations.places.fake import FakePlaces
from app.integrations.places.google import GooglePlaces
from app.integrations.places.port import PlacesPort
from app.integrations.search_console.fake import FakeSearchConsole
from app.integrations.search_console.google import GoogleSearchConsole
from app.integrations.search_console.port import SearchConsolePort
from app.integrations.search_index.fake import FakeSearchIndex
from app.integrations.search_index.indexnow import IndexNow
from app.integrations.search_index.port import SearchIndexPort
from app.integrations.social.fake import FakeSocialPages
from app.integrations.social.port import SocialPagesPort
from app.integrations.storage.fake import FakeStorage
from app.integrations.storage.port import StoragePort
from app.integrations.web_pages.fake import FakeWebPages
from app.integrations.web_pages.http import HttpWebPages
from app.integrations.web_pages.port import WebPagesPort
from app.integrations.whatsapp.fake import FakeWhatsApp
from app.integrations.whatsapp.port import WhatsAppPort


@dataclass(frozen=True, slots=True)
class Integrations:
    llm: LLMPort
    whatsapp: WhatsAppPort
    meta_ads: AdPlatformPort
    google_ads: AdPlatformPort
    social: SocialPagesPort
    storage: StoragePort
    email: EmailPort
    sms: SmsPort
    search_index: SearchIndexPort
    domains: DomainsPort
    payments: PaymentsPort
    places: PlacesPort
    ical: IcalPort
    is_fake: bool

    def llm_service(self, model: str) -> LLMService:
        return LLMService(self.llm, model)


def fake_integrations() -> Integrations:
    return Integrations(
        llm=FakeLLM(),
        whatsapp=FakeWhatsApp(),
        meta_ads=FakeAdPlatform(AdPlatform.META),
        google_ads=FakeAdPlatform(AdPlatform.GOOGLE),
        social=FakeSocialPages(),
        storage=FakeStorage(),
        email=FakeEmail(),
        sms=FakeSms(),
        search_index=FakeSearchIndex(),
        domains=FakeDomains(),
        payments=FakePayments(),
        places=FakePlaces(),
        ical=FakeIcal(),
        is_fake=True,
    )


def build_integrations(settings: Settings) -> Integrations:
    if settings.fake_integrations:
        fakes = replace(
            fake_integrations(),
            search_index=build_search_index(settings),
            payments=build_payments(settings),
            places=build_places(settings),
            ical=build_ical(settings),
        )
        # Per-integration opt-in: a real adapter replaces its fake as soon as it has credentials.
        if settings.email_api_key:
            return replace(
                fakes,
                email=ResendEmail(settings.email_api_key.get_secret_value(), settings.email_from),
            )
        return fakes
    raise IntegrationNotConfigured(
        "Real integration adapters are not implemented yet; set FAKE_INTEGRATIONS=true."
    )


def build_search_index(settings: Settings) -> SearchIndexPort:
    """IndexNow has its own flag: it can be on while the other adapters are still fake."""
    if not settings.indexnow_enabled:
        return FakeSearchIndex()
    if not settings.indexnow_key:
        raise IntegrationNotConfigured("INDEXNOW_ENABLED=true needs INDEXNOW_KEY.")
    return IndexNow(settings.indexnow_key)


def build_ical(settings: Settings) -> IcalPort:
    """Hosts' calendars over HTTPS when switched on; the fake (demo feeds) otherwise."""
    return HttpIcal() if settings.travel_ical_http_enabled else FakeIcal()


def build_places(settings: Settings) -> PlacesPort:
    """Google Places only when prospecting enrichment is switched on and has a key."""
    if settings.prospect_places_enabled and settings.google_places_api_key:
        return GooglePlaces(settings.google_places_api_key.get_secret_value())
    return FakePlaces()


def build_caixa(settings: Settings) -> CaixaSource:
    """Caixa's portal only when switched on; the fictitious fixture otherwise (used by jobs).
    Production never loads the fixture: no demo records there."""
    if settings.caixa_http_enabled:
        return HttpCaixa(settings.caixa_request_interval_seconds)
    if settings.app_env == "production":
        raise IntegrationNotConfigured("The Caixa job needs CAIXA_HTTP_ENABLED=true in production.")
    return FakeCaixa()


def build_crawl_inbox(settings: Settings) -> CrawlInboxPort:
    """Crawl runs from the crawl host. Only the local folder exists so far (dev, tests, local
    crawls); a bucket adapter replaces it when the crawl host is deployed."""
    return FilesystemCrawlInbox(settings.crawl_inbox_dir)


def build_search_console(settings: Settings) -> SearchConsolePort:
    """Our Search Console property when switched on and keyed; the fixture otherwise."""
    if settings.gsc_enabled and settings.gsc_service_account_json:
        return GoogleSearchConsole(
            settings.gsc_service_account_json.get_secret_value(), settings.gsc_property
        )
    if settings.gsc_enabled:
        raise IntegrationNotConfigured("GSC_ENABLED=true needs GSC_SERVICE_ACCOUNT_JSON.")
    return FakeSearchConsole()


def build_web_pages(settings: Settings) -> WebPagesPort:
    """Real websites only when switched on; the sandbox fixture otherwise."""
    if settings.prospect_web_fetch_enabled:
        return HttpWebPages()
    return FakeWebPages()


def build_payments(settings: Settings) -> PaymentsPort:
    """Stripe as soon as it has a key (test keys outside production); otherwise the fake."""
    if settings.stripe_secret_key and settings.stripe_webhook_secret:
        return StripePayments(
            settings.stripe_secret_key.get_secret_value(),
            settings.stripe_webhook_secret.get_secret_value(),
            api_version=settings.stripe_api_version,
        )
    return FakePayments(
        checkout_base=f"{settings.app_url}/api/v1/dev/payments/checkout",
        prices=paid_price_cents(),
    )


def get_integrations(request: Request) -> Integrations:
    """FastAPI dependency."""
    integrations: Integrations = request.app.state.integrations
    return integrations
