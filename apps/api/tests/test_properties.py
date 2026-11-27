"""L-1: properties and the publication gate (CLAUDE.md rules 1 and 7; no owner authorization)."""

from __future__ import annotations

import json
from typing import Any

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import encode_access_token
from app.core.settings import Settings
from app.core.tenancy import bind_workspace, cross_tenant
from app.core.time import utcnow
from app.domains.accounts.models import BrokerProfile, Workspace
from app.domains.listings.models import Channel, Listing, ListingStatus, UnpublishReason
from app.domains.listings.rules import Blocker
from app.domains.properties import service
from app.domains.properties.models import Property, PropertyMedia, Transaction
from app.domains.properties.schemas import PropertyIn, PropertyPatch
from app.integrations.registry import Integrations
from tests.staff_helpers import add_broker, make_client

SETTINGS = Settings(cookie_path_prefix="")


def property_in(**overrides: Any) -> PropertyIn:
    fields: dict[str, Any] = {
        "kind": "apartment",
        "transaction": "sale",
        "street": "Rua Domingos de Morais",
        "neighborhood": "Vila Mariana",
        "city": "São Paulo",
        "state": "SP",
        "area_m2": 68,
        "bedrooms": 2,
        "parking": 1,
        "price_cents": 69_000_000,
        "condo_fee_cents": 82_000,
    }
    fields.update(overrides)
    return PropertyIn(**fields)


async def bound(make_session, broker: BrokerProfile) -> AsyncSession:  # type: ignore[no-untyped-def]
    s: AsyncSession = make_session()
    bind_workspace(s, broker.workspace_id)
    return s


async def add_photos(s: AsyncSession, prop: Property, n: int = 5) -> None:
    s.add_all(
        PropertyMedia(property_id=prop.id, storage_key=f"k{i}", url=f"https://img/{i}", position=i)
        for i in range(n)
    )
    await s.flush()


async def ready_property(s: AsyncSession, **overrides: Any) -> Property:
    prop = await service.create_property(s, property_in(**overrides))
    await add_photos(s, prop)
    await service.update_property(s, prop.id, PropertyPatch(status="active"))
    return prop


async def test_create_assigns_code_slug_and_the_owner_as_responsible(make_session) -> None:  # type: ignore[no-untyped-def]
    async with make_session() as setup:
        broker = await add_broker(setup, "Ana Ribeiro", verified=True)
    s = await bound(make_session, broker)
    first = await service.create_property(s, property_in())
    second = await service.create_property(s, property_in())
    assert first.code.startswith("CV-") and first.code != second.code
    assert first.slug == "apartamento-rua-domingos-de-morais-vila-mariana"
    assert second.slug.endswith("-2")
    assert first.responsible_broker_id == broker.id
    out = await service.to_out(s, first)
    assert out.condo_fee_cents == 82_000 and out.iptu_monthly_cents is None  # "Não informado"
    assert out.blockers == [Blocker.PROPERTY_NOT_ACTIVE, Blocker.FEWER_PHOTOS]
    await s.close()


async def test_publish_requires_a_verified_creci_but_no_owner_authorization(make_session) -> None:  # type: ignore[no-untyped-def]
    async with make_session() as setup:
        pending = await add_broker(setup, "Bruno Pendente", verified=False)
        ok = await add_broker(setup, "Carla Conferida", verified=True)

    s = await bound(make_session, pending)
    prop = await ready_property(s)
    try:
        await service.publish(s, prop.id, Channel.MARKETPLACE)
        raise AssertionError("published without a verified CRECI")
    except service.PublishBlocked as exc:
        assert exc.blockers == [Blocker.CRECI_UNVERIFIED]
    await s.close()

    # No authorization record at all: it goes live straight away.
    s = await bound(make_session, ok)
    bare = await ready_property(s)
    assert await service.blockers_for(s, bare) == []
    listing = await service.publish(s, bare.id, Channel.MARKETPLACE)
    assert listing.status == ListingStatus.PUBLISHED and listing.published_at is not None
    await s.close()


