
"""
FREAKORACLE — Candidate Builder Diagnostic

Purpose:
1. Load the 37-case sample dataset.
2. Retrieve evidence for case_01.
3. Evaluate candidate constraints.
4. Build candidates.
5. Inspect all candidates and target scope/ad combinations.
6. Display evidence and economics diagnostics.

This script does not modify production files or output.csv.
"""

import sys
import traceback
from pathlib import Path
from decimal import Decimal

# ============================================================
# 1. PROJECT PATH
# ============================================================

ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = ROOT / "code"

if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))


# ============================================================
# 2. IMPORTS
# ============================================================

from freakoracle.data.request_loader import RequestLoader
from freakoracle.data.retrieval import CaseRetrievalService
from freakoracle.decision.constraints import evaluate_constraints
from freakoracle.decision.candidate_builder import build_candidates


# ============================================================
# 3. DISPLAY HELPERS
# ============================================================

def section(title):
    print("\n" + "=" * 65)
    print(title)
    print("=" * 65)


def display_candidate(candidate, index):
    print(f"\n--- CANDIDATE {index} ---")

    print("Scope ID:", candidate.scope_id)
    print("Ad ID:", candidate.ad_id)
    print("Allowed:", candidate.allowed)

    print("Historical Spend:", candidate.historical_spend_usd)
    print("Reported Outcomes:", candidate.reported_outcomes)

    print(
        "Reported Cost / Outcome:",
        candidate.reported_cost_per_outcome_usd,
    )

    print(
        "Confirmed Cost / Outcome:",
        candidate.confirmed_cost_per_outcome_usd,
    )

    print("Economics Status:", candidate.economics_status)
    print("Maximum Spend Cap:", candidate.max_spend_usd)

    print("Exclusion Reasons:")
    if candidate.exclusion_reasons:
        for reason in candidate.exclusion_reasons:
            print("  -", reason)
    else:
        print("  None")

    print("Evidence References:")
    if candidate.evidence_refs:
        for reference in candidate.evidence_refs:
            print("  -", reference)
    else:
        print("  None")


# ============================================================
# 4. MAIN DIAGNOSTIC
# ============================================================

