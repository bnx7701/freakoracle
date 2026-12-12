
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from freakoracle.intelligence.experiment_agent import (
    ExperimentAgent,
    analyze_experiments,
)


class ExperimentAgentTests(unittest.TestCase):

    def setUp(self):
        self.deliveries = [
            {"delivery_id": "d1"},
            {"delivery_id": "d2"},
        ]

        self.outcomes = [
            {
                "delivery_id": "d1",
                "event": "purchase",
                "stage": "outcome",
                "count": 20,
                "reported_on": "2026-12-05",
            },
            {
                "delivery_id": "d2",
                "event": "purchase",
                "stage": "outcome",
                "count": 25,
                "reported_on": "2026-12-05",
            },
        ]

        self.experiments = [
            {
                "comparison_id": "exp1",
                "arm_id": "control",
                "delivery_id": "d1",
                "assignment_method": "randomized",
                "changed_element": "headline",
                "held_fixed": "Audience and budget",
                "reported_on": "2026-12-06",
            },
            {
                "comparison_id": "exp1",
                "arm_id": "variant",
                "delivery_id": "d2",
                "assignment_method": "randomized",
                "changed_element": "headline",
                "held_fixed": "Audience and budget",
                "reported_on": "2026-12-06",
            },
        ]

    def test_valid_randomized_design_is_supported(self):
        result = analyze_experiments(
            self.experiments,
            self.deliveries,
            self.outcomes,
            as_of="2026-12-10",
            success_event="purchase",
        )

        self.assertEqual(result.causal_supported, 1)
        self.assertEqual(
            result.comparisons[0]["causal_status"],
            "design_supported",
        )

    def test_non_randomized_design_is_not_supported(self):
        records = [
            {**item, "assignment_method": "manual"}
            for item in self.experiments
        ]

        result = analyze_experiments(
            records, self.deliveries, self.outcomes
        )

        self.assertEqual(result.causal_supported, 0)
        self.assertEqual(
            result.comparisons[0]["causal_status"],
            "not_established",
        )

    def test_missing_held_fixed_variables(self):
        records = [
            {**item, "held_fixed": None}
            for item in self.experiments
        ]

        result = analyze_experiments(
            records, self.deliveries, self.outcomes
        )

        self.assertEqual(result.not_established, 1)

    def test_missing_outcome_evidence(self):
        result = analyze_experiments(
            self.experiments, self.deliveries, []
        )

        self.assertEqual(result.not_established, 1)

    def test_future_experiment_records_are_excluded(self):
        result = analyze_experiments(
            self.experiments,
            self.deliveries,
            self.outcomes,
            as_of="2026-12-01",
        )

        self.assertEqual(result.analyzed_comparisons, 0)

    def test_wrong_success_event_is_excluded(self):
        result = analyze_experiments(
            self.experiments,
            self.deliveries,
            self.outcomes,
            success_event="signup",
        )

        self.assertEqual(result.not_established, 1)

    def test_missing_arm_is_not_supported(self):
        result = analyze_experiments(
            self.experiments[:1],
            self.deliveries,
            self.outcomes,
        )

        self.assertEqual(result.not_established, 1)

    def test_statistical_significance_is_not_assumed(self):
        result = analyze_experiments(
            self.experiments,
            self.deliveries,
            self.outcomes,
        )

        self.assertEqual(
            result.comparisons[0]["statistical_significance"],
            "not_evaluated",
        )

    def test_service_wrapper(self):
        result = ExperimentAgent().analyze(
            self.experiments,
            self.deliveries,
            self.outcomes,
        )

        self.assertEqual(result.analyzed_comparisons, 1)

    def test_json_compatible_serialization(self):
        result = analyze_experiments(
            self.experiments,
            self.deliveries,
            self.outcomes,
        )

        serialized = result.to_dict()
        self.assertIsInstance(serialized["comparisons"], list)
        self.assertIsInstance(serialized["limitations"], list)


if __name__ == "__main__":
    unittest.main(verbosity=2)
