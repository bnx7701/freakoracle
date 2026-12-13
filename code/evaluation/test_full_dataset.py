
"""Full-dataset evaluation for FREAKORACLE.

Evaluates all requests without running main.py or modifying
dataset/output.csv.

Audit outcomes:
- passed
- failed
- not_run
- audit_error

Includes diagnostic fields for unavailable allocations.
"""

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


OUTPUT_DIR = PROJECT_ROOT / "evaluation_results"


def safe_value(value):
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return str(value)
    return value


def classify_audit(audit):
    """Classify audit results without treating not_run as failed."""

    if audit is None:
        return "not_run"

    status = str(audit.get("status", "")).lower()
    passed = audit.get("passed")

    if status == "audit_error":
        return "audit_error"

    if status == "not_run" or passed is None:
        return "not_run"

    if passed is True:
        return "passed"

    if passed is False:
        return "failed"

    return "not_run"


def get_allocation_error(result):
    """Safely retrieve allocation failure information."""

    error = getattr(result, "allocation_error", None)

    if error:
        return str(error)

    return ""


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("Loading full marketing dataset...")

    loader = RequestLoader()
    requests, campaign_briefs = loader.load_all()

    print(f"Loaded {len(requests)} requests.")
    print("Starting full-dataset evaluation...\n")

    orchestrator = FREAKORACLEOrchestrator()

    rows = []
    errors = []

    for index, request in enumerate(requests, start=1):
        print(
            f"[{index}/{len(requests)}] "
            f"Evaluating {request.case_id}"
        )

        try:
            result = orchestrator.run_case(
                request,
                campaign_briefs=campaign_briefs,
            )

            candidate_build = result.candidate_build
            allocation = result.allocation
            audit = result.audit_report

            allocation_data = (
                allocation.to_dict()
                if allocation is not None
                else {}
            )

            audit_status = classify_audit(audit)

            audit_passed = (
                audit.get("passed")
                if audit is not None
                else None
            )

            audit_check_count = (
                audit.get("check_count", 0)
                if audit is not None
                else 0
            )

            audit_failed_checks = (
                audit.get("failed_checks", 0)
                if audit is not None
                else 0
            )

            warnings = result.warnings or []

            rows.append({
                "case_id": request.case_id,
                "campaign_id": request.campaign_id,
                "objective": request.objective,

                "decision_status": result.status,

                "candidate_count": (
                    len(candidate_build.candidates)
                    if candidate_build else 0
                ),

                "eligible_candidates": (
                    len(candidate_build.eligible_candidates)
                    if candidate_build else 0
                ),

                "allocation_status": allocation_data.get(
                    "status", "unavailable"
                ),

                "budget_usd": safe_value(
                    allocation_data.get("budget_usd")
                ),

                "allocated_usd": safe_value(
                    allocation_data.get("allocated_usd")
                ),

                "unallocated_budget_usd": safe_value(
                    allocation_data.get("unallocated_budget_usd")
                ),

                "allocation_count": len(
                    allocation_data.get("allocations", [])
                ),

                "audit_status": audit_status,

                "audit_passed": (
                    audit_passed
                    if audit_passed is not None
                    else ""
                ),

                "audit_check_count": audit_check_count,
                "audit_failed_checks": audit_failed_checks,

                "warning_count": len(warnings),

                "warning_details": json.dumps(
                    warnings,
                    default=str,
                ),

                "allocation_error": get_allocation_error(result),

                "error": "",
            })

        except Exception as exc:
            error_message = (
                f"{type(exc).__name__}: {exc}"
            )

            errors.append({
                "case_id": request.case_id,
                "error": error_message,
            })

            rows.append({
                "case_id": request.case_id,
                "campaign_id": request.campaign_id,
                "objective": request.objective,
                "decision_status": "error",
                "candidate_count": 0,
                "eligible_candidates": 0,
                "allocation_status": "unavailable",
                "budget_usd": "",
                "allocated_usd": "",
                "unallocated_budget_usd": "",
                "allocation_count": 0,
                "audit_status": "not_run",
                "audit_passed": "",
                "audit_check_count": 0,
                "audit_failed_checks": 0,
                "warning_count": 0,
                "warning_details": "",
                "allocation_error": "",
                "error": error_message,
            })

    # Write detailed CSV.
    csv_path = OUTPUT_DIR / "full_dataset_results.csv"

    fieldnames = [
        "case_id",
        "campaign_id",
        "objective",
        "decision_status",
        "candidate_count",
        "eligible_candidates",
        "allocation_status",
        "budget_usd",
        "allocated_usd",
        "unallocated_budget_usd",
        "allocation_count",
        "audit_status",
        "audit_passed",
        "audit_check_count",
        "audit_failed_checks",
        "warning_count",
        "warning_details",
        "allocation_error",
        "error",
    ]

    if rows:
        with csv_path.open(
            "w",
            newline="",
            encoding="utf-8",
        ) as file:
            writer = csv.DictWriter(
                file,
                fieldnames=fieldnames,
            )
            writer.writeheader()
            writer.writerows(rows)

    completed_rows = [
        row for row in rows
        if row["decision_status"] != "error"
    ]

    audit_counts = Counter(
        row["audit_status"]
        for row in completed_rows
    )

    audit_passed = audit_counts["passed"]
    audit_failed = audit_counts["failed"]
    audit_not_run = audit_counts["not_run"]
    audit_error = audit_counts["audit_error"]

    audit_attempted = (
        audit_passed + audit_failed + audit_error
    )

    summary = {
        "total_cases": len(requests),
        "completed_cases": len(completed_rows),
        "error_cases": len(errors),

        "audit_passed_cases": audit_passed,
        "audit_failed_cases": audit_failed,
        "audit_not_run_cases": audit_not_run,
        "audit_error_cases": audit_error,

        "audit_attempted_cases": audit_attempted,

        "audit_pass_rate_percent": round(
            audit_passed / audit_attempted * 100,
            2,
        ) if audit_attempted else 0,

        "audit_status_distribution": dict(audit_counts),

        "decision_status_distribution": dict(
            Counter(
                row["decision_status"]
                for row in rows
            )
        ),

        "allocation_status_distribution": dict(
            Counter(
                row["allocation_status"]
                for row in rows
            )
        ),

        "objective_distribution": dict(
            Counter(
                row["objective"]
                for row in completed_rows
            )
        ),

        "allocation_unavailable_by_objective": dict(
            Counter(
                row["objective"]
                for row in completed_rows
                if row["allocation_status"] == "unavailable"
            )
        ),

        "total_allocated_usd": str(
            sum(
                (
                    Decimal(row["allocated_usd"])
                    for row in completed_rows
                    if row["allocated_usd"]
                ),
                Decimal("0"),
            )
        ),

        "total_unallocated_usd": str(
            sum(
                (
                    Decimal(row["unallocated_budget_usd"])
                    for row in completed_rows
                    if row["unallocated_budget_usd"]
                ),
                Decimal("0"),
            )
        ),

        "errors": errors,
    }

    json_path = (
        OUTPUT_DIR / "full_dataset_summary.json"
    )

    json_path.write_text(
        json.dumps(summary, indent=2, default=str),
        encoding="utf-8",
    )

    print("\n========== FULL DATASET SUMMARY ==========")
    print(json.dumps(summary, indent=2))

    print(f"\nCSV: {csv_path}")
    print(f"Summary: {json_path}")


if __name__ == "__main__":
    main()
