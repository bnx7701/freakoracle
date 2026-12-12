
import sys
import unittest
from pathlib import Path

from decimal import Decimal

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from freakoracle.data.request_loader import RequestLoader
from freakoracle.intelligence.request_parser import (
    RequestParser,
    parse_request,
)


class RequestParserTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        requests, _ = RequestLoader().load_all()
        cls.case36 = next(
            request for request in requests
            if request.case_id == "case_36"
        )

    def test_real_request_parses_without_ambiguities(self):
        parsed = parse_request(self.case36)
        self.assertEqual(parsed.ambiguities, ())

    def test_structured_fields_are_preserved(self):
        parsed = parse_request(self.case36)

        self.assertEqual(parsed.objective, "net_value")
        self.assertEqual(
            parsed.success_event,
            "net_fulfilled_featured_apple_unit",
        )
        self.assertEqual(parsed.budget_usd, Decimal("125"))

    def test_secondary_constraint_is_preserved(self):
        parsed = parse_request(self.case36)

        self.assertEqual(
            parsed.secondary_metric,
            "late_gift_fulfillment_rate",
        )
        self.assertEqual(parsed.secondary_operator, "<=")
        self.assertEqual(
            parsed.secondary_limit_pct,
            Decimal("6"),
        )

    def test_ad_entities_are_extracted(self):
        parsed = parse_request(self.case36)

        self.assertEqual(
            parsed.requested_entities,
            ("ad_09", "ad_11"),
        )

    def test_intent_signals_are_detected(self):
        parsed = parse_request(self.case36)

        self.assertIn(
            "performance_evaluation",
            parsed.intent_signals,
        )
        self.assertIn("profitability", parsed.intent_signals)

    def test_missing_fields_are_flagged(self):
        parsed = parse_request({})

        self.assertIn("missing_case_id", parsed.ambiguities)
        self.assertIn("missing_objective", parsed.ambiguities)
        self.assertIn("missing_success_event", parsed.ambiguities)

    def test_unsupported_objective_is_flagged(self):
        parsed = parse_request({
            "case_id": "test",
            "campaign_id": "campaign_02",
            "question": "Evaluate performance",
            "as_of": "2026-12-16",
            "decision_deadline": "2026-12-19",
            "budget_usd": "100",
            "objective": "invented_objective",
            "success_event": "test_event",
        })

        self.assertIn(
            "unsupported_objective",
            parsed.ambiguities,
        )

    def test_parser_service_wrapper(self):
        parsed = RequestParser().parse(self.case36)
        self.assertEqual(parsed.case_id, "case_36")

    def test_serialization_is_json_compatible(self):
        parsed = parse_request(self.case36)
        result = parsed.to_dict()

        self.assertEqual(result["as_of"], "2026-12-16")
        self.assertEqual(result["budget_usd"], "125")
        self.assertIsInstance(result["ambiguities"], list)


if __name__ == "__main__":
    unittest.main(verbosity=2)
