import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from freakoracle.evidence.provenance import (
    ProvenanceRegistry,
    create_provenance,
    classify_reported_outcome,
    build_outcome_provenance,
)


class ProvenanceTests(unittest.TestCase):

    def test_create_provenance(self):
        record = {
            "report_id": "report_1",
            "reported_on": "2026-11-20",
            "settles_on": "2026-11-25",
            "count": 10,
        }

        result = create_provenance(
            record,
            source_type="outcome_report",
            source_id_field="report_id",
            status="confirmed",
            reason="Settlement verified.",
        )

        self.assertEqual(result.evidence_id, "outcome_report:report_1")
        self.assertEqual(result.source_record_id, "report_1")

    def test_future_settlement_is_pending(self):
        status, _ = classify_reported_outcome(
            {
                "reported_on": "2026-11-20",
                "settles_on": "2026-12-10",
                "count": 10,
            },
            as_of="2026-12-01",
        )
        self.assertEqual(status, "pending")

    def test_missing_settlement_is_unverified(self):
        status, _ = classify_reported_outcome(
            {
                "reported_on": "2026-11-20",
                "settles_on": None,
                "count": 10,
            },
            as_of="2026-12-01",
        )
        self.assertEqual(status, "reported_unverified")

    def test_missing_count_is_unavailable(self):
        status, _ = classify_reported_outcome(
            {
                "reported_on": "2026-11-20",
                "settles_on": None,
                "count": None,
            },
            as_of="2026-12-01",
        )
        self.assertEqual(status, "unavailable")

    def test_future_report_is_unavailable(self):
        status, _ = classify_reported_outcome(
            {
                "reported_on": "2026-12-05",
                "settles_on": None,
                "count": 10,
            },
            as_of="2026-12-01",
        )
        self.assertEqual(status, "unavailable")

    def test_registry_filters(self):
        registry = ProvenanceRegistry()

        record = create_provenance(
            {
                "report_id": "report_1",
                "reported_on": "2026-11-20",
                "count": 10,
            },
            source_type="outcome_report",
            source_id_field="report_id",
            status="reported_unverified",
            reason="No settlement date.",
        )

        registry.add(record)

        self.assertEqual(len(registry.records), 1)
        self.assertEqual(
            len(registry.by_status("reported_unverified")), 1
        )
        self.assertEqual(
            len(registry.by_source("outcome_report")), 1
        )

    def test_build_outcome_provenance(self):
        registry = build_outcome_provenance(
            [{
                "report_id": "report_1",
                "reported_on": "2026-11-20",
                "settles_on": None,
                "count": 10,
            }],
            as_of="2026-12-01",
        )

        self.assertEqual(len(registry.records), 1)
        self.assertEqual(
            registry.records[0].status,
            "reported_unverified",
        )

    def test_settled_report_is_not_automatically_confirmed(self):
        status, reason = classify_reported_outcome(
            {
                "reported_on": "2026-11-20",
                "settles_on": "2026-11-25",
                "count": 10,
            },
            as_of="2026-12-01",
        )

        self.assertEqual(status, "reported_unverified")
        self.assertIn("measurement", reason)


if __name__ == "__main__":
    unittest.main(verbosity=2)