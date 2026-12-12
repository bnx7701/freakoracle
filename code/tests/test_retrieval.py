
from datetime import date
from decimal import Decimal

import pytest

from freakoracle.data.repository import CaseEvidence
from freakoracle.data.request_loader import (
    CampaignBrief,
    MarketingRequest,
)
from freakoracle.data.retrieval import CaseRetrievalService


@pytest.fixture
def request_data():
    return MarketingRequest(
        case_id="case_test",
        campaign_id="campaign_test",
        question="Evaluate campaign performance.",
        as_of=date(2026, 12, 12),
        decision_deadline=date(2026, 12, 15),
        budget_usd=Decimal("100"),
        objective="net_value",
        success_event="purchase",
        outcome_value_usd=None,
        incentive_cost_usd=None,
        secondary_metric="refund_rate",
        secondary_operator="<=",
        secondary_limit_pct=Decimal("6"),
    )


@pytest.fixture
def campaign_brief():
    return CampaignBrief(
        campaign_id="campaign_test",
        title="Test Campaign",
        content="Test campaign brief.",
        path="campaign_test.md",
    )


@pytest.fixture
def evidence_data():
    return CaseEvidence(
        case_id="case_test",
        campaign_id="campaign_test",
        scopes=[
            {"scope_id": "scope_1", "eligible": 1}
        ],
        ads=[
            {"ad_id": "ad_1", "campaign_id": "campaign_test"}
        ],
        deliveries=[
            {
                "delivery_id": "delivery_1",
                "delivery_date": "2026-12-10",
            },
            {
                "delivery_id": "delivery_2",
                "delivery_date": "2026-12-15",
            },
        ],
        outcomes=[
            {
                "report_id": "outcome_1",
                "delivery_id": "delivery_1",
                "reported_on": "2026-12-11",
            },
            {
                "report_id": "outcome_2",
                "delivery_id": "delivery_2",
                "reported_on": "2026-12-11",
            },
        ],
        secondary_reports=[],
        ad_limits=[],
        ab_tests=[],
        video_metrics=[],
    )


class FakeRepository:
    def __init__(self, evidence):
        self.evidence = evidence
        self.calls = []

    def get_case_evidence(self, case_id, campaign_id):
        self.calls.append((case_id, campaign_id))
        return self.evidence


class FakeRequestLoader:
    def __init__(self, requests, briefs):
        self.requests = requests
        self.briefs = briefs
        self.load_all_calls = 0

    def load_campaign_briefs(self):
        return self.briefs

    def load_all(self):
        self.load_all_calls += 1
        return self.requests, self.briefs


def test_retrieve_case_returns_matching_case(
    request_data,
    campaign_brief,
    evidence_data,
):
    repository = FakeRepository(evidence_data)
    service = CaseRetrievalService(repository=repository)

    result = service.retrieve_case(
        request_data,
        campaign_briefs={
            "campaign_test": campaign_brief
        },
    )

    assert result.request == request_data
    assert result.campaign_brief == campaign_brief
    assert result.evidence == evidence_data
    assert result.status == "retrieved"
    assert repository.calls == [
        ("case_test", "campaign_test")
    ]


def test_retrieve_case_preserves_temporal_exclusions(
    request_data,
    campaign_brief,
    evidence_data,
):
    service = CaseRetrievalService(
        repository=FakeRepository(evidence_data)
    )

    result = service.retrieve_case(
        request_data,
        campaign_briefs={
            "campaign_test": campaign_brief
        },
    )

    deliveries = result.temporal_evidence["deliveries"]
    outcomes = result.temporal_evidence["outcomes"]

    assert len(deliveries.eligible) == 1
    assert len(deliveries.after_cutoff) == 1
    assert len(outcomes.eligible) == 1

    assert any(
        "after the request cutoff" in warning
        for warning in result.warnings
    )


def test_retrieve_case_rejects_invalid_request(
    campaign_brief,
    evidence_data,
):
    service = CaseRetrievalService(
        repository=FakeRepository(evidence_data)
    )

    with pytest.raises(TypeError):
        service.retrieve_case(
            {"case_id": "case_test"},
            campaign_briefs={
                "campaign_test": campaign_brief
            },
        )


def test_retrieve_case_rejects_missing_campaign_brief(
    request_data,
    evidence_data,
):
    service = CaseRetrievalService(
        repository=FakeRepository(evidence_data)
    )

    with pytest.raises(ValueError, match="Campaign brief not found"):
        service.retrieve_case(
            request_data,
            campaign_briefs={},
        )


def test_to_dict_returns_retrieval_summary(
    request_data,
    campaign_brief,
    evidence_data,
):
    service = CaseRetrievalService(
        repository=FakeRepository(evidence_data)
    )

    result = service.retrieve_case(
        request_data,
        campaign_briefs={
            "campaign_test": campaign_brief
        },
    )

    summary = result.to_dict()

    assert summary["case_id"] == "case_test"
    assert summary["campaign_id"] == "campaign_test"
    assert summary["as_of"] == "2026-12-12"
    assert summary["status"] == "retrieved"
    assert summary["evidence_counts"]["scopes"] == 1
    assert summary["evidence_counts"]["ads"] == 1
    assert summary["evidence_counts"]["deliveries"] == 2
    assert summary["temporal_summary"]["deliveries"][
        "eligible_count"
    ] == 1


def test_retrieve_all_loads_requests_and_briefs(
    request_data,
    campaign_brief,
    evidence_data,
):
    loader = FakeRequestLoader(
        requests=[request_data],
        briefs={"campaign_test": campaign_brief},
    )

    service = CaseRetrievalService(
        request_loader=loader,
        repository=FakeRepository(evidence_data),
    )

    results = service.retrieve_all()

    assert len(results) == 1
    assert results[0].request == request_data
    assert loader.load_all_calls == 1
