
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from freakoracle.evidence.evidence_graph import (
    EvidenceGraph,
    EvidenceNode,
    EvidenceEdge,
    build_case_evidence_graph,
)


class EvidenceGraphTests(unittest.TestCase):

    def test_add_and_trace_nodes(self):
        graph = EvidenceGraph()
        graph.add_node(EvidenceNode("case:1", "case", "Case 1"))
        graph.add_node(EvidenceNode("ad:1", "ad", "Ad 1"))
        graph.add_edge(EvidenceEdge(
            "case:1", "ad:1", "selects"
        ))

        self.assertEqual(len(graph.trace("case:1")), 2)
        self.assertEqual(
            graph.neighbors("case:1")[0].node_id,
            "ad:1",
        )

    def test_duplicate_node_rejected(self):
        graph = EvidenceGraph()
        graph.add_node(EvidenceNode("case:1", "case", "Case"))

        with self.assertRaises(ValueError):
            graph.add_node(
                EvidenceNode("case:1", "case", "Duplicate")
            )

    def test_unknown_edge_endpoint_rejected(self):
        graph = EvidenceGraph()
        graph.add_node(EvidenceNode("case:1", "case", "Case"))

        with self.assertRaises(ValueError):
            graph.add_edge(EvidenceEdge(
                "case:1", "missing:1", "links"
            ))

    def test_build_case_graph(self):
        request = {
            "case_id": "case_1",
            "campaign_id": "campaign_1",
            "as_of": "2026-12-01",
        }

        graph = build_case_evidence_graph(
            request,
            scopes=[{"scope_id": "scope_1", "eligible": 1}],
            campaign_ads=[{
                "ad_id": "ad_1",
                "campaign_id": "campaign_1",
            }],
            deliveries=[{
                "delivery_id": "delivery_1",
                "scope_id": "scope_1",
                "ad_id": "ad_1",
                "delivery_date": "2026-11-29",
                "spend_usd": "25",
            }],
            outcome_reports=[{
                "report_id": "report_1",
                "delivery_id": "delivery_1",
                "count": 10,
                "reported_on": "2026-11-30",
            }],
            secondary_reports=[],
        )

        self.assertIsNotNone(graph.get_node("case:case_1"))
        self.assertIsNotNone(graph.get_node("ad:ad_1"))
        self.assertIsNotNone(
            graph.get_node("outcome_report:report_1")
        )
        self.assertGreaterEqual(len(graph.edges), 4)

    def test_serialization(self):
        graph = EvidenceGraph()
        graph.add_node(EvidenceNode("case:1", "case", "Case"))

        data = graph.to_dict()
        self.assertEqual(data["node_count"], 1)
        self.assertEqual(data["edge_count"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
