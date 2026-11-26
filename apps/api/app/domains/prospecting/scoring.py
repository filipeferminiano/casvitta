"""Prospect scoring: pure functions, no database. Weights and thresholds come from a versioned
config file (score_config/<version>.json); changing them means a new version, never an edit.

- Gates before scoring: CRECI not active, or no office/listings in São Paulo city -> excluded;
  no contact point at all -> parked (scored, quadrant "park").
- P (potential) = Σ weight × percentile over the components that have data, weights renormalised;
  coverage = share of weight with data. Coverage below the minimum flags "dados insuficientes":
  no quadrant until a person reviews it. Percentiles are mid-ranks across the eligible base, so
  ties share the average rank.
- E0 (predicted engagement) = Σ weight × input (0-100) over the inputs that have data.
- E1 (observed engagement) = min(cap, Σ points × 0.5^(age_days / half_life)) over the listed
  event types only. An opt-out sets E to 0.
- E = (1 − α)·E0 + α·E1, α = min(1, touches / 3); touches = messages sent + calls logged.
- Priority = P × E / 100. Quadrants: P and E against the 60/60 threshold.
"""

from __future__ import annotations

import json
import math
from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.domains.prospecting.models import ProspectKind, Quadrant

CONFIG_DIR = Path(__file__).parent / "score_config"
CURRENT_VERSION = "v1.0"
P_COMPONENTS = (
    "inventory",
    "neighborhood_fit",
    "segment_fit",
    "scale",
    "velocity",
    "uniqueness",
)
E0_INPUTS = ("digital_activity", "reachability", "channel_openness", "career_stage", "warm_path")


@dataclass(frozen=True, slots=True)
class ScoreConfig:
    model_version: str
    p_weights: dict[str, float]
    e0_weights: dict[str, float]
    p_threshold: float
    e_threshold: float
    coverage_minimum: float
    e1_points: dict[str, float]
    half_life_days: float
    e1_cap: float
    blend_touches: int
    focus_neighborhoods: tuple[str, ...]
    segment_band_cents: tuple[int, int]
    career_peak_years: tuple[int, int]
    raw: dict[str, Any] = field(compare=False)


@lru_cache
def load_config(version: str = CURRENT_VERSION) -> ScoreConfig:
    raw = json.loads((CONFIG_DIR / f"{version}.json").read_text())
    return ScoreConfig(
        model_version=raw["model_version"],
        p_weights=raw["p_weights"],
        e0_weights=raw["e0_weights"],
        p_threshold=raw["quadrant_threshold"]["p"],
        e_threshold=raw["quadrant_threshold"]["e"],
        coverage_minimum=raw["coverage_minimum"],
        e1_points=raw["e1"]["points"],
        half_life_days=raw["e1"]["half_life_days"],
        e1_cap=raw["e1"]["cap"],
        blend_touches=raw["blend_touches"],
        focus_neighborhoods=tuple(raw["focus_neighborhoods"]),
        segment_band_cents=(raw["segment_band_cents"][0], raw["segment_band_cents"][1]),
        career_peak_years=(raw["career_peak_years"][0], raw["career_peak_years"][1]),
        raw=raw,
    )


# ------------------------------------------------------------------ gates


@dataclass(frozen=True, slots=True)
class GateInput:
    creci_active: bool
    in_sao_paulo: bool  # office in the city, or listings in its neighbourhoods
    has_contact_point: bool
    suppressed: bool


def gate(item: GateInput) -> str | None:
    """None: score it. "parked": score it, quadrant park. Anything else: excluded, with why."""
    if item.suppressed:
        return "suppressed"
    if not item.creci_active:
        return "creci_not_active"
    if not item.in_sao_paulo:
        return "outside_sao_paulo"
    if not item.has_contact_point:
        return "parked"
    return None


# ------------------------------------------------------------------ measured values (raw)


