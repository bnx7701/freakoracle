
from freakoracle.decision.constraints import evaluate_constraints


REQUEST = {
    "case_id": "test_zero_cap",
    "campaign_id": "campaign_01",
    "as_of": "2026-12-10",
    "decision_deadline": "2026-12-12",
    "secondary_metric": None,
}


def evaluate(scope_cap, ad_cap=None):
    limits = []

    if ad_cap is not None:
        limits.append({
            "scope_id": "scope_01",
            "ad_id": "ad_01",
            "limit_id": "limit_01",
            "max_spend_usd": ad_cap,
            "reported_on": "2026-12-01",
            "effective_on": "2026-12-01",
        })

    return evaluate_constraints(
        REQUEST,
        scopes=[{
            "scope_id": "scope_01",
            "eligible": 1,
            "max_spend_usd": scope_cap,
        }],
        campaign_ads=[{
            "campaign_id": "campaign_01",
            "ad_id": "ad_01",
        }],
        deliveries=[],
        ad_limits=limits,
        secondary_reports=[],
    ).candidates[0]


def test_zero_scope_cap_blocks_candidate():
    candidate = evaluate(0)

    assert candidate.allowed is False
    assert candidate.max_spend_usd == 0
    assert any(
        check.name == "scope_spend_cap"
        and check.status == "fail"
        for check in candidate.checks
    )


def test_zero_ad_cap_blocks_candidate():
    candidate = evaluate(100, 0)

    assert candidate.allowed is False
    assert any(
        check.name == "ad_spend_limit"
        and check.status == "fail"
        for check in candidate.checks
    )


def test_positive_caps_allow_candidate():
    candidate = evaluate(100, 50)

    assert candidate.allowed is True
    assert candidate.max_spend_usd == 50


def test_missing_ad_cap_uses_positive_scope_cap():
    candidate = evaluate(100)

    assert candidate.allowed is True
    assert candidate.max_spend_usd == 100
