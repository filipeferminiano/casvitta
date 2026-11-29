"""What to crawl first (pure functions; weights in priority_config/v1.toml).

street_priority = impressions_28d × position_weight(avg_position) × gap
gap = max(0, target − live_total) / target, never below the floor
agency_priority = Σ over target streets of street_priority × est_listings, × crawlability
"""

from __future__ import annotations

import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

CONFIG_DIR = Path(__file__).parent / "priority_config"
Crawlability = Literal["platform_parser", "json_ld", "llm_only", "blocked"]


@dataclass(frozen=True, slots=True)
class PriorityConfig:
    version: int
    bands: tuple[tuple[float, float], ...]
    beyond: float
    no_data: float
    gap_floor: float
    crawlability: dict[str, float]


@lru_cache
def load_config(name: str = "v1") -> PriorityConfig:
    raw: dict[str, Any] = tomllib.loads((CONFIG_DIR / f"{name}.toml").read_text(encoding="utf-8"))
    weights = raw["position_weight"]
    return PriorityConfig(
        version=int(raw["version"]),
        bands=tuple((float(upper), float(weight)) for upper, weight in weights["bands"]),
        beyond=float(weights["beyond"]),
        no_data=float(weights["no_data"]),
        gap_floor=float(raw["gap"]["floor"]),
        crawlability={k: float(v) for k, v in raw["crawlability"].items()},
    )


def position_weight(avg_position: float | None, config: PriorityConfig) -> float:
    if avg_position is None:
        return config.no_data
    for upper, weight in config.bands:
        if avg_position <= upper:
            return weight
    return config.beyond


def gap(live_total: int, target_per_street: int, config: PriorityConfig) -> float:
    if target_per_street <= 0:
        return config.gap_floor
    share = max(0, target_per_street - live_total) / target_per_street
    return max(config.gap_floor, share)


def street_priority(
    impressions_28d: int,
    avg_position: float | None,
    live_total: int,
    target_per_street: int,
    config: PriorityConfig,
) -> tuple[float, dict[str, float | int]]:
    """The priority and its components, as BO32 shows them."""
    weight = position_weight(avg_position, config)
    street_gap = gap(live_total, target_per_street, config)
    value = round(impressions_28d * weight * street_gap, 3)
    return value, {
        "impressions_28d": impressions_28d,
        "position_weight": weight,
        "gap": round(street_gap, 4),
        "live_total": live_total,
        "config_version": config.version,
    }


def agency_priority(
    streets: Iterable[tuple[float, int]], crawlability: Crawlability, config: PriorityConfig
) -> float:
    """``streets``: (street_priority, estimated listings of the agency on that street)."""
    total = sum(priority * max(0, listings) for priority, listings in streets)
    return round(total * config.crawlability[crawlability], 3)
