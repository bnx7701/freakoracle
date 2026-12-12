
"""Unit tests for the FREAKORACLE simulator."""

import sys
import unittest
from pathlib import Path
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from freakoracle.decision.simulator import (
    simulate_scenario,
    compare_scenarios,
)


class SimulatorTests(unittest.TestCase):

    def test_base_scenario(self):
        result = simulate_scenario(
            scenario_id="base",
            budget_usd="100",
            baseline_outcomes="20",
            unit_cost_usd="10",
            performance_multiplier="1",
            contribution_per_outcome_usd="15",
        )

        self.assertEqual(
            result.projected_spend_usd, Decimal("100")
        )
        self.assertEqual(
            result.projected_outcomes, Decimal("20")
        )
        self.assertEqual(
            result.projected_net_value_usd, Decimal("200")
        )
        self.assertEqual(result.status, "projected")

    def test_budget_cap(self):
        result = simulate_scenario(
            scenario_id="capped",
            budget_usd="100",
            baseline_outcomes="20",
            unit_cost_usd="10",
            performance_multiplier="1",
            maximum_spend_usd="40",
        )

        self.assertEqual(
            result.projected_spend_usd, Decimal("40")
        )
        self.assertEqual(
            result.budget_remaining_usd, Decimal("60")
        )

    def test_performance_sensitivity(self):
        low = simulate_scenario(
            scenario_id="low",
            budget_usd="100",
            baseline_outcomes="20",
            unit_cost_usd="10",
            performance_multiplier="0.8",
        )

        high = simulate_scenario(
            scenario_id="high",
            budget_usd="100",
            baseline_outcomes="20",
            unit_cost_usd="10",
            performance_multiplier="1.2",
        )

        self.assertEqual(
            low.projected_outcomes, Decimal("16.0")
        )
        self.assertEqual(
            high.projected_outcomes, Decimal("24.0")
        )

    def test_missing_financial_terms_remain_unknown(self):
        result = simulate_scenario(
            scenario_id="unknown-finance",
            budget_usd="100",
            baseline_outcomes="20",
            unit_cost_usd="10",
            performance_multiplier="1",
        )

        self.assertIsNone(
            result.projected_net_value_usd
        )

    def test_fractional_units_are_not_spent(self):
        result = simulate_scenario(
            scenario_id="fractional",
            budget_usd="25",
            baseline_outcomes="10",
            unit_cost_usd="10",
            performance_multiplier="1",
        )

        self.assertEqual(
            result.projected_spend_usd, Decimal("20")
        )
        self.assertEqual(
            result.budget_remaining_usd, Decimal("5")
        )

    def test_invalid_inputs_rejected(self):
        with self.assertRaises(ValueError):
            simulate_scenario(
                scenario_id="invalid",
                budget_usd="100",
                baseline_outcomes="20",
                unit_cost_usd="0",
                performance_multiplier="1",
            )

    def test_compare_scenarios(self):
        results = compare_scenarios([
            {
                "scenario_id": "low",
                "budget_usd": "100",
                "baseline_outcomes": "20",
                "unit_cost_usd": "10",
                "performance_multiplier": "0.8",
            },
            {
                "scenario_id": "high",
                "budget_usd": "100",
                "baseline_outcomes": "20",
                "unit_cost_usd": "10",
                "performance_multiplier": "1.2",
            },
        ])

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].status, "projected")
        self.assertEqual(results[1].status, "projected")


if __name__ == "__main__":
    unittest.main(verbosity=2)
