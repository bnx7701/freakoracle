
"""FREAKORACLE deterministic counterfactual scenario simulator.

All scenario assumptions must be explicitly supplied.
Simulated values are projections, never confirmed outcomes.
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_DOWN
from typing import Any


@dataclass(frozen=True)
class ScenarioResult:
    scenario_id: str
    budget_usd: Decimal
    performance_multiplier: Decimal
    baseline_outcomes: Decimal
    projected_outcomes: Decimal
    unit_cost_usd: Decimal
    projected_spend_usd: Decimal
    projected_net_value_usd: Decimal | None
    budget_remaining_usd: Decimal
    status: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "budget_usd": str(self.budget_usd),
            "performance_multiplier": str(
                self.performance_multiplier
            ),
            "baseline_outcomes": str(self.baseline_outcomes),
            "projected_outcomes": str(self.projected_outcomes),
            "unit_cost_usd": str(self.unit_cost_usd),
            "projected_spend_usd": str(
                self.projected_spend_usd
            ),
            "projected_net_value_usd": (
                str(self.projected_net_value_usd)
                if self.projected_net_value_usd is not None
                else None
            ),
            "budget_remaining_usd": str(
                self.budget_remaining_usd
            ),
            "status": self.status,
            "evidence_type": "projected",
        }


def _decimal(value, field):
    if value is None or value == "":
        raise ValueError(f"{field} is required.")

    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f"{field} must be numeric.")

    if not result.is_finite():
        raise ValueError(f"{field} must be finite.")

    return result


def simulate_scenario(
    *,
    scenario_id,
    budget_usd,
    baseline_outcomes,
    unit_cost_usd,
    performance_multiplier,
    contribution_per_outcome_usd=None,
    maximum_spend_usd=None,
):
    """Simulate one explicit scenario.

    The baseline_outcomes value must be supplied by the caller.
    It is treated as a scenario baseline, not automatically as
    confirmed outcomes.

    The simulator calculates whole purchasable units only.
    """

    if not scenario_id:
        raise ValueError("scenario_id is required.")

    budget = _decimal(budget_usd, "budget_usd")
    baseline = _decimal(
        baseline_outcomes, "baseline_outcomes"
    )
    unit_cost = _decimal(unit_cost_usd, "unit_cost_usd")
    multiplier = _decimal(
        performance_multiplier, "performance_multiplier"
    )

    if budget < 0:
        raise ValueError("Budget cannot be negative.")

    if baseline < 0:
        raise ValueError("Baseline outcomes cannot be negative.")

    if unit_cost <= 0:
        raise ValueError("Unit cost must be positive.")

    if multiplier < 0:
        raise ValueError(
            "Performance multiplier cannot be negative."
        )

    spend_cap = budget

    if maximum_spend_usd is not None:
        maximum_spend = _decimal(
            maximum_spend_usd, "maximum_spend_usd"
        )

        if maximum_spend < 0:
            raise ValueError("Maximum spend cannot be negative.")

        spend_cap = min(budget, maximum_spend)

    purchasable_units = int(
        (spend_cap / unit_cost).to_integral_value(
            rounding=ROUND_DOWN
        )
    )

    projected_spend = unit_cost * purchasable_units

    projected_outcomes = (
        baseline * multiplier
    )

    contribution = None
    if contribution_per_outcome_usd is not None:
        contribution = _decimal(
            contribution_per_outcome_usd,
            "contribution_per_outcome_usd",
        )

        if contribution < 0:
            raise ValueError(
                "Contribution per outcome cannot be negative."
            )

    projected_net_value = None

    if contribution is not None:
        projected_net_value = (
            projected_outcomes * contribution
            - projected_spend
        )

    remaining = budget - projected_spend

    return ScenarioResult(
        scenario_id=str(scenario_id),
        budget_usd=budget,
        performance_multiplier=multiplier,
        baseline_outcomes=baseline,
        projected_outcomes=projected_outcomes,
        unit_cost_usd=unit_cost,
        projected_spend_usd=projected_spend,
        projected_net_value_usd=projected_net_value,
        budget_remaining_usd=remaining,
        status="projected",
    )


def compare_scenarios(scenarios):
    """Run a collection of explicitly defined scenarios."""

    results = []

    for scenario in scenarios:
        if not isinstance(scenario, dict):
            raise ValueError(
                "Each scenario must be a dictionary."
            )

        results.append(
            simulate_scenario(**scenario)
        )

    return tuple(results)