@dataclass(frozen=True, slots=True)
class Measured:
    """What was measured for one prospect. None = no data for that component."""

    active_listings: int | None = None
    focus_matches: int | None = None  # how many of our focus neighbourhoods they work in
    median_price_cents: int | None = None
    kind: ProspectKind = ProspectKind.PF
    team_size: int | None = None
    linked_to_agency: bool = False
    new_listings_30d: int | None = None
    exclusive_share: float | None = None  # 0-1


def raw_components(m: Measured, config: ScoreConfig) -> dict[str, float | None]:
    """Each component as a number to rank (bigger is better), or None without data."""
    low, high = config.segment_band_cents
    segment: float | None = None
    if m.median_price_cents is not None and m.median_price_cents > 0:
        if low <= m.median_price_cents <= high:
            segment = 1.0
        else:
            edge = low if m.median_price_cents < low else high
            segment = max(0.0, 1.0 - abs(math.log(m.median_price_cents / edge)))
    if m.kind == ProspectKind.PJ:
        scale = 2.0 + math.log(m.team_size) if m.team_size and m.team_size > 1 else 2.0
    else:
        scale = 1.5 if m.linked_to_agency else 1.0
    return {
        "inventory": math.log1p(m.active_listings) if m.active_listings is not None else None,
        "neighborhood_fit": float(m.focus_matches) if m.focus_matches is not None else None,
        "segment_fit": segment,
        "scale": scale,
        "velocity": float(m.new_listings_30d) if m.new_listings_30d is not None else None,
        "uniqueness": m.exclusive_share,
    }


# ------------------------------------------------------------------ percentiles


@dataclass(frozen=True, slots=True)
class Distribution:
    """Sorted values of one component across the eligible base (stored with the run)."""

    values: tuple[float, ...]

    @classmethod
    def of(cls, values: Iterable[float | None]) -> Distribution:
        return cls(tuple(sorted(v for v in values if v is not None)))

    def percentile(self, value: float) -> float:
        """Mid-rank percentile, 0-100: (below + equal / 2) / n. Ties share the average rank."""
        n = len(self.values)
        if n == 0:
            return 50.0
        below = bisect_left(self.values, value)
        equal = bisect_right(self.values, value) - below
        return 100.0 * (below + equal / 2) / n


# ------------------------------------------------------------------ P


@dataclass(frozen=True, slots=True)
class PResult:
    p: float
    coverage: float
    components: dict[str, dict[str, float | None]]  # weight, raw, percentile, points


def potential(percentiles: Mapping[str, float | None], config: ScoreConfig) -> PResult:
    """P over the components with data, weights renormalised; coverage = weight available."""
    available = {k: v for k, v in percentiles.items() if v is not None and k in config.p_weights}
    coverage = sum(config.p_weights[k] for k in available)
    components: dict[str, dict[str, float | None]] = {}
    total = 0.0
    for key in P_COMPONENTS:
        weight = config.p_weights[key]
        pct = percentiles.get(key)
        points = weight * pct if pct is not None else None
        if points is not None:
            total += points
        components[key] = {"weight": weight, "percentile": pct, "points": points}
    p = total / coverage if coverage > 0 else 0.0
    return PResult(p=round(p, 2), coverage=round(coverage, 4), components=components)


# ------------------------------------------------------------------ E0


@dataclass(frozen=True, slots=True)
class E0Input:
    has_google_profile: bool | None = None
    instagram_followers: int | None = None
    has_website: bool | None = None
    has_email: bool = False
    has_mobile: bool = False
    has_landline: bool = False
    verified_contact: bool = False
    email_open: bool = False  # e-mail consent granted (legitimate interest), not revoked
    whatsapp_opt_in: bool = False
    registered_year: int | None = None
    warm_path: bool = False


def career_stage(years: int, peak: tuple[int, int]) -> float:
    """Inverted U: full marks inside the peak (1-8 years), lower for very new or long careers."""
    low, high = peak
    if years < low:
        return 60.0
    if years <= high:
        return 100.0
    return max(20.0, 100.0 - 4.0 * (years - high))


