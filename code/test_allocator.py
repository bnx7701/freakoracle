
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "code"))

from freakoracle.data.request_loader import RequestLoader
from freakoracle.data.retrieval import CaseRetrievalService
from freakoracle.decision.constraints import evaluate_constraints
from freakoracle.decision.candidate_builder import build_candidates
from freakoracle.decision.allocator import allocate_budget


def main():
    print("\n========== FREAKORACLE ALLOCATOR TEST ==========\n")

    # Load sample dataset
    loader = RequestLoader(ROOT / "dataset")

    requests, briefs = loader.load_all(
        filename="sample_marketing_requests.csv"
    )

    # Select case_01
    request = next(
        (item for item in requests if item.case_id == "case_01"),
        None,
    )

    if request is None:
        raise ValueError("case_01 not found")

    print("CASE:", request.case_id)
    print("BUDGET:", request.budget_usd)

    # Retrieve evidence
    retrieval = CaseRetrievalService(
        request_loader=loader
    ).retrieve_case(
        request,
        campaign_briefs=briefs,
    )

    evidence = retrieval.evidence

    # Evaluate constraints
    constraints = evaluate_constraints(
        request,
        scopes=evidence.scopes,
        campaign_ads=evidence.ads,
        deliveries=evidence.deliveries,
        ad_limits=evidence.ad_limits,
        secondary_reports=evidence.secondary_reports,
    )

    # Build candidates
    candidate_result = build_candidates(
        request,
        evidence,
        constraints,
    )

    print("TOTAL CANDIDATES:", len(candidate_result.candidates))

    # Allocate budget
    allocation_result = allocate_budget(
        request,
        candidate_result.candidates,
    )

    print("\n========== ALLOCATION RESULT ==========")

    print("STATUS:", allocation_result.status)
    print("STRATEGY:", allocation_result.strategy)
    print("BUDGET:", allocation_result.budget_usd)
    print("ALLOCATED:", allocation_result.allocated_usd)
    print("UNALLOCATED:", allocation_result.unallocated_budget_usd)

    print("\nALLOCATIONS:")

    for item in allocation_result.allocations:
        print(
            item.scope_id,
            item.ad_id,
            "Allocation:", item.allocation_usd,
            "Reported CPO:", item.reported_cost_per_outcome_usd,
        )

    print("\nEXCLUSIONS:", len(allocation_result.exclusions))

    for item in allocation_result.exclusions:
        print(
            item.scope_id,
            item.ad_id,
            "Reason:", item.reason,
        )

    print("\n========== ACCOUNTING CHECK ==========")

    assert (
        allocation_result.allocated_usd
        + allocation_result.unallocated_budget_usd
        == allocation_result.budget_usd
    )

    assert allocation_result.allocated_usd <= request.budget_usd

    print("Budget accounting: PASS")
    print("Campaign budget limit: PASS")

    print("\n========== TEST COMPLETED ==========\n")


if __name__ == "__main__":
    main()
