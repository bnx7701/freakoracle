
"""Evidence-backed candidate construction for FREAKORACLE."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any


@dataclass(frozen=True)
class Candidate:
    scope_id: str
    ad_id: str
    allowed: bool
    max_spend_usd: Decimal | None
    historical_spend_usd: Decimal
    reported_outcomes: int
    reported_cost_per_outcome_usd: Decimal | None
    confirmed_cost_per_outcome_usd: Decimal | None
    economics_status: str
    evidence_refs: tuple[str, ...]
    exclusion_reasons: tuple[str, ...]
    scope_max_spend_usd: Decimal | None = None
    ad_max_spend_usd: Decimal | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "scope_id": self.scope_id,
            "ad_id": self.ad_id,
            "allowed": self.allowed,
            "max_spend_usd": (
                str(self.max_spend_usd)
                if self.max_spend_usd is not None else None
            ),
            "scope_max_spend_usd": (
                str(self.scope_max_spend_usd)
                if self.scope_max_spend_usd is not None else None
            ),
            "ad_max_spend_usd": (
                str(self.ad_max_spend_usd)
                if self.ad_max_spend_usd is not None else None
            ),
            "historical_spend_usd": str(self.historical_spend_usd),
            "reported_outcomes": self.reported_outcomes,
            "reported_cost_per_outcome_usd": (
                str(self.reported_cost_per_outcome_usd)
                if self.reported_cost_per_outcome_usd is not None
                else None
            ),
            "confirmed_cost_per_outcome_usd": (
                str(self.confirmed_cost_per_outcome_usd)
                if self.confirmed_cost_per_outcome_usd is not None
                else None
            ),
            "economics_status": self.economics_status,
            "evidence_refs": list(self.evidence_refs),
            "exclusion_reasons": list(self.exclusion_reasons),
        }


@dataclass(frozen=True)
class CandidateBuildResult:
    case_id: str
    as_of: str
    candidates: tuple[Candidate, ...]

    @property
    def eligible_candidates(self):
        return tuple(
            candidate for candidate in self.candidates
            if candidate.allowed
            and candidate.reported_cost_per_outcome_usd is not None
        )

    def to_dict(self):
        return {
            "case_id": self.case_id,
            "as_of": self.as_of,
            "candidate_count": len(self.candidates),
            "eligible_count": len(self.eligible_candidates),
            "candidates": [
                candidate.to_dict()
                for candidate in self.candidates
            ],
        }


def _decimal(value):
    if value is None or value == "":
        return None
    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _as_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def build_candidates(request, evidence, constraint_report):
    """Build scope/ad candidates from retrieved evidence.

    Reported outcomes remain explicitly unverified.
    No allocation unit cost is inferred here.
    """

    as_of = _as_date(request.as_of)
    if as_of is None:
        raise ValueError("Invalid request as_of date.")

    deliveries_by_pair = defaultdict(list)
    delivery_by_id = {}

    for delivery in evidence.deliveries:
        delivery_date = _as_date(delivery.get("delivery_date"))
        if delivery_date is None or delivery_date > as_of:
            continue

        pair = (
            str(delivery.get("scope_id")),
            str(delivery.get("ad_id")),
        )
        deliveries_by_pair[pair].append(delivery)
        delivery_by_id[delivery.get("delivery_id")] = delivery

    spend_by_pair = defaultdict(Decimal)
    delivery_refs_by_pair = defaultdict(list)

    for pair, deliveries in deliveries_by_pair.items():
        for delivery in deliveries:
            spend = _decimal(delivery.get("spend_usd"))
            if spend is None or spend < 0:
                continue

            spend_by_pair[pair] += spend
            delivery_refs_by_pair[pair].append(
                str(delivery.get("delivery_id"))
            )

    outcomes_by_pair = defaultdict(int)
    outcome_refs_by_pair = defaultdict(list)

    for report in evidence.outcomes:
        if report.get("event") != request.success_event:
            continue
        if report.get("stage") != "outcome":
            continue

        reported_on = _as_date(report.get("reported_on"))
        if reported_on is None or reported_on > as_of:
            continue

        delivery = delivery_by_id.get(report.get("delivery_id"))
        if delivery is None:
            continue

        count = report.get("count")
        if (
            isinstance(count, bool)
            or not isinstance(count, int)
            or count < 0
        ):
            continue

        pair = (
            str(delivery.get("scope_id")),
            str(delivery.get("ad_id")),
        )
        outcomes_by_pair[pair] += count
        outcome_refs_by_pair[pair].append(
            str(report.get("report_id"))
        )

    built = []

    for constrained in constraint_report.candidates:
        pair = (constrained.scope_id, constrained.ad_id)

        spend = spend_by_pair[pair]
        outcomes = outcomes_by_pair[pair]

        reported_cpo = (
            spend / Decimal(outcomes)
            if outcomes > 0 else None
        )

        reasons = list(constrained.blocked_reasons)
        reasons.extend(constrained.unknown_reasons)

        if spend <= 0:
            reasons.append(
                "No valid positive historical delivery spend."
            )

        if outcomes <= 0:
            reasons.append(
                "No reported qualifying outcomes available by as_of."
            )

        economics_status = (
            "reported_unverified"
            if reported_cpo is not None
            else "unavailable"
        )

        refs = (
            list(delivery_refs_by_pair[pair])
            + outcome_refs_by_pair[pair]
        )

        for check in constrained.checks:
            refs.extend(check.evidence_refs)

        built.append(
            Candidate(
                scope_id=constrained.scope_id,
                ad_id=constrained.ad_id,
                allowed=constrained.allowed,
                max_spend_usd=constrained.max_spend_usd,
                historical_spend_usd=spend,
                reported_outcomes=outcomes,
                reported_cost_per_outcome_usd=reported_cpo,
                confirmed_cost_per_outcome_usd=None,
                economics_status=economics_status,
                evidence_refs=tuple(dict.fromkeys(refs)),
                exclusion_reasons=tuple(dict.fromkeys(reasons)),
                scope_max_spend_usd=getattr(
                    constrained, "scope_max_spend_usd", None
                ),
                ad_max_spend_usd=getattr(
                    constrained, "ad_max_spend_usd", None
                ),
            )
        )

    return CandidateBuildResult(
        case_id=str(request.case_id),
        as_of=as_of.isoformat(),
        candidates=tuple(built),
    )
