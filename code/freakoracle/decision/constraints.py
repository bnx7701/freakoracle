
"""FREAKORACLE hard-constraint evaluation engine.

Evaluates campaign/ad/scope candidates before optimization.
Unknown evidence is never silently treated as a pass.
"""

from dataclasses import dataclass, asdict
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any


@dataclass(frozen=True)
class ConstraintCheck:
    name: str
    status: str
    reason: str
    evidence_refs: tuple[str, ...] = ()


@dataclass(frozen=True)
class CandidateConstraint:
    scope_id: str
    ad_id: str
    allowed: bool
    max_spend_usd: Decimal | None
    checks: tuple[ConstraintCheck, ...]

    @property
    def blocked_reasons(self):
        return tuple(
            c.reason for c in self.checks if c.status == "fail"
        )

    @property
    def unknown_reasons(self):
        return tuple(
            c.reason for c in self.checks if c.status == "unknown"
        )


@dataclass(frozen=True)
class ConstraintReport:
    case_id: str
    as_of: str
    candidates: tuple[CandidateConstraint, ...]

    @property
    def allowed_candidates(self):
        return tuple(c for c in self.candidates if c.allowed)

    @property
    def blocked_candidates(self):
        return tuple(c for c in self.candidates if not c.allowed)

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "as_of": self.as_of,
            "candidate_count": len(self.candidates),
            "allowed_count": len(self.allowed_candidates),
            "blocked_count": len(self.blocked_candidates),
            "candidates": [
                {
                    "scope_id": c.scope_id,
                    "ad_id": c.ad_id,
                    "allowed": c.allowed,
                    "max_spend_usd": (
                        str(c.max_spend_usd)
                        if c.max_spend_usd is not None else None
                    ),
                    "blocked_reasons": list(c.blocked_reasons),
                    "unknown_reasons": list(c.unknown_reasons),
                    "checks": [
                        {
                            **asdict(check),
                            "evidence_refs": list(check.evidence_refs),
                        }
                        for check in c.checks
                    ],
                }
                for c in self.candidates
            ],
        }


def _get(record, key, default=None):
    if isinstance(record, dict):
        return record.get(key, default)
    return getattr(record, key, default)


def _decimal(value):
    if value is None or value == "":
        return None
    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _date(value):
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def _refs(record, *keys):
    result = []
    for key in keys:
        value = _get(record, key)
        if value not in (None, ""):
            result.append(str(value))
    return tuple(result)


def _check(name, status, reason, refs=()):
    return ConstraintCheck(
        name=name,
        status=status,
        reason=reason,
        evidence_refs=tuple(refs),
    )


def _secondary_check(request, reports, delivery_ids):
    metric = _get(request, "secondary_metric")
    operator = _get(request, "secondary_operator")
    limit = _decimal(_get(request, "secondary_limit_pct"))

    if not metric:
        return _check(
            "secondary_metric", "pass",
            "No secondary-metric constraint specified.",
        )

    if operator not in ("<=", "<", ">=", ">") or limit is None:
        return _check(
            "secondary_metric", "unknown",
            "Secondary-metric operator or limit is unavailable.",
        )

    as_of = _date(_get(request, "as_of"))

    matching = [
        row for row in reports
        if _get(row, "delivery_id") in delivery_ids
        and _get(row, "metric") == metric
    ]

    valid = []

    for row in matching:
        numerator = _decimal(_get(row, "numerator"))
        denominator = _decimal(_get(row, "denominator"))
        reported = _date(_get(row, "reported_on"))
        settles = _date(_get(row, "settles_on"))

        if numerator is None or denominator is None or denominator <= 0:
            continue
        if reported is None or reported > as_of:
            continue
        if settles is not None and settles > as_of:
            continue

        valid.append((reported, row, numerator, denominator))

    if not valid:
        return _check(
            "secondary_metric", "unknown",
            f"No valid timely evidence for required metric: {metric}.",
            _refs(matching[0], "report_id") if matching else (),
        )

    # Evaluate the latest valid report; do not sum percentages.
    _, latest, numerator, denominator = max(
        valid, key=lambda item: item[0]
    )

    measured = numerator * Decimal("100") / denominator

    passed = {
        "<=": measured <= limit,
        "<": measured < limit,
        ">=": measured >= limit,
        ">": measured > limit,
    }[operator]

    return _check(
        "secondary_metric",
        "pass" if passed else "fail",
        f"{metric} measured {measured:.4f}% against {operator} {limit}%.",
        _refs(latest, "report_id"),
    )


