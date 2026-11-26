"""Demo prospecting base, local and dev only. Every prospect is is_demo=true.

Names and numbers follow docs/mockups/backoffice/17-prospecting-queue and 18-prospect-360
(fictitious). Contact values are made up and encrypted like real ones. Runs a score run at the end.
Refuses to run in production. Re-running replaces the demo prospects.

Run: python -m app.scripts.seed_prospecting_demo
"""

from __future__ import annotations

import asyncio
import random
from datetime import timedelta
from typing import Any

from sqlalchemy import delete

import app.models  # noqa: F401 - every table, for foreign keys across domains
from app.core.crypto import FieldCipher
from app.core.db import get_sessionmaker
from app.core.settings import get_settings
from app.core.time import utcnow
from app.domains.prospecting import scorer
from app.domains.prospecting.contacts import add_contact_point
from app.domains.prospecting.holdout import holdout_salt, is_holdout
from app.domains.prospecting.importer import DEFAULT_LEGAL_BASIS
from app.domains.prospecting.models import (
    ActorType,
    ConsentBasis,
    ConsentPurpose,
    ConsentSource,
    ConsentStatus,
    EnrichmentRecord,
    EnrichmentReview,
    EventChannel,
    Prospect,
    ProspectChannel,
    ProspectConsent,
    ProspectCreciStatus,
    ProspectEvent,
    ProspectKind,
    ProspectStatus,
    ProspectTask,
)

FOCUS = ["Moema", "Vila Mariana", "Pinheiros", "Jardim Paulista", "Perdizes", "Tatuapé"]
OTHER = ["Butantã", "Santana", "Lapa", "Ipiranga", "Saúde", "Mooca", "Brooklin", "Itaim Bibi"]

NAMED: list[dict[str, Any]] = [
    {
        "name": "Marina Okada",
        "creci": "214583-F",
        "hoods": ["Moema", "Vila Mariana"],
        "listings": 46,
        "new": 9,
        "median": 120_000_000,
        "exclusive": 0.31,
        "year": 2014,
        "instagram": 3100,
        "google": True,
        "events": [
            ("replied", 6.2, "whatsapp"),
            ("positive_reply", 6.2, "whatsapp"),
            ("demo_booked", 4.4, "phone"),
        ],
        "touches": [("message_sent", 6.3, "email"), ("call_logged", 4.5, "phone")],
        "status": "demo_booked",
        "task": ("Demo com Marina", 1),
    },
    {
        "name": "Luciana Prates",
        "creci": "198204-F",
        "hoods": ["Pinheiros", "Jardim Paulista"],
        "listings": 38,
        "new": 7,
        "median": 150_000_000,
        "exclusive": 0.4,
        "year": 2017,
        "google": True,
    },
    {
        "name": "Imobiliária Cedro",
        "creci": "28115-J",
        "kind": "pj",
        "team": 9,
        "hoods": ["Tatuapé"],
        "listings": 214,
        "new": 30,
        "median": 70_000_000,
        "exclusive": 0.2,
        "year": 2009,
        "touches": [("message_sent", 6, "email")],
        "task": ("Ligação do fundador", 2),
    },
    {
        "name": "André Kato",
        "creci": "176330-F",
        "hoods": ["Perdizes"],
        "listings": 29,
        "new": 4,
        "median": 95_000_000,
        "exclusive": 0.25,
        "year": 2019,
        "agency": "Imobiliária Paineira",
        "events": [("replied", 2, "whatsapp")],
        "touches": [("message_sent", 3, "email")],
    },
    {
        "name": "Patrícia Lemos",
        "creci": "221907-F",
        "hoods": ["Vila Mariana", "Moema", "Saúde"],
        "listings": 33,
        "new": 5,
        "median": 88_000_000,
        "year": 2020,
        "holdout": True,
    },
    {
        "name": "Bruno Santana",
        "creci": "205441-F",
        "hoods": ["Moema"],
        "listings": 41,
        "new": 6,
        "median": 110_000_000,
        "year": 2016,
        "touches": [("message_sent", 9, "email")],
        "low_confidence": ("Imovelweb (manual)", 58, 0.66),
    },
]


