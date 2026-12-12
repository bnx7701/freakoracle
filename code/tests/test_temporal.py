
from datetime import date

from freakoracle.evidence.temporal import (
    filter_by_cutoff,
    filter_evidence_by_cutoff,
)


def test_filter_by_cutoff_separates_records():
    records = [
        {"id": 1, "reported_on": "2026-12-10"},
        {"id": 2, "reported_on": "2026-12-15"},
        {"id": 3, "reported_on": None},
        {"id": 4, "reported_on": "invalid"},
    ]

    result = filter_by_cutoff(
        records,
        "reported_on",
        date(2026, 12, 12),
    )

    assert [r["id"] for r in result.eligible] == [1]
    assert [r["id"] for r in result.after_cutoff] == [2]
    assert [r["id"] for r in result.missing_date] == [3]
    assert [r["id"] for r in result.invalid_date] == [4]


def test_filter_evidence_by_cutoff():
    class Evidence:
        deliveries = [
            {"delivery_id": "d1", "delivery_date": "2026-12-10"},
            {"delivery_id": "d2", "delivery_date": "2026-12-15"},
        ]
        outcomes = [
            {"delivery_id": "d1", "reported_on": "2026-12-11"},
            {"delivery_id": "d2", "reported_on": "2026-12-11"},
        ]
        secondary_reports = []
        ad_limits = []
        ab_tests = []
        video_metrics = []

    result = filter_evidence_by_cutoff(
        Evidence(),
        date(2026, 12, 12),
    )

    assert len(result["deliveries"].eligible) == 1
    assert len(result["deliveries"].after_cutoff) == 1
    assert len(result["outcomes"].eligible) == 1


def test_empty_evidence_returns_empty_groups():
    class Evidence:
        deliveries = []
        outcomes = []
        secondary_reports = []
        ad_limits = []
        ab_tests = []
        video_metrics = []

    result = filter_evidence_by_cutoff(
        Evidence(),
        date(2026, 12, 12),
    )

    assert all(
        not group.eligible
        and not group.after_cutoff
        and not group.missing_date
        and not group.invalid_date
        for group in result.values()
    )
