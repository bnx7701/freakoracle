
"""FREAKORACLE evidence provenance and traceability."""

from dataclasses import dataclass, asdict
from datetime import date
from typing import Any


VALID_STATUSES = {
    "confirmed",
    "pending",
    "unavailable",
    "partial_window",
    "projected",
    "reported_unverified",
}


def _get(record, key, default=None):
    if isinstance(record, dict):
        return record.get(key, default)
    return getattr(record, key, default)


def _date_string(value):
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:10]


@dataclass(frozen=True)
class ProvenanceRecord:
    evidence_id: str
    source_type: str
    source_record_id: str
    reported_on: str | None
    settles_on: str | None
    status: str
    reason: str
    attributes: dict[str, Any]

    def to_dict(self):
        return asdict(self)


class ProvenanceRegistry:
    def __init__(self):
        self._records = {}

    @property
    def records(self):
        return tuple(self._records.values())

    def add(self, record):
        if not isinstance(record, ProvenanceRecord):
            raise TypeError("record must be a ProvenanceRecord")

        if not record.evidence_id:
            raise ValueError("Evidence ID cannot be empty.")

        if record.status not in VALID_STATUSES:
            raise ValueError(
                f"Unsupported evidence status: {record.status}"
            )

        if record.evidence_id in self._records:
            raise ValueError(
                f"Duplicate evidence ID: {record.evidence_id}"
            )

        self._records[record.evidence_id] = record
        return record

    def get(self, evidence_id):
        return self._records.get(evidence_id)

    def by_status(self, status):
        return tuple(
            record for record in self._records.values()
            if record.status == status
        )

    def by_source(self, source_type):
        return tuple(
            record for record in self._records.values()
            if record.source_type == source_type
        )

    def to_dict(self):
        return {
            "record_count": len(self._records),
            "records": [
                record.to_dict()
                for record in self._records.values()
            ],
        }


def create_provenance(
    record,
    *,
    source_type,
    source_id_field,
    status,
    reason,
):
    """Create provenance without changing the source record."""

    source_id = _get(record, source_id_field)

    if source_id in (None, ""):
        raise ValueError(
            f"Missing source identifier: {source_id_field}"
        )

    if status not in VALID_STATUSES:
        raise ValueError(f"Invalid evidence status: {status}")

    if isinstance(record, dict):
        attributes = dict(record)
    elif hasattr(record, "__dict__"):
        attributes = dict(vars(record))
    else:
        attributes = {}

    return ProvenanceRecord(
        evidence_id=f"{source_type}:{source_id}",
        source_type=source_type,
        source_record_id=str(source_id),
        reported_on=_date_string(
            _get(record, "reported_on")
        ),
        settles_on=_date_string(
            _get(record, "settles_on")
        ),
        status=status,
        reason=reason,
        attributes=attributes,
    )



def classify_reported_outcome(record, *, as_of):
    """Conservatively classify reported outcome evidence.

    Settlement does not independently prove that the report
    satisfies campaign-specific measurement requirements.
    """

    as_of_date = date.fromisoformat(str(as_of)[:10])
    reported = _get(record, "reported_on")
    settles = _get(record, "settles_on")
    count = _get(record, "count")

    if reported is None:
        return "unavailable", "Reporting date is missing."

    try:
        reported_date = date.fromisoformat(str(reported)[:10])
    except (TypeError, ValueError):
        return "unavailable", "Reporting date is invalid."

    if reported_date > as_of_date:
        return "unavailable", "Report was not available as of the cutoff."

    if count is None or count == "":
        return "unavailable", "Outcome count is unknown."

    try:
        if float(count) < 0:
            return "unavailable", "Outcome count is invalid."
    except (TypeError, ValueError):
        return "unavailable", "Outcome count is invalid."

    if settles:
        try:
            settlement_date = date.fromisoformat(str(settles)[:10])
        except (TypeError, ValueError):
            return "reported_unverified", "Settlement date is invalid."

        if settlement_date > as_of_date:
            return "pending", "Settlement date is after the as-of cutoff."

        return (
            "reported_unverified",
            "Settlement date has passed, but campaign-specific measurement validity has not been independently verified.",
        )

    return (
        "reported_unverified",
        "Count is reported, but settlement and measurement verification are unavailable.",
    )

def build_outcome_provenance(reports, *, as_of):
    """Build provenance entries for outcome reports."""

    registry = ProvenanceRegistry()

    for report in reports:
        status, reason = classify_reported_outcome(
            report, as_of=as_of
        )

        registry.add(create_provenance(
            report,
            source_type="outcome_report",
            source_id_field="report_id",
            status=status,
            reason=reason,
        ))

    return registry
