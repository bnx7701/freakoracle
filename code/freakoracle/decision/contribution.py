"""Effective-dated contribution calculations for campaign outcomes."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation


@dataclass(frozen=True)
class ContributionResult:
    status: str
    effective_on: str
    as_of: str
    reported_units: dict
    confirmed_units: dict
    reported_contribution_usd: dict
    confirmed_contribution_usd: dict
    excluded_pre_effective_reports: tuple
    warnings: tuple

    def to_dict(self):
        return {
            "status": self.status,
            "effective_on": self.effective_on,
            "as_of": self.as_of,
            "reported_units": self.reported_units,
            "confirmed_units": self.confirmed_units,
            "reported_contribution_usd": self.reported_contribution_usd,
            "confirmed_contribution_usd": self.confirmed_contribution_usd,
            "excluded_pre_effective_reports": list(
                self.excluded_pre_effective_reports
            ),
            "warnings": list(self.warnings),
        }


def calculate_contribution(
    deliveries,
    outcome_reports,
    *,
    as_of,
    effective_on,
    contribution_rates,
    success_event,
    confirmed_report_ids=(),
):
    """Calculate reported contribution without claiming unverified outcomes."""

    cutoff = date.fromisoformat(str(as_of))
    effective_date = date.fromisoformat(str(effective_on))

    try:
        rates = {
            str(ad_id): Decimal(str(rate))
            for ad_id, rate in contribution_rates.items()
        }
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("Invalid contribution rate.") from exc

    if any(not rate.is_finite() or rate < 0 for rate in rates.values()):
        raise ValueError("Contribution rates must be finite and non-negative.")

    delivery_map = {
        row["delivery_id"]: row
        for row in deliveries
    }

    reported_units = defaultdict(int)
    rate_eligible_units = defaultdict(int)
    reported_value = {}
    excluded = []
    warnings = []

    if confirmed_report_ids:
        warnings.append(
            "Caller-supplied report IDs are not accepted as verification."
        )

    for report in outcome_reports:
        if report.get("event") != success_event:
            continue

        if report.get("stage") != "outcome":
            continue

        report_id = report.get("report_id")
        report_date = date.fromisoformat(report["reported_on"])

        if report_date > cutoff:
            continue

        delivery = delivery_map.get(report.get("delivery_id"))
        if delivery is None:
            warnings.append(f"Missing delivery for report {report_id}.")
            continue

        ad_id = delivery.get("ad_id")
        count = report.get("count")

        if count is None:
            warnings.append(f"Unknown outcome count in report {report_id}.")
            continue

        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError(f"Invalid outcome count in report {report_id}.")

        if ad_id not in rates:
            warnings.append(f"No signed contribution rate for {ad_id}.")
            continue

        reported_units[ad_id] += count

        # Delivery date is not proof of the qualifying-unit date.
        qualification_date_value = report.get("qualification_date")

        if not qualification_date_value:
            warnings.append(
                f"Missing qualifying-unit date in report {report_id}; "
                "contribution rate applicability cannot be established."
            )
            continue

        qualification_date = date.fromisoformat(
            str(qualification_date_value)
        )

        if qualification_date > cutoff:
            warnings.append(
                f"Qualification date is after the as-of date in report "
                f"{report_id}."
            )
            continue

        if qualification_date < effective_date:
            excluded.append(report_id)
            continue

        rate_eligible_units[ad_id] += count

    reported_value = {
        ad_id: str(Decimal(units) * rates[ad_id])
        for ad_id, units in rate_eligible_units.items()
    }

    if reported_units:
        warnings.append(
            "Reported outcomes are not independently verified as paid, "
            "fulfilled, retained units."
        )
        status = "reported_unverified"
    else:
        status = "unavailable"

    return ContributionResult(
        status=status,
        effective_on=effective_date.isoformat(),
        as_of=cutoff.isoformat(),
        reported_units=dict(reported_units),
        confirmed_units={},
        reported_contribution_usd=reported_value,
        confirmed_contribution_usd={},
        excluded_pre_effective_reports=tuple(excluded),
        warnings=tuple(dict.fromkeys(warnings)),
    )