def e0_inputs(item: E0Input, now: datetime, config: ScoreConfig) -> dict[str, float | None]:
    digital: float | None = None
    if any(
        v is not None for v in (item.has_google_profile, item.instagram_followers, item.has_website)
    ):
        digital = 0.0
        if item.has_google_profile:
            digital += 40
        if item.instagram_followers:
            digital += min(40.0, 10.0 * math.log10(1 + item.instagram_followers))
        if item.has_website:
            digital += 20
    reach = (
        (40 if item.has_email else 0)
        + (40 if item.has_mobile else (20 if item.has_landline else 0))
        + (20 if item.verified_contact else 0)
    )
    openness = (50 if item.email_open else 0) + (50 if item.whatsapp_opt_in else 0)
    career = (
        career_stage(now.year - item.registered_year, config.career_peak_years)
        if item.registered_year
        else None
    )
    return {
        "digital_activity": round(min(100.0, digital), 1) if digital is not None else None,
        "reachability": float(min(100, reach)),
        "channel_openness": float(openness),
        "career_stage": career,
        "warm_path": 100.0 if item.warm_path else 0.0,
    }


def e0_score(inputs: Mapping[str, float | None], config: ScoreConfig) -> float:
    available = {k: v for k, v in inputs.items() if v is not None}
    weight = sum(config.e0_weights[k] for k in available)
    if weight == 0:
        return 0.0
    return round(sum(config.e0_weights[k] * v for k, v in available.items()) / weight, 2)


# ------------------------------------------------------------------ E1, blend, quadrant


@dataclass(frozen=True, slots=True)
class ScoredEvent:
    type: str
    at: datetime


def e1_score(
    events: Sequence[ScoredEvent], now: datetime, config: ScoreConfig
) -> tuple[float, list[dict[str, Any]]]:
    """Decayed points of the listed event types. Other types never score."""
    rows: list[dict[str, Any]] = []
    total = 0.0
    for event in sorted(events, key=lambda e: e.at):
        points = config.e1_points.get(event.type)
        if points is None:
            continue
        age = max(0.0, (now - event.at).total_seconds() / 86400)
        decayed = points * 0.5 ** (age / config.half_life_days)
        total += decayed
        rows.append(
            {
                "type": event.type,
                "at": event.at.isoformat(),
                "points": points,
                "age_days": round(age, 3),
                "decayed": round(decayed, 2),
            }
        )
    return round(min(config.e1_cap, total), 2), rows


def blend_alpha(touches: int, config: ScoreConfig) -> float:
    return min(1.0, touches / config.blend_touches)


def engagement(
    e0: float, e1: float, touches: int, opted_out: bool, config: ScoreConfig
) -> tuple[float, float]:
    """(E, α). An opt-out makes E zero."""
    alpha = blend_alpha(touches, config)
    if opted_out:
        return 0.0, alpha
    return round((1 - alpha) * e0 + alpha * e1, 2), alpha


def priority(p: float, e: float) -> float:
    return round(p * e / 100, 2)


def quadrant(p: float, e: float, config: ScoreConfig) -> Quadrant:
    high_p = p >= config.p_threshold
    high_e = e >= config.e_threshold
    if high_p and high_e:
        return Quadrant.CLOSE_NOW
    if high_p:
        return Quadrant.WIN_ATTENTION
    if high_e:
        return Quadrant.SELF_SERVE
    return Quadrant.PARK


def drivers(
    components: Mapping[str, Mapping[str, float | None]],
    e1_rows: Sequence[Mapping[str, Any]],
    limit: int = 3,
) -> list[dict[str, Any]]:
    """The factors that weighed most ("Por que está aqui?"): biggest P points, then E1 events."""
    scored = [
        {"kind": "p", "key": key, "points": c["points"], "percentile": c["percentile"]}
        for key, c in components.items()
        if c.get("points") is not None
    ]
    scored += [
        {"kind": "e1", "key": row["type"], "points": row["decayed"], "percentile": None}
        for row in e1_rows
    ]
    scored.sort(key=lambda d: d["points"] or 0, reverse=True)
    return scored[:limit]
