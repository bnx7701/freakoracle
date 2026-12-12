
"""Real-dataset integration test for FREAKORACLE optimizer."""

import sys
from pathlib import Path
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from freakoracle.data.request_loader import RequestLoader
from freakoracle.data.repository import MarketingRepository
from freakoracle.decision.constraints import evaluate_constraints
from freakoracle.decision.optimizer import optimize_allocations


def get_value(record, key, default=None):
    if isinstance(record, dict):
        return record.get(key, default)
    return getattr(record, key, default)


def main():
    loader = RequestLoader()
    requests = loader.load_requests()

    request = next(
        item for item in requests
        if get_value(item, "case_id") == "case_36"
    )

    case_id = get_value(request, "case_id")
    campaign_id = get_value(request, "campaign_id")

    repository = MarketingRepository()

    scopes = repository.get_case_scopes(case_id)
    campaign_ads = repository.get_campaign_ads(campaign_id)
    evidence = repository.get_case_evidence(case_id, campaign_id)

    constraint_report = evaluate_constraints(
        request,
        scopes=scopes,
        campaign_ads=campaign_ads,
        deliveries=evidence.deliveries,
        ad_limits=evidence.ad_limits,
        secondary_reports=evidence.secondary_reports,
    )

    # Preserve the original scope cap for shared-budget enforcement.
    scope_caps = {
        str(get_value(scope, "scope_id")):
            get_value(scope, "max_spend_usd")
        for scope in scopes
    }

    optimizer_candidates = []

    for candidate in constraint_report.candidates:
        optimizer_candidates.append({
            "scope_id": candidate.scope_id,
            "ad_id": candidate.ad_id,
            "allowed": candidate.allowed,
            "max_spend_usd": candidate.max_spend_usd,
            "scope_budget_usd": scope_caps.get(
                candidate.scope_id
            ),

            # The dataset does not establish these inputs.
            # Keep them unknown rather than inventing values.
            "unit_cost_usd": None,
            "net_value_per_unit": None,
            "max_units": 1,
        })

    result = optimize_allocations(
        request,
        optimizer_candidates,
    )

    print("\n=== FREAKORACLE OPTIMIZER INTEGRATION ===")
    print("Case:", case_id)
    print("Campaign:", campaign_id)
    print("Objective:", result.objective)
    print("Request budget:", result.budget_usd)
    print("Constraint candidates:", len(constraint_report.candidates))
    print("Constraint-allowed:", len(constraint_report.allowed_candidates))
    print("Optimizer allocations:", len(result.allocations))
    print("Excluded candidates:", len(result.excluded_candidates))
    print("Allocated:", result.allocated_usd)
    print("Unallocated:", result.unallocated_budget_usd)
    print("Status:", result.status)

    for item in result.excluded_candidates:
        print(
            f"Excluded {item['ad_id']}: {item['reason']}"
        )

    assert len(constraint_report.candidates) == 7
    assert len(constraint_report.allowed_candidates) == 2
    assert len(result.allocations) == 0
    assert result.allocated_usd == Decimal("0")
    assert result.unallocated_budget_usd == Decimal("125")
    assert result.status == "no_eligible_allocation"

    print("\nREAL-DATA OPTIMIZER INTEGRATION PASSED")


if __name__ == "__main__":
    main()