def main():

    section("FREAKORACLE CANDIDATE BUILDER DIAGNOSTIC")

    # --------------------------------------------------------
    # STEP 1: LOAD SAMPLE REQUESTS
    # --------------------------------------------------------

    loader = RequestLoader(ROOT / "dataset")

    requests, briefs = loader.load_all(
        filename="sample_marketing_requests.csv"
    )

    print("Dataset:", ROOT / "dataset")
    print("Sample request count:", len(requests))
    print("Campaign briefs loaded:", len(briefs))

    # --------------------------------------------------------
    # STEP 2: SELECT CASE
    # --------------------------------------------------------

    request = next(
        (
            item
            for item in requests
            if item.case_id == "case_01"
        ),
        None,
    )

    if request is None:
        raise ValueError(
            "case_01 was not found in sample_marketing_requests.csv"
        )

    section("REQUEST DETAILS")

    print("Case ID:", request.case_id)
    print("Campaign ID:", request.campaign_id)
    print("As Of:", request.as_of)
    print("Decision Deadline:", request.decision_deadline)
    print("Budget:", request.budget_usd)
    print("Objective:", request.objective)
    print("Success Event:", request.success_event)
    print("Secondary Metric:", request.secondary_metric)
    print("Secondary Operator:", request.secondary_operator)
    print("Secondary Limit:", request.secondary_limit_pct)

    # --------------------------------------------------------
    # STEP 3: RETRIEVE EVIDENCE
    # --------------------------------------------------------

    retrieval_service = CaseRetrievalService(
        request_loader=loader
    )

    retrieval = retrieval_service.retrieve_case(
        request,
        campaign_briefs=briefs,
    )

    evidence = retrieval.evidence

    section("RETRIEVED EVIDENCE")

    print("Retrieval Status:", retrieval.status)
    print("Scopes:", len(evidence.scopes))
    print("Ads:", len(evidence.ads))
    print("Deliveries:", len(evidence.deliveries))
    print("Outcome Reports:", len(evidence.outcomes))
    print("Secondary Reports:", len(evidence.secondary_reports))
    print("Ad Limits:", len(evidence.ad_limits))
    print("A/B Tests:", len(evidence.ab_tests))
    print("Video Metrics:", len(evidence.video_metrics))

    # --------------------------------------------------------
    # STEP 4: EVALUATE CONSTRAINTS
    # --------------------------------------------------------

    constraints = evaluate_constraints(
        request,
        scopes=evidence.scopes,
        campaign_ads=evidence.ads,
        deliveries=evidence.deliveries,
        ad_limits=evidence.ad_limits,
        secondary_reports=evidence.secondary_reports,
    )

    section("CONSTRAINT RESULTS")

    print("Total Constraint Candidates:", len(constraints.candidates))
    print("Allowed Candidates:", len(constraints.allowed_candidates))
    print("Blocked Candidates:", len(constraints.blocked_candidates))

    # --------------------------------------------------------
    # STEP 5: BUILD CANDIDATES
    # --------------------------------------------------------

    candidate_result = build_candidates(
        request,
        evidence,
        constraints,
    )

    section("CANDIDATE BUILDER RESULTS")

    print("Result Case:", candidate_result.case_id)
    print("Result As Of:", candidate_result.as_of)
    print("Total Candidates:", len(candidate_result.candidates))
    print("Eligible Candidates:", len(candidate_result.eligible_candidates))

    # --------------------------------------------------------
    # STEP 6: DISPLAY EVERY CANDIDATE
    # --------------------------------------------------------

    section("ALL CANDIDATES")

    for index, candidate in enumerate(
        candidate_result.candidates,
        start=1,
    ):
        display_candidate(candidate, index)

    # --------------------------------------------------------
    # STEP 7: TARGET SCOPE DIAGNOSTICS
    # --------------------------------------------------------

    section("TARGET SCOPE DIAGNOSTICS")

    target_scopes = {"scope_29", "scope_110"}

    target_candidates = [
        candidate
        for candidate in candidate_result.candidates
        if candidate.scope_id in target_scopes
    ]

    print("Target Scope Candidates:", len(target_candidates))

    if not target_candidates:
        print("WARNING: No candidates found for target scopes.")

    for candidate in target_candidates:

        print("\nScope:", candidate.scope_id)
        print("Ad:", candidate.ad_id)
        print("Allowed:", candidate.allowed)
        print("Historical Spend:", candidate.historical_spend_usd)
        print("Reported Outcomes:", candidate.reported_outcomes)
        print(
            "Reported CPO:",
            candidate.reported_cost_per_outcome_usd,
        )
        print("Economics Status:", candidate.economics_status)
        print("Spend Cap:", candidate.max_spend_usd)
        print("Reasons:", candidate.exclusion_reasons)

    # --------------------------------------------------------
    # STEP 8: TARGET SCOPE AND AD COMBINATIONS
    # --------------------------------------------------------

    section("EXPECTED CASE_01 COMBINATIONS")

    expected_combinations = {
        ("scope_110", "ad_12"),
        ("scope_110", "ad_13"),
        ("scope_29", "ad_12"),
        ("scope_29", "ad_13"),
    }

    actual_combinations = {
        (candidate.scope_id, candidate.ad_id)
        for candidate in candidate_result.candidates
        if candidate.scope_id in target_scopes
    }

    for scope_id, ad_id in sorted(expected_combinations):

        candidate = next(
            (
                item
                for item in candidate_result.candidates
                if item.scope_id == scope_id
                and item.ad_id == ad_id
            ),
            None,
        )

        if candidate is None:
            print(
                f"MISSING: scope={scope_id}, ad={ad_id}"
            )
        else:
            print(
                f"FOUND: scope={scope_id}, ad={ad_id}, "
                f"allowed={candidate.allowed}, "
                f"spend={candidate.historical_spend_usd}, "
                f"outcomes={candidate.reported_outcomes}, "
                f"CPO={candidate.reported_cost_per_outcome_usd}, "
                f"cap={candidate.max_spend_usd}"
            )

    unexpected = actual_combinations - expected_combinations

    if unexpected:
        print("\nAdditional combinations:")
        for combination in sorted(unexpected):
            print("  ", combination)

    # --------------------------------------------------------
    # STEP 9: TEMPORAL EVIDENCE SUMMARY
    # --------------------------------------------------------

    section("TEMPORAL EVIDENCE SUMMARY")

    temporal = retrieval.temporal_evidence

    for table_name, temporal_result in temporal.items():

        print("\nTable:", table_name)
        print("Eligible:", len(temporal_result.eligible))
        print("After Cutoff:", len(temporal_result.after_cutoff))
        print("Missing Date:", len(temporal_result.missing_date))
        print("Invalid Date:", len(temporal_result.invalid_date))

    # --------------------------------------------------------
    # STEP 10: FINAL SUMMARY
    # --------------------------------------------------------

    section("FINAL SUMMARY")

    print("Case:", candidate_result.case_id)
    print("Total Candidates:", len(candidate_result.candidates))
    print("Eligible Candidates:", len(candidate_result.eligible_candidates))
    print("Target Scope Candidates:", len(target_candidates))

    print("\nDiagnostic completed successfully.")
    print("No production files or output.csv were modified.")


# ============================================================
# 5. EXECUTION
# ============================================================

if __name__ == "__main__":

    try:
        main()

    except Exception:
        section("DIAGNOSTIC FAILED")
        traceback.print_exc()
        raise
