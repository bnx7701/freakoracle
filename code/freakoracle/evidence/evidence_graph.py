
"""FREAKORACLE evidence graph.

Creates an auditable graph of campaign decisions and source evidence.
Uses only Python's standard library.
"""

from dataclasses import dataclass, field
from typing import Any


def _get(record, key, default=None):
    if isinstance(record, dict):
        return record.get(key, default)
    return getattr(record, key, default)


@dataclass(frozen=True)
class EvidenceNode:
    node_id: str
    node_type: str
    label: str
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class EvidenceEdge:
    source_id: str
    target_id: str
    relation: str
    evidence_refs: tuple[str, ...] = ()


class EvidenceGraph:
    def __init__(self):
        self._nodes: dict[str, EvidenceNode] = {}
        self._edges: list[EvidenceEdge] = []

    @property
    def nodes(self):
        return tuple(self._nodes.values())

    @property
    def edges(self):
        return tuple(self._edges)

    def add_node(self, node):
        if not isinstance(node, EvidenceNode):
            raise TypeError("node must be an EvidenceNode")
        if not node.node_id:
            raise ValueError("Node ID cannot be empty.")
        if node.node_id in self._nodes:
            raise ValueError(f"Duplicate node ID: {node.node_id}")
        self._nodes[node.node_id] = node
        return node

    def add_edge(self, edge):
        if not isinstance(edge, EvidenceEdge):
            raise TypeError("edge must be an EvidenceEdge")
        if edge.source_id not in self._nodes:
            raise ValueError(
                f"Unknown source node: {edge.source_id}"
            )
        if edge.target_id not in self._nodes:
            raise ValueError(
                f"Unknown target node: {edge.target_id}"
            )
        if not edge.relation:
            raise ValueError("Edge relation cannot be empty.")
        if edge in self._edges:
            return edge
        self._edges.append(edge)
        return edge

    def get_node(self, node_id):
        return self._nodes.get(node_id)

    def neighbors(self, node_id, relation=None):
        if node_id not in self._nodes:
            raise KeyError(node_id)

        result = []
        for edge in self._edges:
            if relation and edge.relation != relation:
                continue

            if edge.source_id == node_id:
                result.append(self._nodes[edge.target_id])
            elif edge.target_id == node_id:
                result.append(self._nodes[edge.source_id])

        return tuple(result)

    def trace(self, node_id, max_depth=3):
        """Return connected nodes up to max_depth from a source node."""
        if node_id not in self._nodes:
            raise KeyError(node_id)
        if max_depth < 0:
            raise ValueError("max_depth cannot be negative.")

        visited = {node_id}
        frontier = {node_id}

        for _ in range(max_depth):
            next_frontier = set()

            for current in frontier:
                for neighbor in self.neighbors(current):
                    if neighbor.node_id not in visited:
                        visited.add(neighbor.node_id)
                        next_frontier.add(neighbor.node_id)

            frontier = next_frontier
            if not frontier:
                break

        return tuple(
            self._nodes[item]
            for item in sorted(visited)
        )

    def to_dict(self):
        return {
            "node_count": len(self._nodes),
            "edge_count": len(self._edges),
            "nodes": [
                {
                    "node_id": node.node_id,
                    "node_type": node.node_type,
                    "label": node.label,
                    "attributes": node.attributes,
                }
                for node in self._nodes.values()
            ],
            "edges": [
                {
                    "source_id": edge.source_id,
                    "target_id": edge.target_id,
                    "relation": edge.relation,
                    "evidence_refs": list(edge.evidence_refs),
                }
                for edge in self._edges
            ],
        }


