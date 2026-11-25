"""Database objects of the prospecting domain that SQLAlchemy models cannot express.

- The pre-registered hypotheses H1-H3 (BO20), seeded with the tables.
- A trigger that makes their registered fields immutable once any prospect has been contacted:
  only status and result fields change after that.

Migration 0027 holds a frozen copy of this SQL; tests/test_prospecting_units.py checks they
match. Change both through a new migration, never in place.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Connection, Table, event, insert, text

# Contacts count from the first outbound message or logged call (prospect_events types).
CONTACT_EVENT_TYPES = "('message_sent', 'call_logged')"

LOCK_FUNCTION = """
CREATE OR REPLACE FUNCTION prospecting_hypotheses_lock() RETURNS trigger
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM prospect_events WHERE type IN @CONTACT_TYPES@) THEN
    IF TG_OP = 'DELETE' THEN
      RAISE EXCEPTION 'pre-registered hypotheses cannot be deleted after the first contact';
    END IF;
    IF NEW.key IS DISTINCT FROM OLD.key
       OR NEW.statement IS DISTINCT FROM OLD.statement
       OR NEW.metric IS DISTINCT FROM OLD.metric
       OR NEW.comparator IS DISTINCT FROM OLD.comparator
       OR NEW.threshold IS DISTINCT FROM OLD.threshold
       OR NEW.confirm_rule IS DISTINCT FROM OLD.confirm_rule
       OR NEW.minimum_sample IS DISTINCT FROM OLD.minimum_sample
       OR NEW.evaluation_rule IS DISTINCT FROM OLD.evaluation_rule
       OR NEW.registered_at IS DISTINCT FROM OLD.registered_at THEN
      RAISE EXCEPTION 'pre-registered hypothesis fields are immutable after the first contact';
    END IF;
  END IF;
  IF TG_OP = 'DELETE' THEN
    RETURN OLD;
  END IF;
  RETURN NEW;
END;
$$;
""".replace("@CONTACT_TYPES@", CONTACT_EVENT_TYPES)

# Population (decision C, 25/11/2026): the registered result uses everyone contacted; a
# holdout-only figure is reported next to it, never in its place.
_EVAL = {"population": "all_contacted", "secondary_population": "holdout_only"}
HYPOTHESES = [
    {
        "id": uuid.UUID("6f1f1a52-0d3e-4b55-9a1e-000000000001"),
        "key": "H1",
        "statement": "Quartil superior de P traz ≥ 3× anúncios no dia 90",
        "metric": "listings_day90_ratio_top_quartile_p",
        "comparator": ">=",
        "threshold": 3,
        "confirm_rule": "Confirma se a razão ≥ 3 e o IC 95% não inclui 1.",
        "minimum_sample": 300,
        "evaluation_rule": {**_EVAL, "evaluable": "90_days_after_minimum_sample"},
        "status": "collecting",
    },
    {
        "id": uuid.UUID("6f1f1a52-0d3e-4b55-9a1e-000000000002"),
        "key": "H2",
        "statement": "Quartil superior de E0 responde ≥ 2×",
        "metric": "reply_rate_ratio_top_quartile_e0",
        "comparator": ">=",
        "threshold": 2,
        "confirm_rule": "Confirma se a razão ≥ 2 e o IC 95% não inclui 1.",
        "minimum_sample": 300,
        "evaluation_rule": {**_EVAL, "evaluable": "at_minimum_sample"},
        "status": "collecting",
    },
    {
        "id": uuid.UUID("6f1f1a52-0d3e-4b55-9a1e-000000000003"),
        "key": "H3",
        "statement": "E0 separa quem responde com AUC ≥ 0,60",
        "metric": "auc_e0_reply",
        "comparator": ">=",
        "threshold": 0.6,
        # Decision D (25/11/2026): the point estimate decides; the CI is shown, not required.
        "confirm_rule": "Confirma se a AUC ≥ 0,60.",
        "minimum_sample": 300,
        "evaluation_rule": {**_EVAL, "evaluable": "at_minimum_sample"},
        "status": "collecting",
    },
]

TRIGGER = (
    "CREATE TRIGGER prospecting_hypotheses_locked BEFORE UPDATE OR DELETE "
    "ON prospecting_hypotheses FOR EACH ROW EXECUTE FUNCTION prospecting_hypotheses_lock()"
)


def attach(table: Table) -> None:
    """Runs on metadata.create_all (tests, local setup); Alembic runs the migration instead."""

    @event.listens_for(table, "after_create")
    def _after_create(target: Table, connection: Connection, **_: Any) -> None:
        connection.execute(insert(target), HYPOTHESES)
        connection.execute(text(LOCK_FUNCTION))
        connection.execute(text(TRIGGER))
