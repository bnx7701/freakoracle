
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from freakoracle.decision.constraints import _secondary_check


REQUEST = {
    "as_of": "2026-12-10",
    "secondary_metric": "service_error_pct",
    "secondary_operator": "<=",
    "secondary_limit_pct": 6,
}

DELIVERY_IDS = {"delivery_001"}


def make_report(settles_on):
    return {
        "report_id": "report_001",
        "delivery_id": "delivery_001",
        "metric": "service_error_pct",
        "numerator": 2,
        "denominator": 100,
        "reported_on": "2026-12-05",
        "settles_on": settles_on,
    }


def test_null_settlement_date_with_valid_measurement_can_pass():
    result = _secondary_check(
        REQUEST,
        [make_report(None)],
        DELIVERY_IDS,
    )

    assert result.status == "pass"
    assert "report_001" in result.evidence_refs


def test_report_settling_after_as_of_is_unknown():
    result = _secondary_check(
        REQUEST,
        [make_report("2026-12-15")],
        DELIVERY_IDS,
    )

    assert result.status == "unknown"


def test_settled_report_can_pass():
    result = _secondary_check(
        REQUEST,
        [make_report("2026-12-09")],
        DELIVERY_IDS,
    )

    assert result.status == "pass"
    assert "report_001" in result.evidence_refs


def test_missing_measurement_is_unknown():
    report = make_report(None)
    report["numerator"] = None

    result = _secondary_check(
        REQUEST,
        [report],
        DELIVERY_IDS,
    )

    assert result.status == "unknown"


def test_zero_denominator_is_unknown():
    report = make_report(None)
    report["denominator"] = 0

    result = _secondary_check(
        REQUEST,
        [report],
        DELIVERY_IDS,
    )

    assert result.status == "unknown"
