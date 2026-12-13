
import csv
import json
import sys
from pathlib import Path
from collections import Counter
from decimal import Decimal

CODE_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = CODE_DIR.parent

sys.path.insert(0, str(CODE_DIR))

from freakoracle.data.request_loader import RequestLoader
from freakoracle.core.orchestrator import FREAKORACLEOrchestrator


def value_or_empty(value):
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return str(value)
    return value


def main():
    output_dir = PROJECT_ROOT / "evaluation_results"
    output_dir.mkdir(exist_ok=True)

    loader = RequestLoader()
    requests, campaign_briefs = loader.load_all(
        filename="sample_marketing_requests.csv"
    )

    orchestrator = FREAKORACLEOrchestrator()

    rows = []
    errors = []

    print(f"Starting evaluation of {len(requests)} sample cases...")

    for index, request in enumerate(requests, start=1):
        print(f"[{index}/{len(requests)}] Evaluating {request.case_id}")

        try:
            result = orchestrator.run_case(
                request,
                campaign_briefs=campaign_briefs
            )

            candidates = result.candidate_build
            allocation = result.allocation
            audit = result.audit_report or {}

            allocation_data = (
                allocation.to_dict()
                if allocation is not None
                else {}
            )

            rows.append({
                "case_id": request.case_id,
                "campaign_id": request.campaign_id,
                "decision_status": result.status,
                "candidate_count": len(candidates.candidates)
                    if candidates else 0,
                "eligible_candidates": len(candidates.eligible_candidates)
                    if candidates else 0,
                "allocation_status": allocation_data.get("status", ""),
                "budget_usd": value_or_empty(
                    allocation_data.get("budget_usd", "")
                ),
                "allocated_usd": value_or_empty(
                    allocation_data.get("allocated_usd", "")
                ),
                "unallocated_budget_usd": value_or_empty(
                    allocation_data.get("unallocated_budget_usd", "")
                ),
                "audit_passed": audit.get("passed", False),
                "audit_check_count": audit.get("check_count", 0),
                "audit_failed_checks": audit.get("failed_checks", 0),
                "warning_count": len(result.warnings or []),
                "error": ""
            })

        except Exception as exc:
            error_message = f"{type(exc).__name__}: {exc}"
            errors.append({
                "case_id": request.case_id,
                "error": error_message
            })

            rows.append({
                "case_id": request.case_id,
                "campaign_id": request.campaign_id,
                "decision_status": "error",
                "candidate_count": 0,
                "eligible_candidates": 0,
                "allocation_status": "",
                "budget_usd": "",
                "allocated_usd": "",
                "unallocated_budget_usd": "",
                "audit_passed": False,
                "audit_check_count": 0,
                "audit_failed_checks": 0,
                "warning_count": 0,
                "error": error_message
            })

    csv_path = output_dir / "sample_case_results.csv"

    if rows:
        with csv_path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(
                file,
                fieldnames=list(rows[0].keys())
            )
            writer.writeheader()
            writer.writerows(rows)

    completed = sum(row["decision_status"] != "error" for row in rows)
    audit_passed = sum(
        row["audit_passed"] is True
        for row in rows
        if row["decision_status"] != "error"
    )

    summary = {
        "total_cases": len(requests),
        "completed_cases": completed,
        "error_cases": len(errors),
        "audit_passed_cases": audit_passed,
        "audit_failed_or_missing_cases": completed - audit_passed,
        "audit_pass_rate_percent": round(
            audit_passed / completed * 100, 2
        ) if completed else 0,
        "decision_status_distribution": dict(
            Counter(row["decision_status"] for row in rows)
        ),
        "allocation_status_distribution": dict(
            Counter(
                row["allocation_status"] or "unavailable"
                for row in rows
            )
        ),
        "errors": errors
    }

    summary_path = output_dir / "sample_case_summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, default=str),
        encoding="utf-8"
    )

    print("\n========== SAMPLE EVALUATION SUMMARY ==========")
    print(json.dumps(summary, indent=2))
    print(f"\nCSV: {csv_path}")
    print(f"Summary: {summary_path}")


if __name__ == "__main__":
    main()
