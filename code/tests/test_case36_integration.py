
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from freakoracle.data.request_loader import RequestLoader
from freakoracle.data.repository import MarketingRepository
from freakoracle.evidence.temporal import filter_evidence_by_cutoff
from freakoracle.evidence.provenance import build_outcome_provenance
from freakoracle.evidence.uncertainty import summarize_uncertainty
from freakoracle.evidence.evidence_graph import build_case_evidence_graph


class Case36IntegrationTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        loader = RequestLoader()
        requests, briefs = loader.load_all()

        cls.request = next(
            request for request in requests
            if request.case_id == "case_36"
        )
        cls.brief = briefs[cls.request.campaign_id]

        repository = MarketingRepository()
        cls.evidence = repository.get_case_evidence(
            cls.request.case_id,
            cls.request.campaign_id,
        )

        cls.temporal = filter_evidence_by_cutoff(
            cls.evidence,
            cls.request.as_of,
        )

        # Keep all eligible reports for the evidence graph.
        # Use only the exact requested success event for provenance.
        cls.success_outcomes = [
            record
            for record in cls.temporal["outcomes"].eligible
            if record.get("event") == cls.request.success_event
        ]

        cls.provenance = build_outcome_provenance(
            cls.success_outcomes,
            as_of=cls.request.as_of,
        )

        cls.uncertainty = summarize_uncertainty(
            cls.provenance.records
        )

        cls.graph = build_case_evidence_graph(
            cls.request,
            scopes=cls.evidence.scopes,
            campaign_ads=cls.evidence.ads,
            deliveries=cls.temporal["deliveries"].eligible,
            outcome_reports=cls.temporal["outcomes"].eligible,
            secondary_reports=cls.temporal["secondary_reports"].eligible,
            ad_limits=cls.temporal["ad_limits"].eligible,
            ab_tests=cls.temporal["ab_tests"].eligible,
            video_metrics=cls.temporal["video_metrics"].eligible,
        )

    def test_request_and_campaign_loaded(self):
        self.assertEqual(self.request.case_id, "case_36")
        self.assertEqual(self.request.campaign_id, "campaign_02")
        self.assertIn("campaign_02", self.brief.content)

    def test_real_campaign_evidence_retrieved(self):
        self.assertGreater(len(self.evidence.scopes), 0)
        self.assertGreater(len(self.evidence.ads), 0)
        self.assertEqual(len(self.evidence.deliveries), 2)

    def test_exactly_two_matching_outcome_reports(self):
        self.assertEqual(len(self.temporal["outcomes"].eligible), 4)
        self.assertEqual(len(self.success_outcomes), 2)

    def test_future_reports_are_excluded(self):
        cutoff = self.request.as_of

        for record in self.temporal["outcomes"].eligible:
            self.assertLessEqual(
                record["reported_on"][:10],
                cutoff.isoformat(),
            )

    def test_outcome_provenance_is_unverified(self):
        self.assertEqual(len(self.provenance.records), 2)

        statuses = {
            record.status
            for record in self.provenance.records
        }

        self.assertEqual(statuses, {"reported_unverified"})

    def test_reported_outcomes_are_not_decision_grade(self):
        self.assertEqual(
            self.uncertainty.status,
            "reported_unverified",
        )
        self.assertEqual(self.uncertainty.confirmed_records, 0)
        self.assertEqual(self.uncertainty.unresolved_records, 2)
        self.assertFalse(self.uncertainty.decision_grade)

    def test_evidence_graph_is_built(self):
        serialized = self.graph.to_dict()
        self.assertIsInstance(serialized, dict)
        self.assertTrue(serialized)


if __name__ == "__main__":
    unittest.main(verbosity=2)
