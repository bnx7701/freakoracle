"""FREAKORACLE financial calculations."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN


@dataclass(frozen=True)
class FinancialResult:
    reported_units: int
    confirmed_units: int | None
    contribution_per_unit: Decimal
    reported_value_usd: Decimal | None
    confirmed_value_usd: Decimal | None
    evidence_status: str


def calculate_ad_value(
    reported_units,
    confirmed_units,
    contribution_per_unit,
):
    rate = Decimal(str(contribution_per_unit))

    if rate < 0:
        raise ValueError("Contribution rate cannot be negative")

    if reported_units < 0:
        raise ValueError("Reported units cannot be negative")

    if confirmed_units is not None:
        if confirmed_units < 0 or confirmed_units > reported_units:
            raise ValueError("Invalid confirmed unit count")

    reported_value = Decimal(reported_units) * rate

    confirmed_value = (
        Decimal(confirmed_units) * rate
        if confirmed_units is not None
        else None
    )

    status = (
        "confirmed"
        if confirmed_units is not None
        else "reported_unsettled"
    )

    return FinancialResult(
        reported_units=reported_units,
        confirmed_units=confirmed_units,
        contribution_per_unit=rate,
        reported_value_usd=reported_value,
        confirmed_value_usd=confirmed_value,
        evidence_status=status,
    )


def calculate_projected_units(budget, unit_cost):
    budget = Decimal(str(budget))
    unit_cost = Decimal(str(unit_cost))

    if budget < 0 or unit_cost <= 0:
        raise ValueError("Invalid budget or unit cost")

    return int(
        (budget / unit_cost).to_integral_value(rounding=ROUND_DOWN)
    )


def calculate_remaining_budget(budget, allocation):
    budget = Decimal(str(budget))
    allocation = Decimal(str(allocation))

    if budget < 0 or allocation < 0:
        raise ValueError("Budget and allocation must be non-negative")

    if allocation > budget:
        raise ValueError("Allocation exceeds budget")

    return budget - allocation
