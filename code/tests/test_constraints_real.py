"""Real-dataset integration test for FREAKORACLE constraints."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from freakoracle.data.request_loader import RequestLoader
from freakoracle.data.repository import MarketingRepository
from freakoracle.decision.constraints import evaluate_constraints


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

    campaign_id = get_value(request, "campaign_id")
    case_id = get_value(request, "case_id")

    repository = MarketingRepository()

    scopes = repository.get_case_scopes(case_id)
    campaign_ads = repository.get_campaign_ads(campaign_id)
    evidence = repository.get_case_evidence(case_id, campaign_id)

    report = evaluate_constraints(
        request,
        scopes=scopes,
        campaign_ads=campaign_ads,
        deliveries=evidence.deliveries,
        ad_limits=evidence.ad_limits,
        secondary_reports=evidence.secondary_reports,
    )

    print("\n=== FREAKORACLE REAL-DATA CONSTRAINT TEST ===")
    print("Case:", report.case_id)
    print("Campaign:", campaign_id)
    print("As of:", report.as_of)
    print("Candidates:", len(report.candidates))
    print("Allowed:", len(report.allowed_candidates))
    print("Blocked/unknown:", len(report.blocked_candidates))

    for candidate in report.candidates:
        print(
            f"\nScope: {candidate.scope_id} | "
            f"Ad: {candidate.ad_id} | "
            f"Allowed: {candidate.allowed} | "
            f"Cap: {candidate.max_spend_usd}"
        )

        for check in candidate.checks:
            print(f"  {check.name}: {check.status}")
            print(f"    {check.reason}")

    print("\nREAL-DATA CONSTRAINT TEST COMPLETED")


if __name__ == "__main__":
    main()