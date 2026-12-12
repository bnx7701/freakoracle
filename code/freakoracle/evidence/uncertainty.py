from collections import Counter
from dataclasses import dataclass
from typing import Any, Iterable


VALID_STATUSES = {
    "confirmed",
    "pending",
    "unavailable",
    "partial_window",
    "projected",
    "reported_unverified",
}


@dataclass(frozen=True)
class UncertaintyAssessment:
    status: str
    total_records: int
    confirmed_records: int
    unresolved_records: int
    decision_grade: bool
    status_counts: dict
    reasons: tuple

    def to_dict(self):
        return {
            "status": self.status,
            "total_records": self.total_records,
            "confirmed_records": self.confirmed_records,
            "unresolved_records": self.unresolved_records,
            "decision_grade": self.decision_grade,
            "status_counts": dict(self.status_counts),
            "reasons": list(self.reasons),
        }


def _get_status(record):
    if isinstance(record, dict):
        return record.get("status")

    return getattr(record, "status", None)


def _get_reason(record):
    if isinstance(record, dict):
        return record.get("reason")

    return getattr(record, "reason", None)


def summarize_uncertainty(records: Iterable[Any]) -> UncertaintyAssessment:
    """
    Summarize evidence uncertainty without treating missing evidence
    as zero or unverified reports as confirmed outcomes.
    """

    records = list(records)
    statuses = []
    reasons = []

    for record in records:
        status = _get_status(record)

        if status not in VALID_STATUSES:
            status = "unavailable"

        statuses.append(status)

        reason = _get_reason(record)
        if reason:
            reasons.append(str(reason))

    counts = Counter(statuses)

    total = len(records)
    confirmed = counts["confirmed"]
    unresolved = total - confirmed

    if total == 0:
        overall_status = "unavailable"

    elif confirmed == total:
        overall_status = "confirmed"

    elif confirmed > 0:
        overall_status = "partial_window"

    elif "partial_window" in counts:
        overall_status = "partial_window"

    elif "pending" in counts:
        overall_status = "pending"

    elif "reported_unverified" in counts:
        overall_status = "reported_unverified"

    elif "projected" in counts:
        overall_status = "projected"

    else:
        overall_status = "unavailable"

    return UncertaintyAssessment(
        status=overall_status,
        total_records=total,
        confirmed_records=confirmed,
        unresolved_records=unresolved,
        decision_grade=(total > 0 and confirmed == total),
        status_counts=dict(counts),
        reasons=tuple(dict.fromkeys(reasons)),
    )