def build_case_evidence_graph(
    request,
    *,
    scopes,
    campaign_ads,
    deliveries,
    outcome_reports,
    secondary_reports,
    ad_limits=(),
    ab_tests=(),
    video_metrics=(),
):
    """Build a case graph from retrieved source records."""

    graph = EvidenceGraph()

    case_id = str(_get(request, "case_id", "unknown"))
    campaign_id = str(_get(request, "campaign_id", "unknown"))

    case_node = f"case:{case_id}"
    campaign_node = f"campaign:{campaign_id}"

    graph.add_node(EvidenceNode(
        case_node, "case", case_id,
        {"as_of": str(_get(request, "as_of", ""))},
    ))
    graph.add_node(EvidenceNode(
        campaign_node, "campaign", campaign_id
    ))
    graph.add_edge(EvidenceEdge(
        case_node, campaign_node, "requests_campaign"
    ))

    def add_records(records, node_type, id_field, relation, parent_id):
        for record in records:
            source_id = _get(record, id_field)
            if source_id in (None, ""):
                continue

            node_id = f"{node_type}:{source_id}"

            if node_id not in {
                node.node_id for node in graph.nodes
            }:
                attributes = (
                    dict(record)
                    if isinstance(record, dict)
                    else {
                        key: value
                        for key, value in vars(record).items()
                    }
                    if hasattr(record, "__dict__")
                    else {}
                )
                graph.add_node(EvidenceNode(
                    node_id,
                    node_type,
                    str(source_id),
                    attributes,
                ))

            graph.add_edge(EvidenceEdge(
                parent_id,
                node_id,
                relation,
                (str(source_id),),
            ))

    add_records(
        campaign_ads, "ad", "ad_id",
        "contains_ad", campaign_node,
    )

    for scope in scopes:
        scope_id = _get(scope, "scope_id")
        if scope_id in (None, ""):
            continue

        scope_node = f"scope:{scope_id}"
        graph.add_node(EvidenceNode(
            scope_node, "scope", str(scope_id),
            {
                "eligible": _get(scope, "eligible"),
                "max_spend_usd": _get(scope, "max_spend_usd"),
            },
        ))
        graph.add_edge(EvidenceEdge(
            case_node, scope_node, "uses_scope"
        ))

    ad_ids = {
        str(_get(ad, "ad_id"))
        for ad in campaign_ads
        if _get(ad, "ad_id") is not None
    }
    scope_ids = {
        str(_get(scope, "scope_id"))
        for scope in scopes
        if _get(scope, "scope_id") is not None
    }

    for delivery in deliveries:
        delivery_id = _get(delivery, "delivery_id")
        if delivery_id in (None, ""):
            continue

        delivery_node = f"delivery:{delivery_id}"
        graph.add_node(EvidenceNode(
            delivery_node, "delivery", str(delivery_id),
            {
                "delivery_date": _get(delivery, "delivery_date"),
                "spend_usd": _get(delivery, "spend_usd"),
            },
        ))

        ad_id = str(_get(delivery, "ad_id", ""))
        scope_id = str(_get(delivery, "scope_id", ""))

        if ad_id in ad_ids:
            graph.add_edge(EvidenceEdge(
                f"ad:{ad_id}", delivery_node,
                "has_delivery", (str(delivery_id),),
            ))

        if scope_id in scope_ids:
            graph.add_edge(EvidenceEdge(
                f"scope:{scope_id}", delivery_node,
                "contains_delivery", (str(delivery_id),),
            ))

    delivery_ids = {
        str(_get(item, "delivery_id"))
        for item in deliveries
        if _get(item, "delivery_id") is not None
    }

    report_groups = (
        (outcome_reports, "outcome_report", "report_id",
         "supports_outcome"),
        (secondary_reports, "secondary_report", "report_id",
         "supports_secondary_metric"),
    )

    for records, node_type, id_field, relation in report_groups:
        for record in records:
            report_id = _get(record, id_field)
            delivery_id = str(_get(record, "delivery_id", ""))

            if report_id in (None, ""):
                continue

            report_node = f"{node_type}:{report_id}"
            graph.add_node(EvidenceNode(
                report_node, node_type, str(report_id),
                {
                    "reported_on": _get(record, "reported_on"),
                    "settles_on": _get(record, "settles_on"),
                    "event": _get(record, "event"),
                    "metric": _get(record, "metric"),
                    "count": _get(record, "count"),
                },
            ))

            if delivery_id in delivery_ids:
                graph.add_edge(EvidenceEdge(
                    f"delivery:{delivery_id}",
                    report_node,
                    relation,
                    (str(report_id),),
                ))

    auxiliary_groups = (
        (ad_limits, "ad_limit", "limit_id"),
        (ab_tests, "ab_test", "comparison_id"),
        (video_metrics, "video_metric", "segment_report_id"),
    )

    for records, node_type, id_field in auxiliary_groups:
        for record in records:
            record_id = _get(record, id_field)
            if record_id in (None, ""):
                continue

            node_id = f"{node_type}:{record_id}"
            if graph.get_node(node_id):
                continue

            graph.add_node(EvidenceNode(
                node_id, node_type, str(record_id),
                {
                    "reported_on": _get(record, "reported_on"),
                    "scope_id": _get(record, "scope_id"),
                    "ad_id": _get(record, "ad_id"),
                    "delivery_id": _get(record, "delivery_id"),
                },
            ))

            delivery_id = str(_get(record, "delivery_id", ""))
            scope_id = str(_get(record, "scope_id", ""))
            ad_id = str(_get(record, "ad_id", ""))

            if delivery_id in delivery_ids:
                graph.add_edge(EvidenceEdge(
                    f"delivery:{delivery_id}",
                    node_id,
                    "has_related_evidence",
                    (str(record_id),),
                ))
            elif scope_id in scope_ids:
                graph.add_edge(EvidenceEdge(
                    f"scope:{scope_id}",
                    node_id,
                    "has_related_evidence",
                    (str(record_id),),
                ))
            elif ad_id in ad_ids:
                graph.add_edge(EvidenceEdge(
                    f"ad:{ad_id}",
                    node_id,
                    "has_related_evidence",
                    (str(record_id),),
                ))

    return graph
