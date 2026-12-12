
from dataclasses import dataclass, field
from datetime import date
from typing import Any


def _value(record: Any, key: str, default=None):
    if isinstance(record, dict):
        return record.get(key, default)
    return getattr(record, key, default)


def _date(value):
    if value is None:
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def _is_randomized(method):
    if not method:
        return False
    normalized = str(method).strip().lower()
    return any(term in normalized for term in (
        "random", "randomized", "randomised"
    ))


@dataclass
class ExperimentAnalysis:
    comparisons: list[dict] = field(default_factory=list)
    analyzed_comparisons: int = 0
    causal_supported: int = 0
    not_established: int = 0
    limitations: list[str] = field(default_factory=list)

    def to_dict(self):
        return {
            "analyzed_comparisons": self.analyzed_comparisons,
            "causal_supported": self.causal_supported,
            "not_established": self.not_established,
            "comparisons": self.comparisons,
            "limitations": self.limitations,
        }


def analyze_experiments(
    ab_tests,
    deliveries=(),
    outcome_reports=(),
    *,
    as_of=None,
    success_event=None,
):
    """
    Evaluate experiment design and evidence.

    causal_status means the available design/evidence supports
    causal interpretation. It does not mean statistical significance
    or positive business impact has been established.
    """
    cutoff = _date(as_of) if as_of is not None else None

    delivery_by_id = {
        _value(item, "delivery_id"): item
        for item in deliveries
        if _value(item, "delivery_id")
    }

    outcomes_by_delivery = {}
    for report in outcome_reports:
        delivery_id = _value(report, "delivery_id")
        reported_on = _date(_value(report, "reported_on"))

        if cutoff and (reported_on is None or reported_on > cutoff):
            continue

        event = _value(report, "event")
        if success_event and event != success_event:
            continue

        if _value(report, "stage") != "outcome":
            continue

        count = _value(report, "count")
        if count is None:
            continue

        outcomes_by_delivery.setdefault(delivery_id, []).append(report)

    grouped = {}
    for record in ab_tests:
        reported_on = _date(_value(record, "reported_on"))

        if cutoff and (reported_on is None or reported_on > cutoff):
            continue

        comparison_id = _value(record, "comparison_id")
        if not comparison_id:
            continue

        grouped.setdefault(comparison_id, []).append(record)

    comparisons = []

    for comparison_id, records in sorted(grouped.items()):
        reasons = []
        arms = {}

        for record in records:
            arm_id = _value(record, "arm_id")
            delivery_id = _value(record, "delivery_id")

            if not arm_id or not delivery_id:
                reasons.append("Missing arm or delivery identifier.")
                continue

            arms.setdefault(arm_id, []).append(delivery_id)

        if len(arms) < 2:
            reasons.append("At least two identifiable experiment arms are required.")

        methods = {
            str(_value(record, "assignment_method") or "").strip().lower()
            for record in records
        }
        randomized = (
            bool(methods)
            and all(_is_randomized(method) for method in methods)
        )

        if not randomized:
            reasons.append("Random assignment is not established.")

        changed_elements = {
            str(_value(record, "changed_element") or "").strip()
            for record in records
        }
        changed_elements.discard("")

        if len(changed_elements) != 1:
            reasons.append(
                "A single consistently documented changed element is required."
            )

        held_fixed_values = [
            str(_value(record, "held_fixed") or "").strip()
            for record in records
        ]
        if not held_fixed_values or any(not value for value in held_fixed_values):
            reasons.append("Held-fixed variables are missing or incomplete.")

        arm_evidence = {}
        arm_events = {}

        for arm_id, delivery_ids in arms.items():
            valid_deliveries = [
                delivery_id for delivery_id in delivery_ids
                if delivery_id in delivery_by_id
            ]

            reports = [
                report
                for delivery_id in valid_deliveries
                for report in outcomes_by_delivery.get(delivery_id, [])
            ]

            arm_evidence[arm_id] = {
                "delivery_ids": valid_deliveries,
                "outcome_report_count": len(reports),
                "reported_outcome_count": sum(
                    int(_value(report, "count"))
                    for report in reports
                ),
            }

            arm_events[arm_id] = {
                _value(report, "event") for report in reports
            }

            if not valid_deliveries:
                reasons.append(f"Arm {arm_id} has no matching delivery evidence.")

            if not reports:
                reasons.append(f"Arm {arm_id} has no qualifying outcome evidence.")

        event_sets = [
            events for events in arm_events.values() if events
        ]
        comparable_events = (
            len(event_sets) == len(arms)
            and len({tuple(sorted(events)) for events in event_sets}) == 1
        )

        if not comparable_events:
            reasons.append(
                "Outcome evidence is missing or uses incomparable event definitions."
            )

        causal_supported = not reasons

        comparisons.append({
            "comparison_id": comparison_id,
            "arm_count": len(arms),
            "arms": arm_evidence,
            "randomized": randomized,
            "changed_elements": sorted(changed_elements),
            "causal_status": (
                "design_supported"
                if causal_supported
                else "not_established"
            ),
            "statistical_significance": "not_evaluated",
            "business_lift": "not_established",
            "reasons": reasons,
            "evidence_refs": sorted({
                str(_value(record, "delivery_id"))
                for record in records
                if _value(record, "delivery_id")
            }),
        })

    supported = sum(
        item["causal_status"] == "design_supported"
        for item in comparisons
    )

    limitations = [
        "Design support does not establish statistical significance.",
        "Reported outcome counts are not automatically verified or settled.",
        "No causal conclusion is made when randomization or comparability is uncertain.",
        "This module does not calculate confidence intervals or p-values.",
    ]

    return ExperimentAnalysis(
        comparisons=comparisons,
        analyzed_comparisons=len(comparisons),
        causal_supported=supported,
        not_established=len(comparisons) - supported,
        limitations=limitations,
    )


class ExperimentAgent:
    def analyze(
        self,
        ab_tests,
        deliveries=(),
        outcome_reports=(),
        *,
        as_of=None,
        success_event=None,
    ):
        return analyze_experiments(
            ab_tests,
            deliveries,
            outcome_reports,
            as_of=as_of,
            success_event=success_event,
        )
