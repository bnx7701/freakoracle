
import pytest

from freakoracle.decision.contribution import calculate_contribution


@pytest.fixture
def sample_data():
    deliveries = [
        {"delivery_id": "d1", "ad_id": "ad_09", "delivery_date": "2026-12-16"},
        {"delivery_id": "d2", "ad_id": "ad_11", "delivery_date": "2026-12-16"},
    ]

    reports = [
        {
            "report_id": "r1",
            "delivery_id": "d1",
            "event": "net_fulfilled_featured_apple_unit",
            "stage": "outcome",
            "count": 10,
            "reported_on": "2026-12-17",
            "qualification_date": "2026-12-16",
        },
        {
            "report_id": "r2",
            "delivery_id": "d2",
            "event": "net_fulfilled_featured_apple_unit",
            "stage": "outcome",
            "count": 8,
            "reported_on": "2026-12-17",
            "qualification_date": "2026-12-16",
        },
    ]

    return deliveries, reports


def calculate(deliveries, reports, **kwargs):
    return calculate_contribution(
        deliveries,
        reports,
        as_of="2026-12-18",
        effective_on="2026-12-15",
        contribution_rates={"ad_09": "22", "ad_11": "25"},
        success_event="net_fulfilled_featured_apple_unit",
        **kwargs,
    )


def test_reported_contribution_uses_signed_rates(sample_data):
    deliveries, reports = sample_data

    result = calculate(deliveries, reports)

    assert result.reported_units == {"ad_09": 10, "ad_11": 8}
    assert result.reported_contribution_usd == {
        "ad_09": "220",
        "ad_11": "200",
    }
    assert result.confirmed_units == {}
    assert result.confirmed_contribution_usd == {}
    assert result.status == "reported_unverified"


def test_caller_supplied_ids_do_not_confirm_reports(sample_data):
    deliveries, reports = sample_data

    result = calculate(
        deliveries,
        reports,
        confirmed_report_ids={"r1"},
    )

    assert result.confirmed_units == {}
    assert result.confirmed_contribution_usd == {}
    assert any(
        "not accepted as verification" in warning
        for warning in result.warnings
    )


def test_missing_qualification_date_blocks_valuation(sample_data):
    deliveries, reports = sample_data
    reports[0].pop("qualification_date")

    result = calculate(deliveries, reports)

    assert result.reported_units == {"ad_09": 10, "ad_11": 8}
    assert result.reported_contribution_usd == {"ad_11": "200"}
    assert result.confirmed_contribution_usd == {}
    assert any(
        "Missing qualifying-unit date" in warning
        for warning in result.warnings
    )


def test_pre_effective_qualification_is_excluded(sample_data):
    deliveries, reports = sample_data
    reports[0]["qualification_date"] = "2026-12-14"

    result = calculate(deliveries, reports)

    assert result.reported_units == {"ad_09": 10, "ad_11": 8}
    assert result.reported_contribution_usd == {"ad_11": "200"}
    assert result.excluded_pre_effective_reports == ("r1",)


def test_unknown_count_is_not_zero(sample_data):
    deliveries, reports = sample_data
    reports[0]["count"] = None

    result = calculate(deliveries, reports)

    assert "ad_09" not in result.reported_units
    assert any(
        "Unknown outcome count" in warning
        for warning in result.warnings
    )


def test_negative_rate_is_rejected(sample_data):
    deliveries, reports = sample_data

    with pytest.raises(ValueError):
        calculate_contribution(
            deliveries,
            reports,
            as_of="2026-12-18",
            effective_on="2026-12-15",
            contribution_rates={"ad_09": "-22"},
            success_event="net_fulfilled_featured_apple_unit",
        )


def test_wrong_event_is_ignored(sample_data):
    deliveries, reports = sample_data
    reports[0]["event"] = "featured_units_ordered"

    result = calculate(deliveries, reports)

    assert result.reported_units == {"ad_11": 8}


def test_report_after_as_of_is_ignored(sample_data):
    deliveries, reports = sample_data
    reports[0]["reported_on"] = "2026-12-19"

    result = calculate(deliveries, reports)

    assert result.reported_units == {"ad_11": 8}
