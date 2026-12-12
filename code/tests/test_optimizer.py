
"""Tests for the FREAKORACLE budget optimizer."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from freakoracle.decision.optimizer import optimize_allocations


class OptimizerTests(unittest.TestCase):

    def setUp(self):
        self.candidates = [
            {
                "scope_id": "scope_01",
                "ad_id": "ad_01",
                "allowed": True,
                "unit_cost_usd": "30",
                "max_spend_usd": "125",
                "scope_budget_usd": "100",
                "max_units": 3,
                "net_value_per_unit": "60",
                "cost_per_outcome_usd": "15",
                "confirmed_outcomes_per_unit": "2",
            },
            {
                "scope_id": "scope_01",
                "ad_id": "ad_02",
                "allowed": True,
                "unit_cost_usd": "20",
                "max_spend_usd": "125",
                "scope_budget_usd": "100",
                "max_units": 3,
                "net_value_per_unit": "30",
                "cost_per_outcome_usd": "10",
                "confirmed_outcomes_per_unit": "1",
            },
        ]

    def test_shared_scope_budget(self):
        request = SimpleNamespace(
            objective="net_value",
            budget_usd="125",
        )

        result = optimize_allocations(
            request, self.candidates
        )

        self.assertLessEqual(
            result.allocated_usd, Decimal("100")
        )
        self.assertLessEqual(
            result.allocated_usd, Decimal("125")
        )
        self.assertEqual(
            result.allocated_usd
            + result.unallocated_budget_usd,
            Decimal("125"),
        )

    def test_net_value_objective(self):
        request = SimpleNamespace(
            objective="net_value",
            budget_usd="100",
        )

        result = optimize_allocations(
            request, self.candidates
        )

        self.assertTrue(result.allocations)
        self.assertEqual(result.objective, "net_value")

    def test_cost_per_outcome_objective(self):
        request = SimpleNamespace(
            objective="cost_per_outcome",
            budget_usd="100",
        )

        result = optimize_allocations(
            request, self.candidates
        )

        self.assertTrue(result.allocations)
        self.assertEqual(
            result.allocations[0].ad_id, "ad_02"
        )

    def test_max_confirmed_outcomes_objective(self):
        request = SimpleNamespace(
            objective="max_confirmed_outcomes",
            budget_usd="100",
        )

        result = optimize_allocations(
            request, self.candidates
        )

        self.assertTrue(result.allocations)
        self.assertEqual(
            result.allocations[0].ad_id, "ad_01"
        )

    def test_unknown_objective_evidence_is_excluded(self):
        request = SimpleNamespace(
            objective="net_value",
            budget_usd="100",
        )

        candidate = dict(self.candidates[0])
        candidate["net_value_per_unit"] = None

        result = optimize_allocations(
            request, [candidate]
        )

        self.assertEqual(len(result.allocations), 0)
        self.assertEqual(len(result.excluded_candidates), 1)

    def test_failed_constraint_is_excluded(self):
        request = SimpleNamespace(
            objective="net_value",
            budget_usd="100",
        )

        candidate = dict(self.candidates[0])
        candidate["allowed"] = False

        result = optimize_allocations(
            request, [candidate]
        )

        self.assertEqual(len(result.allocations), 0)
        self.assertEqual(len(result.excluded_candidates), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
