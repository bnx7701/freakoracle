import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "code"))

from freakoracle.data.request_loader import RequestLoader
from freakoracle.core.orchestrator import FREAKORACLEOrchestrator
from freakoracle.core.contracts import SubmissionRecord
from freakoracle.output.csv_writer import SubmissionCSVWriter


def json_array(value):
    if value is None:
        return "[]"

    if hasattr(value, "to_dict"):
        value = value.to_dict()

    if isinstance(value, dict):
        value = [value]

    if not isinstance(value, (list, tuple)):
        value = []

    return json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":"),
        default=str,
    )


def get_value(obj, key, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def main():
    loader = RequestLoader(ROOT / "dataset")
    requests, briefs = loader.load_all()

    orchestrator = FREAKORACLEOrchestrator()
    results = orchestrator.run_all(
        requests=requests,
        campaign_briefs=briefs,
    )

    request_map = {r.case_id: r for r in requests}
    records = []

    for result in results:
        data = result.to_dict()
        request = request_map[result.case_id]

        reasoning = data.get("reasoning") or {}
        creative = data.get("creative_analysis") or {}
        experiments = data.get("experiment_analysis") or {}

        budget = Decimal(str(request.budget_usd))

        allocations = data.get("allocations") or []
        allocated_total = sum(
            (
                Decimal(str(get_value(a, "allocation_usd", 0)))
                for a in allocations
            ),
            Decimal("0"),
        )

        remaining = max(Decimal("0"), budget - allocated_total)

        creative_recommendations = (
            creative.get("recommendations", [])
            if isinstance(creative, dict)
            else []
        )

        creative_comparisons = (
            creative.get("comparisons", [])
            if isinstance(creative, dict)
            else []
        )

        experiment_comparisons = (
            experiments.get("comparisons", [])
            if isinstance(experiments, dict)
            else []
        )

        comparisons = creative_comparisons + experiment_comparisons

        metrics = data.get("metrics") or []
        if isinstance(metrics, dict):
            metrics = [metrics]
        if not isinstance(metrics, list):
            metrics = []

        evidence_refs = reasoning.get("evidence_refs", [])
        if not isinstance(evidence_refs, list):
            evidence_refs = []

        rationale = reasoning.get("decision_summary") or (
            "No supported allocation was produced. "
            "Budget remains unallocated pending sufficient verified evidence."
        )

        records.append(
            SubmissionRecord(
                case_id=result.case_id,
                allocations_json=json_array(allocations),
                unallocated_budget_usd=str(remaining),
                decision_metrics_json=json_array(metrics),
                creative_recommendations_json=json_array(
                    creative_recommendations
                ),
                comparisons_json=json_array(comparisons),
                evidence_refs_json=json_array(evidence_refs),
                rationale=str(rationale),
            )
        )

    output_path = ROOT / "output.csv"

    SubmissionCSVWriter(output_path).write(
        records,
        expected_count=500,
    )

    print(f"Generated: {output_path}")
    print(f"Total cases: {len(records)}")
    print("Output generation completed.")


if __name__ == "__main__":
    main()