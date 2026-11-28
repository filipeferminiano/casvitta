"""Casvitta's paid-price estimate for a bank listing: the "Quanto vale" method, unchanged.

Same groups and rules as app/domains/market_data/valuation.py (comparable ITBI sales, gates on
group size, confidence). Area: what the bank calls "área total" for apartments (ITBI's built area
includes common areas), the larger area for houses; listings with a suspect area are not valued.
Land, commercial and rural properties are not in the ITBI residential data.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.bank_listings.models import BankListing, EstimateConfidence
from app.domains.market_data.models import PropertyKind
from app.domains.market_data.valuation import ValuationRules, comparable_groups, estimate
from app.integrations.caixa.parse import BankPropertyType

KINDS = {
    BankPropertyType.APARTMENT: PropertyKind.APARTMENT,
    BankPropertyType.HOUSE: PropertyKind.HOUSE,
}
MIN_AREA, MAX_AREA = Decimal(10), Decimal(2_000)  # the tool's accepted range


def valuation_area(listing: BankListing) -> Decimal | None:
    if listing.area_suspect:
        return None
    if listing.property_type == BankPropertyType.APARTMENT:
        area = listing.area_total_m2 or listing.area_private_m2
    else:
        values = [a for a in (listing.area_total_m2, listing.area_private_m2) if a]
        area = max(values) if values else None
    return area if area is not None and MIN_AREA < area <= MAX_AREA else None


def clear_estimate(listing: BankListing) -> None:
    listing.estimate_center_cents = None
    listing.estimate_low_cents = None
    listing.estimate_high_cents = None
    listing.estimate_confidence = None
    listing.estimate_comparables = None
    listing.estimate_basis = None


async def value_listing(
    session: AsyncSession, listing: BankListing, rules: ValuationRules, window_end: date
) -> None:
    """Sets (or clears) the estimate fields; ``estimate_window_end`` records the data window."""
    clear_estimate(listing)
    listing.estimate_window_end = window_end
    kind = KINDS.get(listing.property_type)
    area = valuation_area(listing)
    if kind is None or area is None or listing.neighborhood_id is None:
        return
    groups = await comparable_groups(
        session,
        neighborhood_id=listing.neighborhood_id,
        street_id=listing.street_id,
        kind=kind,
        area_m2=area,
        year=None,
        window_end=window_end,
        rules=rules,
    )
    result = estimate(groups, area, rules)
    if result is None:
        return
    listing.estimate_center_cents = result.center_cents
    listing.estimate_low_cents = result.low_cents
    listing.estimate_high_cents = result.high_cents
    listing.estimate_confidence = EstimateConfidence(result.confidence)
    listing.estimate_comparables = result.comparables
    listing.estimate_basis = result.basis