async def test_draft_and_paused_workspace_block_publication(make_session) -> None:  # type: ignore[no-untyped-def]
    async with make_session() as setup:
        broker = await add_broker(setup, "Dora Lima", verified=True)
    s = await bound(make_session, broker)
    prop = await service.create_property(s, property_in())
    assert await service.blockers_for(s, prop) == [
        Blocker.PROPERTY_NOT_ACTIVE,
        Blocker.FEWER_PHOTOS,
    ]
    await add_photos(s, prop, 5)
    await service.update_property(s, prop.id, PropertyPatch(status="active"))
    workspace = await s.get(Workspace, broker.workspace_id)
    assert workspace is not None
    workspace.publishing_paused_at = utcnow()
    assert await service.blockers_for(s, prop) == [Blocker.PUBLISHING_PAUSED]
    await s.close()


async def test_sold_property_leaves_every_channel(make_session) -> None:  # type: ignore[no-untyped-def]
    async with make_session() as setup:
        broker = await add_broker(setup, "Eva Souza", verified=True)
    s = await bound(make_session, broker)
    prop = await ready_property(s)
    await service.publish(s, prop.id, Channel.MARKETPLACE)
    await service.publish(s, prop.id, Channel.BIO_PAGE)
    await service.update_property(s, prop.id, PropertyPatch(status="sold"))
    listings = (await s.scalars(select(Listing).where(Listing.property_id == prop.id))).all()
    assert {(item.status, item.unpublish_reason) for item in listings} == {
        (ListingStatus.UNPUBLISHED, UnpublishReason.PROPERTY_UNAVAILABLE)
    }
    await s.close()


async def test_public_read_model_hides_private_fields_demo_and_unverified(make_session) -> None:  # type: ignore[no-untyped-def]
    async with make_session() as setup:
        real = await add_broker(setup, "Gabi Torres", verified=True)
        demo = await add_broker(setup, "Ana Demo", verified=True, is_demo=True)
    s = await bound(make_session, real)
    prop = await ready_property(s, street_number="1200", complement="ap 41")
    await service.publish(s, prop.id, Channel.MARKETPLACE)
    await s.commit()
    await s.close()

    s = await bound(make_session, demo)
    demo_prop = await ready_property(s)
    demo_prop.is_demo = True
    await service.publish(s, demo_prop.id, Channel.MARKETPLACE)
    await s.commit()
    await s.close()

    async with make_session() as public:
        listings = await service.public_listings(public, Channel.MARKETPLACE)
        assert [item.code for item in listings] == [prop.code]
        item = listings[0].model_dump()
        assert "street_number" not in item and "complement" not in item and "lat" not in item
        assert item["street"] is None  # street only when the broker allows it
        assert item["broker"]["creci_number"] == "123.456-F"
        assert item["iptu_monthly_cents"] is None
        with_demo = await service.public_listings(public, Channel.MARKETPLACE, include_demo=True)
        assert len(with_demo) == 2
        assert listings[0].slug == f"{prop.slug}-{prop.code.lower()}"
        place = await service.public_listings(
            public,
            Channel.MARKETPLACE,
            transaction=Transaction.SALE,
            city="sao-paulo",
            neighborhood="vila-mariana",
        )
        assert [p.code for p in place] == [prop.code]
        assert not await service.public_listings(public, Channel.MARKETPLACE, neighborhood="moema")
        assert not await service.public_listings(
            public, Channel.MARKETPLACE, transaction=Transaction.RENT
        )
        # Street filter only matches streets the broker shows publicly.
        assert not await service.public_listings(
            public, Channel.MARKETPLACE, street="rua-domingos-de-morais"
        )

        # CRECI revoked after publishing: gone from the public read immediately.
        with cross_tenant(public):
            profile = await public.get(BrokerProfile, real.id)
            assert profile is not None
            profile.creci_verified_at = None
            await public.flush()
        assert await service.public_listings(public, Channel.MARKETPLACE) == []


def _cookie(broker: BrokerProfile) -> dict[str, str]:
    token = encode_access_token(SETTINGS, broker.user_id, broker.workspace_id)
    return {"cookie": f"cv_at={token}"}


