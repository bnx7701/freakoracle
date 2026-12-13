
from dataclasses import dataclass
from decimal import Decimal

import pytest

from freakoracle.decision.allocator import allocate_budget


@dataclass
class Request:
    case_id: str = "test_case"
    budget_usd: Decimal = Decimal("200.00")
    objective: str = "cost_per_outcome"


@dataclass
class Candidate:
    scope_id: str
    ad_id: str
    allowed: bool = True
    max_spend_usd: Decimal = Decimal("100.00")
    reported_cost_per_outcome_usd: Decimal = Decimal("5.00")
    economics_status: str = "reported_unverified"
    evidence_refs: tuple = ()
    scope_max_spend_usd: Decimal = Decimal("100.00")
    ad_max_spend_usd: Decimal | None = None


def test_shared_scope_cap_is_enforced():
    candidates = [
        Candidate("scope_A", "ad_1", max_spend_usd=Decimal("100")),
        Candidate("scope_A", "ad_2", max_spend_usd=Decimal("100")),
    ]

    result = allocate_budget(Request(), candidates)

    assert result.allocated_usd == Decimal("100.00")
    assert sum(
        item.allocation_usd for item in result.allocations
    ) <= Decimal("100.00")


def test_ad_specific_cap_is_enforced():
    candidates = [
        Candidate(
            "scope_A",
            "ad_1",
            max_spend_usd=Decimal("30"),
            scope_max_spend_usd=Decimal("100"),
            ad_max_spend_usd=Decimal("30"),
        )
    ]

    result = allocate_budget(Request(), candidates)

    assert result.allocated_usd == Decimal("30.00")


def test_duplicate_candidate_is_rejected():
    candidate = Candidate("scope_A", "ad_1")

    with pytest.raises(ValueError, match="Duplicate candidate"):
        allocate_budget(Request(), [candidate, candidate])


def test_inconsistent_scope_caps_are_rejected():
    candidates = [
        Candidate(
            "scope_A", "ad_1",
            scope_max_spend_usd=Decimal("100"),
        ),
        Candidate(
            "scope_A", "ad_2",
            scope_max_spend_usd=Decimal("120"),
        ),
    ]

    with pytest.raises(ValueError, match="Inconsistent scope cap"):
        allocate_budget(Request(), candidates)


def test_currency_precision_is_enforced():
    candidate = Candidate(
        "scope_A",
        "ad_1",
        max_spend_usd=Decimal("10.123"),
        scope_max_spend_usd=Decimal("100"),
    )

    with pytest.raises(ValueError, match="two decimal places"):
        allocate_budget(Request(), [candidate])


def test_unsupported_objective_is_rejected():
    request = Request(objective="net_value")

    with pytest.raises(ValueError, match="supports only"):
        allocate_budget(request, [])


def test_campaign_budget_is_never_exceeded():
    request = Request(budget_usd=Decimal("75.00"))

    candidates = [
        Candidate(
            "scope_A", "ad_1",
            max_spend_usd=Decimal("100"),
            scope_max_spend_usd=Decimal("100"),
        ),
        Candidate(
            "scope_B", "ad_2",
            max_spend_usd=Decimal("100"),
            scope_max_spend_usd=Decimal("100"),
        ),
    ]

    result = allocate_budget(request, candidates)

    assert result.allocated_usd <= request.budget_usd
    assert (
        result.allocated_usd + result.unallocated_budget_usd
        == request.budget_usd
    )
