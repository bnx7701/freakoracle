import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from freakoracle.evidence.uncertainty import (
    summarize_uncertainty,
    VALID_STATUSES,
)


class UncertaintyTests(unittest.TestCase):

    def test_all_confirmed_is_decision_grade(self):
        result = summarize_uncertainty([
            {"status": "confirmed"},
            {"status": "confirmed"},
        ])

        self.assertEqual(result.status, "confirmed")
        self.assertEqual(result.confirmed_records, 2)
        self.assertEqual(result.unresolved_records, 0)
        self.assertTrue(result.decision_grade)

    def test_pending_evidence_is_not_decision_grade(self):
        result = summarize_uncertainty([
            {"status": "pending"},
        ])

        self.assertEqual(result.status, "pending")
        self.assertFalse(result.decision_grade)

    def test_reported_unverified_is_not_confirmed(self):
        result = summarize_uncertainty([
            {"status": "reported_unverified"},
        ])

        self.assertEqual(result.status, "reported_unverified")
        self.assertEqual(result.confirmed_records, 0)
        self.assertFalse(result.decision_grade)

    def test_projected_evidence_is_not_confirmed(self):
        result = summarize_uncertainty([
            {"status": "projected"},
        ])

        self.assertEqual(result.status, "projected")
        self.assertFalse(result.decision_grade)

    def test_mixed_confirmed_and_pending_is_partial(self):
        result = summarize_uncertainty([
            {"status": "confirmed"},
            {"status": "pending"},
        ])

        self.assertEqual(result.status, "partial_window")
        self.assertEqual(result.confirmed_records, 1)
        self.assertEqual(result.unresolved_records, 1)
        self.assertFalse(result.decision_grade)

    def test_empty_evidence_is_unavailable(self):
        result = summarize_uncertainty([])

        self.assertEqual(result.status, "unavailable")
        self.assertEqual(result.total_records, 0)
        self.assertFalse(result.decision_grade)

    def test_unknown_status_is_treated_as_unavailable(self):
        result = summarize_uncertainty([
            {"status": "something_unknown"},
        ])

        self.assertEqual(result.status, "unavailable")
        self.assertEqual(
            result.status_counts["unavailable"],
            1,
        )

    def test_reasons_are_deduplicated(self):
        result = summarize_uncertainty([
            {"status": "pending", "reason": "Awaiting settlement."},
            {"status": "pending", "reason": "Awaiting settlement."},
        ])

        self.assertEqual(
            result.reasons,
            ("Awaiting settlement.",),
        )

    def test_all_supported_statuses_are_defined(self):
        self.assertEqual(
            VALID_STATUSES,
            {
                "confirmed",
                "pending",
                "unavailable",
                "partial_window",
                "projected",
                "reported_unverified",
            },
        )

    def test_to_dict_returns_serializable_structure(self):
        result = summarize_uncertainty([
            {"status": "confirmed"},
            {"status": "pending"},
        ])

        data = result.to_dict()

        self.assertIsInstance(data, dict)
        self.assertEqual(data["status"], "partial_window")
        self.assertEqual(data["total_records"], 2)
        self.assertIsInstance(data["status_counts"], dict)
        self.assertIsInstance(data["reasons"], list)


if __name__ == "__main__":
    unittest.main(verbosity=2)