async def test_api_is_confined_to_the_workspace(make_session, integrations: Integrations) -> None:  # type: ignore[no-untyped-def]
    async with make_session() as setup:
        ana = await add_broker(setup, "Ana Ribeiro", verified=True)
        bruno = await add_broker(setup, "Bruno Alves", verified=True)

    api: AsyncClient
    async with make_client(make_session, integrations, SETTINGS) as api:
        created = await api.post(
            "/v1/properties",
            json=json.loads(property_in().model_dump_json()),
            headers=_cookie(ana),
        )
        assert created.status_code == 201, created.text
        body = created.json()
        assert body["blockers"] == [
            "property_not_active",
            "fewer_photos",
        ]
        pid = body["id"]

        assert (await api.get(f"/v1/properties/{pid}", headers=_cookie(bruno))).status_code == 404
        assert (await api.get("/v1/properties", headers=_cookie(bruno))).json() == []

        blocked = await api.put(f"/v1/properties/{pid}/listings/marketplace", headers=_cookie(ana))
        assert blocked.status_code == 409
        assert blocked.json()["error"]["code"] == "publish_blocked.property_not_active"

        await api.patch(f"/v1/properties/{pid}", json={"status": "active"}, headers=_cookie(ana))
        for i in range(5):
            r = await api.post(
                f"/v1/properties/{pid}/photos",
                files={"photo": (f"f{i}.jpg", b"\xff\xd8\xff", "image/jpeg")},
                headers=_cookie(ana),
            )
            assert r.status_code == 201
        published = await api.put(
            f"/v1/properties/{pid}/listings/marketplace", headers=_cookie(ana)
        )
        assert published.status_code == 200, published.text
        # No owner authorization and no staff check: live at once.
        assert published.json()["listings"][0]["status"] == "published"
        public = await api.get("/v1/public/listings")
        assert [item["code"] for item in public.json()] == [body["code"]]
        assert "authorization" not in published.json()
        gone = await api.post(f"/v1/properties/{pid}/authorizations", headers=_cookie(ana))
        assert gone.status_code in {404, 405}

        assert published.json()["media"][0]["is_cover"] is True
        wrong = await api.post(
            f"/v1/properties/{pid}/photos",
            files={"photo": ("x.exe", b"MZ", "application/octet-stream")},
            headers=_cookie(ana),
        )
        assert wrong.status_code == 415

        assert (await api.get("/v1/public/listings?channel=meta")).status_code == 404


async def test_listing_pages_with_a_live_listing_enter_the_sitemap(make_session) -> None:  # type: ignore[no-untyped-def]
    """SEO Task 1: /imoveis/ pages are indexable from one live listing, so they are listed."""
    from app.domains.market_data import service as market  # noqa: PLC0415
    from app.domains.market_data.gates import Gates  # noqa: PLC0415
    from app.domains.market_data.models import (  # noqa: PLC0415
        MarketCity,
        MarketNeighborhood,
        MarketStreet,
    )

    async with make_session() as setup:
        broker = await add_broker(setup, "Iara Lopes", verified=True)
        city = MarketCity(slug="sao-paulo", name="São Paulo", uf="SP")
        setup.add(city)
        await setup.flush()
        hood = MarketNeighborhood(city_id=city.id, slug="vila-mariana", name="Vila Mariana")
        setup.add(hood)
        await setup.flush()
        setup.add(
            MarketStreet(
                city_id=city.id,
                neighborhood_id=hood.id,
                name_key="R DOMINGOS DE MORAIS",
                name="Rua Domingos de Morais",
                slug="rua-domingos-de-morais",
            )
        )
        await setup.commit()
    async with make_session() as public:
        empty = await market.sitemap(
            public, "sao-paulo", "imoveis", Gates.from_settings(Settings())
        )
        assert empty is not None and empty.entries == []

    s = await bound(make_session, broker)
    prop = await ready_property(s, show_street=True)
    await service.publish(s, prop.id, Channel.MARKETPLACE)
    await s.commit()
    await s.close()

    async with make_session() as public:
        result = await market.sitemap(
            public, "sao-paulo", "imoveis", Gates.from_settings(Settings())
        )
        assert result is not None
        assert [e.path for e in result.entries] == [
            "/imoveis/venda/sao-paulo/vila-mariana",
            "/imoveis/venda/sao-paulo/vila-mariana/rua-domingos-de-morais",
        ]
        assert all(e.last_modified is not None for e in result.entries)