async def seed() -> None:  # noqa: PLR0912
    settings = get_settings()
    if settings.app_env == "production":
        raise SystemExit("Demo data never goes to production.")
    cipher = FieldCipher.from_settings(settings)
    rng = random.Random(20261125)  # noqa: S311 - demo data, not security
    now = utcnow()
    async with get_sessionmaker()() as session:
        await session.execute(delete(Prospect).where(Prospect.is_demo.is_(True)))
        salt = await holdout_salt(session)
        await session.commit()
        rows = list(NAMED)
        for n in range(240):
            hoods = rng.sample(FOCUS + OTHER, k=rng.randint(1, 3))
            rows.append(
                {
                    "name": f"Corretor Demonstrativo {n + 1:03d}",
                    "creci": f"{300000 + n}-F",
                    "hoods": hoods,
                    "listings": rng.choice([None, rng.randint(0, 80)]),
                    "new": rng.choice([None, rng.randint(0, 12)]),
                    "median": rng.choice([None, rng.randint(30, 300) * 1_000_000]),
                    "exclusive": rng.choice([None, round(rng.random(), 2)]),
                    "year": rng.randint(1995, 2025),
                    "no_contact": n % 17 == 0,
                }
            )
        for row in rows:
            kind = ProspectKind(row.get("kind", "pf"))
            prospect = Prospect(
                kind=kind,
                name=row["name"],
                creci_uf="SP",
                creci_number=row["creci"],
                creci_status=ProspectCreciStatus.ACTIVE,
                registered_year=row.get("year"),
                agency_name=row.get("agency"),
                team_size=row.get("team"),
                city="São Paulo",
                neighborhoods=row["hoods"],
                status=ProspectStatus(row.get("status", "new")),
                is_demo=True,
            )
            session.add(prospect)
            await session.flush()
            prospect.holdout = row.get("holdout", is_holdout(prospect.id, salt))
            if not row.get("no_contact"):
                slug = row["name"].split()[0].lower()
                await add_contact_point(
                    session,
                    cipher,
                    prospect.id,
                    ProspectChannel.EMAIL,
                    f"{slug}.demo{rng.randint(10, 99)}@exemplo.com",
                    source="demo",
                    primary=True,
                )
                await add_contact_point(
                    session,
                    cipher,
                    prospect.id,
                    ProspectChannel.PHONE,
                    f"+55119{rng.randint(10000000, 99999999)}",
                    source="demo",
                )
                session.add(
                    ProspectConsent(
                        prospect_id=prospect.id,
                        channel=ProspectChannel.EMAIL,
                        purpose=ConsentPurpose.OUTREACH,
                        basis=ConsentBasis.LEGITIMATE_INTEREST,
                        status=ConsentStatus.GRANTED,
                        source=ConsentSource.IMPORT,
                        proof={
                            "source": "Lista demonstrativa",
                            "legal_basis_note": DEFAULT_LEGAL_BASIS,
                        },
                        granted_at=now - timedelta(days=10),
                    )
                )
            facts: list[tuple[str, Any, str]] = []
            if row.get("listings") is not None:
                facts.append(("active_listings", row["listings"], "ZAP (contagem manual)"))
            if row.get("new") is not None:
                facts.append(("new_listings_30d", row["new"], "ZAP (contagem manual)"))
            if row.get("median") is not None:
                facts.append(("median_price_cents", row["median"], "ZAP (contagem manual)"))
            if row.get("exclusive") is not None:
                facts.append(
                    ("exclusive_share", row["exclusive"], "Comparação entre portais (manual)")
                )
            if row.get("instagram"):
                facts.append(("instagram_followers", row["instagram"], "Instagram (manual)"))
            if row.get("google"):
                facts.append(
                    (
                        "google_business_profile",
                        {"found": True, "place_id": "sandbox-place"},
                        "Google",
                    )
                )
            for field, value, label in facts:
                session.add(
                    EnrichmentRecord(
                        prospect_id=prospect.id,
                        source="manual" if field != "google_business_profile" else "places",
                        source_label=label,
                        field=field,
                        value=value,
                        confidence=1.0 if field != "google_business_profile" else 0.88,
                        collected_at=now - timedelta(days=9),
                        review_status=EnrichmentReview.CONFIRMED
                        if field != "google_business_profile"
                        else EnrichmentReview.AUTO,
                    )
                )
            if low := row.get("low_confidence"):
                session.add(
                    EnrichmentRecord(
                        prospect_id=prospect.id,
                        source="manual",
                        source_label=low[0],
                        field="active_listings",
                        value=low[1],
                        confidence=low[2],
                        collected_at=now - timedelta(days=7),
                    )
                )
            session.add(
                ProspectEvent(
                    prospect_id=prospect.id,
                    type="imported",
                    payload={"source": "Lista demonstrativa"},
                    actor_type=ActorType.AUTOMATION,
                    created_at=now - timedelta(days=10),
                )
            )
            for type_, days, channel in row.get("touches", []) + row.get("events", []):
                session.add(
                    ProspectEvent(
                        prospect_id=prospect.id,
                        type=type_,
                        channel=EventChannel(channel),
                        payload={},
                        actor_type=ActorType.STAFF
                        if type_ == "call_logged"
                        else ActorType.AUTOMATION,
                        created_at=now - timedelta(days=days),
                    )
                )
            if task := row.get("task"):
                session.add(
                    ProspectTask(
                        prospect_id=prospect.id, title=task[0], due_at=now + timedelta(days=task[1])
                    )
                )
        await session.commit()
        run = await scorer.run_scores(session, trigger="backfill")
        print(f"{len(rows)} demo prospects, score run {run.id} ({run.scored_count} scored)")


if __name__ == "__main__":
    asyncio.run(seed())
