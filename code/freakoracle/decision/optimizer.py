
"""FREAKORACLE deterministic budget optimizer.

Allocates discrete units under request and shared-scope budgets.
Unknown objective evidence is excluded, never replaced with zero.
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_DOWN
from typing import Any


SUPPORTED_OBJECTIVES = {
    "net_value",
    "cost_per_outcome",
    "max_confirmed_outcomes",
}


@dataclass(frozen=True)
class Allocation:
    scope_id: str
    ad_id: str
    units: int
    unit_cost_usd: Decimal
    allocated_usd: Decimal
    objective_value: Decimal
    objective: str


@dataclass(frozen=True)
class OptimizationResult:
    objective: str
    budget_usd: Decimal
    allocated_usd: Decimal
    unallocated_budget_usd: Decimal
    allocations: tuple[Allocation, ...]
    excluded_candidates: tuple[dict[str, str], ...]
    status: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "objective": self.objective,
            "budget_usd": str(self.budget_usd),
            "allocated_usd": str(self.allocated_usd),
            "unallocated_budget_usd": str(
                self.unallocated_budget_usd
            ),
            "status": self.status,
            "allocations": [
                {
                    "scope_id": item.scope_id,
                    "ad_id": item.ad_id,
                    "units": item.units,
                    "unit_cost_usd": str(item.unit_cost_usd),
                    "allocated_usd": str(item.allocated_usd),
                    "objective_value": str(item.objective_value),
                }
                for item in self.allocations
            ],
            "excluded_candidates": list(self.excluded_candidates),
        }


def _get(record, key, default=None):
    if isinstance(record, dict):
        return record.get(key, default)
    return getattr(record, key, default)


def _decimal(value):
    if value is None or value == "":
        return None
    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _positive_integer(value, default=None):
    if value is None or value == "":
        return default
    try:
        number = int(value)
        if number < 0 or str(number) != str(value).strip():
            return None
        return number
    except (ValueError, TypeError):
        return None


def _objective_score(candidate, objective):
    """Return the objective value per discrete allocation unit."""

    if objective == "net_value":
        return _decimal(_get(candidate, "net_value_per_unit"))

    if objective == "cost_per_outcome":
        return _decimal(_get(candidate, "cost_per_outcome_usd"))

    if objective == "max_confirmed_outcomes":
        return _decimal(
            _get(candidate, "confirmed_outcomes_per_unit")
        )

    return None


def _rank(candidate, objective, score, unit_cost):
    """Higher scores are better for all supported objectives."""

    if objective == "net_value":
        # Maximize net value per dollar spent.
        return score / unit_cost

    if objective == "cost_per_outcome":
        # Minimize cost per outcome.
        return -score

    if objective == "max_confirmed_outcomes":
        # Maximize confirmed outcomes per dollar spent.
        return score / unit_cost

    raise ValueError(f"Unsupported objective: {objective}")


def optimize_allocations(
    request,
    candidates,
    *,
    budget_usd=None,
):
    """Allocate budget among candidates that passed hard constraints.

    Candidate fields:
      scope_id, ad_id, allowed, max_spend_usd,
      scope_budget_usd, unit_cost_usd, max_units

    Objective-specific fields:
      net_value_per_unit
      cost_per_outcome_usd
      confirmed_outcomes_per_unit

    `scope_budget_usd` is shared by every candidate in the same scope.
    `max_spend_usd` is the individual candidate spending ceiling.
    """

    objective = _get(request, "objective")

    if objective not in SUPPORTED_OBJECTIVES:
        raise ValueError(f"Unsupported objective: {objective}")

    request_budget = (
        _decimal(budget_usd)
        if budget_usd is not None
        else _decimal(_get(request, "budget_usd"))
    )

    if request_budget is None or request_budget < 0:
        raise ValueError("A valid non-negative budget is required.")

    prepared = []
    excluded = []

    for candidate in candidates:
        scope_id = str(_get(candidate, "scope_id", ""))
        ad_id = str(_get(candidate, "ad_id", ""))

        def exclude(reason):
            excluded.append({
                "scope_id": scope_id,
                "ad_id": ad_id,
                "reason": reason,
            })

        if _get(candidate, "allowed") is not True:
            exclude("Candidate did not pass all hard constraints.")
            continue

        if not scope_id or not ad_id:
            exclude("Missing scope_id or ad_id.")
            continue

        unit_cost = _decimal(_get(candidate, "unit_cost_usd"))
        if unit_cost is None or unit_cost <= 0:
            exclude("Unit cost is missing or invalid.")
            continue

        score = _objective_score(candidate, objective)
        if score is None:
            exclude(
                f"Required evidence for objective '{objective}' is unavailable."
            )
            continue

        if objective == "cost_per_outcome" and score <= 0:
            exclude("Cost per outcome must be positive.")
            continue

        if objective in (
            "net_value",
            "max_confirmed_outcomes",
        ) and score < 0:
            exclude("Objective value cannot be negative.")
            continue

        max_units = _positive_integer(
            _get(candidate, "max_units"),
            default=1,
        )
        if max_units is None:
            exclude("Maximum units is invalid.")
            continue

        candidate_cap = _decimal(
            _get(candidate, "max_spend_usd")
        )
        if candidate_cap is None or candidate_cap < 0:
            exclude("Candidate spending cap is unknown or invalid.")
            continue

        scope_cap = _decimal(
            _get(candidate, "scope_budget_usd")
        )
        if scope_cap is None or scope_cap < 0:
            exclude("Shared scope budget is unknown or invalid.")
            continue

        prepared.append({
            "scope_id": scope_id,
            "ad_id": ad_id,
            "unit_cost": unit_cost,
            "score": score,
            "rank": _rank(
                candidate, objective, score, unit_cost
            ),
            "max_units": max_units,
            "candidate_cap": candidate_cap,
            "scope_cap": scope_cap,
        })

    # A scope has one shared cap. Conflicting caps are treated
    # conservatively by applying the lowest supplied value.
    scope_caps = {}
    for item in prepared:
        scope_id = item["scope_id"]
        cap = item["scope_cap"]
        scope_caps[scope_id] = min(
            scope_caps.get(scope_id, cap),
            cap,
        )

    # Deterministic tie-breaking by scope and ad identifiers.
    prepared.sort(
        key=lambda item: (
            -item["rank"],
            item["scope_id"],
            item["ad_id"],
        )
    )

    remaining = request_budget
    spent_by_scope = {}
    allocations = []

    for item in prepared:
        if remaining <= 0:
            break

        scope_id = item["scope_id"]

        scope_remaining = (
            scope_caps[scope_id]
            - spent_by_scope.get(scope_id, Decimal("0"))
        )

        candidate_limit = min(
            item["candidate_cap"],
            scope_remaining,
            remaining,
        )

        affordable_units = int(
            (candidate_limit / item["unit_cost"]).to_integral_value(
                rounding=ROUND_DOWN
            )
        )

        units = min(item["max_units"], affordable_units)

        if units <= 0:
            continue

        amount = item["unit_cost"] * units

        allocations.append(Allocation(
            scope_id=scope_id,
            ad_id=item["ad_id"],
            units=units,
            unit_cost_usd=item["unit_cost"],
            allocated_usd=amount,
            objective_value=item["score"] * units,
            objective=objective,
        ))

        remaining -= amount
        spent_by_scope[scope_id] = (
            spent_by_scope.get(scope_id, Decimal("0"))
            + amount
        )

    allocated = request_budget - remaining

    status = (
        "allocated"
        if allocations
        else "no_eligible_allocation"
    )

    return OptimizationResult(
        objective=objective,
        budget_usd=request_budget,
        allocated_usd=allocated,
        unallocated_budget_usd=remaining,
        allocations=tuple(allocations),
        excluded_candidates=tuple(excluded),
        status=status,
    )
