
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from freakoracle.data.repository import MarketingRepository
from freakoracle.intelligence.creative_agent import (
    CreativeAgent,
    analyze_creatives,
)


class CreativeAgentTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        repository = MarketingRepository()
        cls.ads = repository.get_campaign_ads("campaign_02")
        cls.result = analyze_creatives(
            cls.ads,
            campaign_id="campaign_02",
        )

    def test_all_retrieved_ads_are_accounted_for(self):
        self.assertEqual(self.result.analyzed_ads, 7)
        self.assertEqual(self.result.campaign_ads, 6)

    def test_peer_ads_are_separated(self):
        self.assertEqual(self.result.peer_ads, ("ad_10",))

        recommendation_ad_ids = {
            item.ad_id for item in self.result.recommendations
        }
        self.assertNotIn("ad_10", recommendation_ad_ids)

    def test_recommendations_have_evidence(self):
        self.assertGreater(len(self.result.recommendations), 0)

        for item in self.result.recommendations:
            with self.subTest(recommendation=item.recommendation_id):
                self.assertTrue(item.ad_id)
                self.assertTrue(item.evidence_refs)
                self.assertIn(item.ad_id, item.evidence_refs)

    def test_recommendations_are_hypotheses(self):
        for item in self.result.recommendations:
            self.assertEqual(item.status, "hypothesis")

    def test_same_product_comparison_is_detected(self):
        self.assertEqual(len(self.result.comparisons), 1)

        comparison = self.result.comparisons[0]

        self.assertEqual(
            comparison["comparison_id"],
            "ad_09_vs_ad_145",
        )
        self.assertEqual(
            comparison["causal_status"],
            "not_established",
        )
        self.assertEqual(
            comparison["ad_ids"],
            ["ad_09", "ad_145"],
        )

    def test_empty_input_is_handled(self):
        result = analyze_creatives([], "campaign_empty")

        self.assertEqual(result.analyzed_ads, 0)
        self.assertEqual(result.campaign_ads, 0)
        self.assertEqual(result.recommendations, ())
        self.assertEqual(result.comparisons, ())
        self.assertTrue(result.limitations)

    def test_campaign_filter_excludes_other_campaigns(self):
        result = analyze_creatives(
            self.ads + [{
                "ad_id": "other_ad",
                "campaign_id": "campaign_other",
                "ad_copy": "Test creative",
                "cta": "Learn More",
                "ad_source": "campaign",
            }],
            campaign_id="campaign_02",
        )

        self.assertEqual(result.analyzed_ads, 7)
        self.assertEqual(result.campaign_ads, 6)

    def test_serialization_is_json_compatible(self):
        result = self.result.to_dict()

        self.assertEqual(result["campaign_id"], "campaign_02")
        self.assertIsInstance(result["recommendations"], list)
        self.assertIsInstance(result["comparisons"], list)
        self.assertIsInstance(result["limitations"], list)

    def test_service_wrapper(self):
        result = CreativeAgent().analyze(
            self.ads,
            campaign_id="campaign_02",
        )

        self.assertEqual(result.campaign_ads, 6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
