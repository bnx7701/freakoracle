
"""FREAKORACLE end-to-end orchestration diagnostic."""

import json
import sys
from pathlib import Path

# Ensure the code directory is importable.
CODE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE_DIR))

from freakoracle.data.request_loader import RequestLoader
from freakoracle.core.orchestrator import FREAKORACLEOrchestrator


def main():
    print("=" * 65)
    print("FREAKORACLE ORCHESTRATION DIAGNOSTIC")
    print("=" * 65)

    # 1. Load the sample dataset.
    loader = RequestLoader()

    requests, campaign_briefs = loader.load_all(
        filename="sample_marketing_requests.csv"
    )

    print(f"\nTOTAL SAMPLE REQUESTS: {len(requests)}")

    # 2. Select case_01.
    request = next(
        (
            item
            for item in requests
            if item.case_id == "case_01"
        ),
        None,
    )

    if request is None:
        raise RuntimeError(
            "case_01 was not found in sample_marketing_requests.csv"
        )

    # 3. Initialize the orchestrator.
    orchestrator = FREAKORACLEOrchestrator()

    # 4. Execute the case.
    orchestration_result = orchestrator.run_case(
        request,
        campaign_briefs=campaign_briefs,
    )

    # 5. Print general result.
    print("\nCASE:", orchestration_result.case_id)
    print("CAMPAIGN:", orchestration_result.campaign_id)
    print("STATUS:", orchestration_result.status)

    # 6. Candidate diagnostics.
    candidate_build = orchestration_result.candidate_build

    print("\nCANDIDATE BUILD:")

    if candidate_build is not None:
        print("TOTAL CANDIDATES:", len(candidate_build.candidates))
        print(
            "ELIGIBLE CANDIDATES:",
            len(candidate_build.eligible_candidates),
        )
    else:
        print("Candidate build unavailable.")

    # 7. Allocation diagnostics.
    allocation = orchestration_result.allocation

    print("\nALLOCATION:")

    if allocation is not None:
        print(json.dumps(allocation.to_dict(), indent=2, default=str))
    else:
        print("Allocation unavailable.")

    # 8. Independent audit diagnostics.
    print("\n" + "=" * 65)
    print("AUDIT REPORT")
    print("=" * 65)

    audit_report = orchestration_result.audit_report

    if audit_report is not None:
        if hasattr(audit_report, "to_dict"):
            audit_report = audit_report.to_dict()

        print(json.dumps(audit_report, indent=2, default=str))

        if isinstance(audit_report, dict):
            print("\nAUDIT PASSED:", audit_report.get("passed"))
            print("AUDIT STATUS:", audit_report.get("status"))
    else:
        print("No audit report was returned.")

    # 9. Warnings.
    print("\nWARNINGS:")

    if orchestration_result.warnings:
        for warning in orchestration_result.warnings:
            print("-", warning)
    else:
        print("None")

    # 10. Output structure.
    output = orchestration_result.to_dict()

    print("\nOUTPUT KEYS:")
    print(list(output.keys()))

    # 11. Final diagnostic summary.
    print("\n" + "=" * 65)
    print("DIAGNOSTIC SUMMARY")
    print("=" * 65)

    print("Case:", orchestration_result.case_id)
    print("Decision status:", orchestration_result.status)

    if allocation is not None:
        print("Allocated:", allocation.allocated_usd)
        print("Unallocated:", allocation.unallocated_budget_usd)
        print("Allocation status:", allocation.status)

    if isinstance(audit_report, dict):
        print("Audit passed:", audit_report.get("passed"))
    else:
        print("Audit passed: UNKNOWN")

    print("\nDIAGNOSTIC COMPLETED")


if __name__ == "__main__":
    main()
