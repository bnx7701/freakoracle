
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from freakoracle.intelligence.reasoning_engine import (
    ReasoningEngine,
    reason_about_case,
)


class ReasoningEngineTests(unittest.TestCase):

    def setUp(self):
        self.request = {
            "case_id": "case_test",
            "campaign_id": "campaign_test",
        }

    def test_unknown_constraints_block_allocation(self):
        result = reason_about_case(
            self.request,
            constraints={"checks": []},
            optimization={"allocations": [{"ad_id": "ad_1"}]},
        )

        self.assertEqual(result.decision_status, "blocked_or_unverified")
        self.assertFalse(result.allocation_allowed)

    def test_blocked_candidate_prevents_allocation(self):
        result = reason_about_case(
            self.request,
            constraints={
                "checks": [
                    {"allowed": True},
                    {"allowed": False},
                ]
            },
            optimization={"allocations": [{"ad_id": "ad_1"}]},
        )

        self.assertFalse(result.hard_constraints_passed)
        self.assertFalse(result.allocation_allowed)

    def test_feasible_allocation(self):
        result = reason_about_case(
            self.request,
            constraints={"checks": [{"allowed": True}]},
            optimization={
                "allocations": [{"ad_id": "ad_1"}],
                "unallocated_budget_usd": "25",
            },
        )

        self.assertEqual(result.decision_status, "feasible")
        self.assertTrue(result.allocation_allowed)

    def test_missing_metrics_are_not_zero(self):
        result = reason_about_case(self.request)

        self.assertTrue(
            any("unavailable" in item for item in result.unresolved_questions)
        )

    def test_unknown_evidence_is_flagged(self):
        result = reason_about_case(
            self.request,
            uncertainty={"status": "pending"},
        )

        self.assertIn(
            "Evidence status is pending; do not treat unresolved evidence as confirmed.",
            result.risks,
        )

    def test_creative_recommendations_remain_hypotheses(self):
        result = reason_about_case(
            self.request,
            creative_analysis={
                "recommendations": [{"ad_id": "ad_1"}]
            },
        )

        creative = next(
            item for item in result.key_findings
            if item["type"] == "creative_analysis"
        )

        self.assertEqual(creative["status"], "hypothesis_only")

    def test_experiment_significance_is_not_assumed(self):
        result = reason_about_case(
            self.request,
            experiment_analysis={
                "comparisons": [
                    {"causal_status": "design_supported"}
                ]
            },
        )

        self.assertTrue(
            any("statistical significance" in item
                for item in result.limitations)
        )

    def test_evidence_references_are_deduplicated(self):
        result = reason_about_case(
            self.request,
            constraints={
                "checks": [
                    {
                        "allowed": True,
                        "evidence_refs": ["delivery_1", "delivery_1"],
                    }
                ]
            },
        )

        self.assertEqual(result.evidence_refs, ["delivery_1"])

    def test_serialization(self):
        result = reason_about_case(self.request)
        serialized = result.to_dict()

        self.assertEqual(serialized["case_id"], "case_test")
        self.assertIsInstance(serialized["key_findings"], list)
        self.assertIsInstance(serialized["limitations"], list)

    def test_service_wrapper(self):
        result = ReasoningEngine().reason(self.request)

        self.assertEqual(result.case_id, "case_test")


if __name__ == "__main__":
    unittest.main(verbosity=2)
