"""Scoring math on fixtures (pure functions): percentiles with ties, renormalisation and coverage,
E1 decay, blend, quadrants, gates, and Marina Okada from 18-prospect-360."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.domains.prospecting.models import ProspectKind, Quadrant
from app.domains.prospecting.scoring import (
    Distribution,
    E0Input,
    GateInput,
    Measured,
    ScoredEvent,
    career_stage,
    drivers,
    e0_inputs,
    e0_score,
    e1_score,
    engagement,
    gate,
    load_config,
    potential,
    priority,
    quadrant,
    raw_components,
)

SP = ZoneInfo("America/Sao_Paulo")
CONFIG = load_config()


def test_config_is_versioned_and_weights_sum_to_one() -> None:
    assert CONFIG.model_version == "v1.0"
    assert sum(CONFIG.p_weights.values()) == pytest.approx(1)
    assert sum(CONFIG.e0_weights.values()) == pytest.approx(1)
    assert (CONFIG.p_threshold, CONFIG.e_threshold) == (60, 60)


def test_percentiles_average_ties() -> None:
    dist = Distribution.of([1, 2, 2, 2, 5, None])
    assert dist.percentile(1) == pytest.approx(10)  # (0 + 1/2) / 5
    assert dist.percentile(2) == pytest.approx(50)  # (1 + 3/2) / 5: the three 2s share a rank
    assert dist.percentile(5) == pytest.approx(90)
    assert dist.percentile(3) == pytest.approx(80)  # not in the base: everything below counts
    assert Distribution.of([]).percentile(7) == 50


def test_marina_p_is_82_from_the_six_components() -> None:
    # 18-prospect-360: weights 30/20/15/15/10/10 and percentiles 92/85/78/60/88/79.
    percentiles = {
        "inventory": 92,
        "neighborhood_fit": 85,
        "segment_fit": 78,
        "scale": 60,
        "velocity": 88,
        "uniqueness": 79,
    }
    result = potential(percentiles, CONFIG)
    points = [result.components[k]["points"] for k in percentiles]
    assert points == pytest.approx([27.6, 17.0, 11.7, 9.0, 8.8, 7.9])
    assert result.p == pytest.approx(82.0) and result.coverage == pytest.approx(1)


def test_missing_components_renormalise_and_report_coverage() -> None:
    result = potential(
        {
            "inventory": 80,
            "neighborhood_fit": 40,
            "segment_fit": None,
            "scale": 60,
            "velocity": None,
            "uniqueness": None,
        },
        CONFIG,
    )
    assert result.coverage == pytest.approx(0.65)
    assert result.p == pytest.approx((0.3 * 80 + 0.2 * 40 + 0.15 * 60) / 0.65, abs=0.01)
    assert result.components["segment_fit"]["points"] is None
    thin = potential({"inventory": None, "scale": 90}, CONFIG)
    assert thin.coverage == pytest.approx(0.15) and thin.coverage < CONFIG.coverage_minimum


def test_e1_decays_with_a_30_day_half_life_and_ignores_other_events() -> None:
    now = datetime(2026, 11, 25, 4, 10, tzinfo=SP)
    events = [
        ScoredEvent("replied", now - timedelta(days=30)),
        ScoredEvent("demo_booked", now),
        ScoredEvent("imported", now),  # not a scoring event
        ScoredEvent("demo_proximity", now),  # removed from the mockup: never scores
    ]
    e1, rows = e1_score(events, now, CONFIG)
    assert [r["type"] for r in rows] == ["replied", "demo_booked"]
    assert rows[0]["decayed"] == pytest.approx(7.5)
    assert e1 == pytest.approx(37.5)
    many = [ScoredEvent("ten_listings", now)] * 3
    assert e1_score(many, now, CONFIG)[0] == 100  # capped


def test_blend_and_opt_out() -> None:
    assert engagement(60, 90, 0, False, CONFIG) == (60, 0)
    e, alpha = engagement(60, 90, 1, False, CONFIG)
    assert alpha == pytest.approx(1 / 3) and e == pytest.approx(70)
    assert engagement(60, 90, 5, False, CONFIG) == (90, 1)
    assert engagement(60, 90, 2, True, CONFIG)[0] == 0


def test_marina_e_is_recomputed_from_the_corrected_events() -> None:
    """The mockup's 71 used a "Proximidade da demo" row (removed) and a 60 % blend. The formula:
    E0 from its five inputs, E1 from three events at their real times, α = 2/3 for two touches."""
    scored_at = datetime(2026, 11, 25, 4, 10, tzinfo=SP)
    e0 = e0_score(
        {
            "digital_activity": 72,
            "reachability": 80,
            "channel_openness": 65,
            "career_stage": 70,
            "warm_path": 0,
        },
        CONFIG,
    )
    assert e0 == pytest.approx(57.5)  # the mockup printed 64 for these same inputs
    e1, rows = e1_score(
        [
            ScoredEvent("replied", datetime(2026, 11, 19, 11, 2, tzinfo=SP)),
            ScoredEvent("positive_reply", datetime(2026, 11, 19, 11, 2, tzinfo=SP)),
            ScoredEvent("demo_booked", datetime(2026, 11, 21, 18, 40, tzinfo=SP)),
        ],
        scored_at,
        CONFIG,
    )
    assert [r["decayed"] for r in rows] == pytest.approx([13.14, 21.91, 27.74], abs=0.01)
    e, alpha = engagement(e0, e1, touches=2, opted_out=False, config=CONFIG)
    expected = (1 - 2 / 3) * e0 + (2 / 3) * e1
    assert alpha == pytest.approx(2 / 3) and e == pytest.approx(expected, abs=0.01)
    assert e == pytest.approx(61.0, abs=0.1)
    assert quadrant(82, e, CONFIG) == Quadrant.CLOSE_NOW
    assert priority(82, e) == pytest.approx(82 * e / 100, abs=0.01)


@pytest.mark.parametrize(
    ("p", "e", "expected"),
    [
        (60, 60, Quadrant.CLOSE_NOW),
        (91, 38, Quadrant.WIN_ATTENTION),
        (41, 77, Quadrant.SELF_SERVE),
        (22, 18, Quadrant.PARK),
        (59.99, 99, Quadrant.SELF_SERVE),
    ],
)
def test_quadrants(p: float, e: float, expected: Quadrant) -> None:
    assert quadrant(p, e, CONFIG) == expected


def test_gates() -> None:
    ok = GateInput(creci_active=True, in_sao_paulo=True, has_contact_point=True, suppressed=False)
    assert gate(ok) is None
    assert gate(GateInput(False, True, True, False)) == "creci_not_active"
    assert gate(GateInput(True, False, True, False)) == "outside_sao_paulo"
    assert gate(GateInput(True, True, False, False)) == "parked"
    assert gate(GateInput(True, True, True, True)) == "suppressed"


def test_raw_components() -> None:
    pf = raw_components(
        Measured(active_listings=46, focus_matches=2, median_price_cents=120_000_000), CONFIG
    )
    assert pf["inventory"] == pytest.approx(3.850, abs=0.001)  # log(1 + 46)
    assert pf["segment_fit"] == 1 and pf["scale"] == 1 and pf["velocity"] is None
    pj = raw_components(Measured(kind=ProspectKind.PJ, team_size=9), CONFIG)
    solo = raw_components(Measured(kind=ProspectKind.PJ, team_size=1), CONFIG)
    linked = raw_components(Measured(linked_to_agency=True), CONFIG)
    assert pj["scale"] > solo["scale"] > linked["scale"] > pf["scale"]  # type: ignore[operator]
    cheap = raw_components(Measured(median_price_cents=20_000_000), CONFIG)
    assert 0 < cheap["segment_fit"] < 1  # type: ignore[operator]


def test_career_stage_is_an_inverted_u() -> None:
    assert career_stage(0, (1, 8)) == 60
    assert career_stage(1, (1, 8)) == career_stage(8, (1, 8)) == 100
    assert career_stage(18, (1, 8)) == 60
    assert career_stage(40, (1, 8)) == 20


def test_e0_inputs_from_what_we_know() -> None:
    now = datetime(2026, 11, 25, tzinfo=SP)
    inputs = e0_inputs(
        E0Input(
            has_google_profile=True,
            has_email=True,
            has_mobile=True,
            email_open=True,
            registered_year=2014,
        ),
        now,
        CONFIG,
    )
    assert inputs == {
        "digital_activity": 40.0,
        "reachability": 80.0,
        "channel_openness": 50.0,
        "career_stage": 84.0,
        "warm_path": 0.0,
    }
    bare = e0_inputs(E0Input(), now, CONFIG)
    assert bare["digital_activity"] is None and bare["career_stage"] is None


def test_drivers_are_the_biggest_contributions() -> None:
    components = potential(
        {"inventory": 92, "neighborhood_fit": 85, "scale": 60}, CONFIG
    ).components
    top = drivers(components, [{"type": "replied", "decayed": 13.1}])
    assert [d["key"] for d in top] == ["inventory", "neighborhood_fit", "replied"]
