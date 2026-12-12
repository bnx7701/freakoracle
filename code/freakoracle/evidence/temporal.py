"""Temporal evidence filtering for FREAKORACLE."""

from dataclasses import dataclass
from datetime import date, datetime


@dataclass
class TemporalResult:
    eligible: list
    after_cutoff: list
    missing_date: list
    invalid_date: list


def _parse_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value.strip():
        return date.fromisoformat(value.strip())
    raise ValueError("Missing date")


def filter_by_cutoff(records, date_field, cutoff):
    """Separate records by whether their date is known and within cutoff."""
    cutoff_date = _parse_date(cutoff)

    result = TemporalResult([], [], [], [])

    for record in records:
        value = record.get(date_field)

        if value is None or (isinstance(value, str) and not value.strip()):
            result.missing_date.append(record)
            continue

        try:
            record_date = _parse_date(value)
        except (ValueError, TypeError):
            result.invalid_date.append(record)
            continue

        if record_date <= cutoff_date:
            result.eligible.append(record)
        else:
            result.after_cutoff.append(record)

    return result


def filter_evidence_by_cutoff(evidence, cutoff):
    """Apply delivery-date and report-date filters independently."""
    delivery_result = filter_by_cutoff(
        evidence.deliveries, "delivery_date", cutoff
    )

    delivery_ids = {
        row["delivery_id"] for row in delivery_result.eligible
    }

    def filter_related(rows):
        matching = [
            row for row in rows
            if row.get("delivery_id") in delivery_ids
        ]
        return filter_by_cutoff(matching, "reported_on", cutoff)

    return {
        "deliveries": delivery_result,
        "outcomes": filter_related(evidence.outcomes),
        "secondary_reports": filter_related(evidence.secondary_reports),
        "ad_limits": filter_by_cutoff(
            evidence.ad_limits, "reported_on", cutoff
        ),
        "ab_tests": filter_by_cutoff(
            evidence.ab_tests, "reported_on", cutoff
        ),
        "video_metrics": filter_by_cutoff(
            evidence.video_metrics, "reported_on", cutoff
        ),
    }