def evaluate_constraints(
    request,
    *,
    scopes,
    campaign_ads,
    deliveries,
    ad_limits,
    secondary_reports,
):
    """Evaluate all campaign-ad/scope combinations."""

    case_id = str(_get(request, "case_id", "unknown"))
    campaign_id = _get(request, "campaign_id")
    as_of = _date(_get(request, "as_of"))
    deadline = _date(_get(request, "decision_deadline"))

    if as_of is None:
        raise ValueError("Request has no valid as_of date.")
    if deadline is None or deadline < as_of:
        raise ValueError("Invalid decision deadline.")

    campaign_ads = [
        ad for ad in campaign_ads
        if _get(ad, "campaign_id") == campaign_id
    ]

    candidates = []

    for scope in scopes:
        scope_id = _get(scope, "scope_id")
        eligible = _get(scope, "eligible")
        scope_cap = _decimal(_get(scope, "max_spend_usd"))

        if eligible == 1 or eligible is True:
            eligibility_check = _check(
                "scope_eligibility", "pass",
                "Scope is explicitly eligible.",
                _refs(scope, "scope_id"),
            )
        elif eligible == 0 or eligible is False:
            eligibility_check = _check(
                "scope_eligibility", "fail",
                "Scope is explicitly ineligible.",
                _refs(scope, "scope_id"),
            )
        else:
            eligibility_check = _check(
                "scope_eligibility", "unknown",
                "Scope eligibility is unknown.",
                _refs(scope, "scope_id"),
            )

        if scope_cap is not None and scope_cap >= 0:
            scope_cap_check = _check(
                "scope_spend_cap", "pass",
                f"Scope spend cap is ${scope_cap}.",
                _refs(scope, "scope_id"),
            )
        else:
            scope_cap_check = _check(
                "scope_spend_cap", "unknown",
                "Scope spend cap is missing or invalid.",
                _refs(scope, "scope_id"),
            )

        for ad in campaign_ads:
            ad_id = _get(ad, "ad_id")

            checks = [
                eligibility_check,
                scope_cap_check,
                _check(
                    "campaign_ad_match", "pass",
                    "Ad belongs to the requested campaign.",
                    _refs(ad, "ad_id"),
                ),
            ]

            matching_deliveries = [
                row for row in deliveries
                if _get(row, "scope_id") == scope_id
                and _get(row, "ad_id") == ad_id
                and _date(_get(row, "delivery_date")) is not None
                and _date(_get(row, "delivery_date")) <= as_of
            ]

            delivery_ids = {
                _get(row, "delivery_id")
                for row in matching_deliveries
            }

            # Historical delivery is evidence, not a prerequisite
            # for making a new allocation.
            checks.append(_check(
                "delivery_evidence",
                "pass",
                (
                    "Historical delivery evidence exists."
                    if matching_deliveries
                    else "No historical delivery; new allocation may still be considered."
                ),
                tuple(
                    str(_get(row, "delivery_id"))
                    for row in matching_deliveries
                ),
            ))

            relevant_limits = [
                row for row in ad_limits
                if _get(row, "scope_id") == scope_id
                and _get(row, "ad_id") == ad_id
                and _date(_get(row, "reported_on")) is not None
                and _date(_get(row, "reported_on")) <= as_of
                and _date(_get(row, "effective_on")) is not None
                and _date(_get(row, "effective_on")) <= as_of
            ]

            valid_limits = [
                _decimal(_get(row, "max_spend_usd"))
                for row in relevant_limits
            ]

            valid_limits = [
                value for value in valid_limits
                if value is not None and value >= 0
            ]

            if relevant_limits and not valid_limits:
                ad_cap = None
                limit_check = _check(
                    "ad_spend_limit", "unknown",
                    "Matching ad limit exists, but its cap is invalid or unknown.",
                    tuple(
                        str(_get(row, "limit_id"))
                        for row in relevant_limits
                    ),
                )
            elif valid_limits:
                ad_cap = min(valid_limits)
                limit_check = _check(
                    "ad_spend_limit", "pass",
                    f"Applicable ad spend cap is ${ad_cap}.",
                    tuple(
                        str(_get(row, "limit_id"))
                        for row in relevant_limits
                    ),
                )
            else:
                # Absence of an ad-specific limit does not mean
                # unlimited spend. The scope cap remains authoritative.
                ad_cap = None
                if scope_cap is not None and scope_cap >= 0:
                    limit_check = _check(
                        "ad_spend_limit", "pass",
                        "No ad-specific limit found; scope cap governs.",
                        _refs(scope, "scope_id"),
                    )
                else:
                    limit_check = _check(
                        "ad_spend_limit", "unknown",
                        "No ad limit or valid scope cap is available.",
                    )

            checks.append(limit_check)

            caps = [
                cap for cap in (scope_cap, ad_cap)
                if cap is not None and cap >= 0
            ]
            max_spend = min(caps) if caps else None

            checks.append(
                _secondary_check(
                    request,
                    secondary_reports,
                    delivery_ids,
                )
            )

            allowed = all(
                check.status == "pass"
                for check in checks
            )

            candidates.append(CandidateConstraint(
                scope_id=str(scope_id),
                ad_id=str(ad_id),
                allowed=allowed,
                max_spend_usd=max_spend,
                checks=tuple(checks),
            ))

    return ConstraintReport(
        case_id=case_id,
        as_of=as_of.isoformat(),
        candidates=tuple(candidates),
    )
