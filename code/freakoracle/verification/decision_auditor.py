
"""Independent auditor for FREAKORACLE candidate allocations."""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation


def _get(record, key, default=None):
    if isinstance(record, dict):
        return record.get(key, default)
    return getattr(record, key, default)


def _as_dict(value):
    if isinstance(value, dict):
        return value

    if hasattr(value, "to_dict"):
        result = value.to_dict()
        return result if isinstance(result, dict) else {}

    return {}


def _decimal(value):
    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _key(record):
    scope = _get(record, "scope_id")
    ad = _get(record, "ad_id")

    if scope is None or ad is None:
        return None

    scope = str(scope).strip()
    ad = str(ad).strip()

    return (scope, ad) if scope and ad else None


def _is_authorized(candidate):
    """Return True only when the candidate explicitly passes all checks."""
    if candidate is None:
        return False

    checks = _get(candidate, "checks", []) or []

    return (
        _get(candidate, "allowed") is True
        and bool(checks)
        and all(
            _get(check, "status") == "pass"
            for check in checks
        )
    )


@dataclass(frozen=True)
class AuditCheck:
    name: str
    passed: bool
    message: str
    severity: str = "error"
    evidence_refs: tuple[str, ...] = ()

    def to_dict(self):
        return {
            "name": self.name,
            "passed": self.passed,
            "message": self.message,
            "severity": self.severity,
            "evidence_refs": list(self.evidence_refs),
        }


@dataclass
class AuditResult:
    case_id: str
    passed: bool
    checks: list[AuditCheck] = field(default_factory=list)
    violations: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self):
        return {
            "case_id": self.case_id,
            "passed": self.passed,
            "check_count": len(self.checks),
            "passed_checks": sum(c.passed for c in self.checks),
            "failed_checks": sum(not c.passed for c in self.checks),
            "checks": [c.to_dict() for c in self.checks],
            "violations": list(self.violations),
            "warnings": list(self.warnings),
        }


class DecisionAuditor:
    """Independently verifies FREAKORACLE allocation decisions."""

    def audit(self, request, constraints, optimization, *, scopes=()):
        return audit_decision(
            request,
            constraints,
            optimization,
            scopes=scopes,
        )


def audit_decision(request, constraints, optimization, *, scopes=()):
    """Audit the actual FREAKORACLE allocation contract.

    Historical reported CPO is checked for validity and labelling.
    It is never treated as verified allocation-unit economics.
    """

    case_id = str(_get(request, "case_id", "unknown"))
    constraint_data = _as_dict(constraints)
    optimization_data = _as_dict(optimization)

    checks = []
    violations = []
    warnings = []

    def record(name, passed, message, refs=()):
        check = AuditCheck(
            name=name,
            passed=bool(passed),
            message=message,
            evidence_refs=tuple(str(ref) for ref in refs),
        )

        checks.append(check)

        if not passed:
            violations.append(message)

    # ---------------------------------------------------------
    # 1. Request budget validation
    # ---------------------------------------------------------

    budget = _decimal(_get(request, "budget_usd"))
    budget_valid = budget is not None and budget >= 0

    record(
        "request_budget",
        budget_valid,
        "Request budget is valid."
        if budget_valid
        else "Request budget is missing or invalid.",
    )

    # ---------------------------------------------------------
    # 2. Constraint candidate indexing
    # ---------------------------------------------------------

    candidates = constraint_data.get("candidates", []) or []
    candidate_map = {}

    for candidate in candidates:
        key = _key(candidate)

        if key is None:
            warnings.append(
                "Constraint candidate has invalid identity."
            )
            continue

        if key in candidate_map:
            candidate_map[key] = None
            warnings.append(
                f"Duplicate constraint identity: {key}."
            )
        else:
            candidate_map[key] = candidate

    # ---------------------------------------------------------
    # 3. Original scope spending caps
    # ---------------------------------------------------------

    scope_caps = {}

    for scope in scopes:
        scope_id = _get(scope, "scope_id")
        cap = _decimal(_get(scope, "max_spend_usd"))

        if scope_id is None:
            continue

        scope_id = str(scope_id)

        if cap is None or cap < 0:
            scope_caps[scope_id] = None

        elif scope_id not in scope_caps:
            scope_caps[scope_id] = cap

        elif scope_caps[scope_id] is not None:
            scope_caps[scope_id] = min(
                scope_caps[scope_id],
                cap,
            )

    # ---------------------------------------------------------
    # 4. Allocation records
    # ---------------------------------------------------------

    allocations = optimization_data.get("allocations", []) or []

    seen = set()
    total = Decimal("0")
    scope_spending = {}

    # Empty allocations are not automatically a violation.
    if not allocations:
        authorized_candidates = [
            candidate
            for candidate in candidates
            if _is_authorized(candidate)
        ]

        zero_budget = (
            budget_valid
            and budget == Decimal("0")
        )

        no_authorized_candidates = (
            bool(candidates)
            and not authorized_candidates
        )

        valid_zero_allocation = (
            zero_budget
            or no_authorized_candidates
        )

        record(
            "allocation_presence",
            valid_zero_allocation,
            (
                "Zero allocation is valid: budget is zero or "
                "no candidate passed constraint authorization."
            )
            if valid_zero_allocation
            else (
                "No allocations supplied despite available "
                "authorized candidates; independent verification "
                "cannot pass."
            ),
        )

    for index, allocation in enumerate(allocations):
        key = _key(allocation)

        if key is None:
            record(
                f"allocation_identity:{index}",
                False,
                f"Allocation {index} has invalid candidate identity.",
            )
            continue

        if key in seen:
            record(
                f"allocation_duplicate:{index}",
                False,
                f"Duplicate allocation for candidate {key}.",
            )
            continue

        seen.add(key)

        refs = _get(allocation, "evidence_refs", []) or []
        candidate = candidate_map.get(key)

        # Candidate authorization
        authorized = _is_authorized(candidate)

        record(
            f"authorization:{index}",
            authorized,
            (
                f"Candidate {key} is authorized."
                if authorized
                else f"Candidate {key} is not fully authorized."
            ),
            refs,
        )

        # Allocation amount
        amount = _decimal(
            _get(allocation, "allocation_usd")
        )

        amount_valid = (
            amount is not None
            and amount > 0
        )

        record(
            f"allocation_amount:{index}",
            amount_valid,
            (
                f"Candidate {key} has a positive allocation."
                if amount_valid
                else f"Candidate {key} has an invalid allocation amount."
            ),
            refs,
        )

        # Reported historical CPO
        cpo = _decimal(
            _get(
                allocation,
                "reported_cost_per_outcome_usd",
            )
        )

        cpo_valid = (
            cpo is not None
            and cpo > 0
        )

        record(
            f"reported_cpo:{index}",
            cpo_valid,
            (
                f"Candidate {key} has a positive reported CPO."
                if cpo_valid
                else f"Candidate {key} has an invalid reported CPO."
            ),
            refs,
        )

        # Economics status
        economics_status = _get(
            allocation,
            "economics_status",
        )

        economics_valid = (
            economics_status == "reported_unverified"
        )

        record(
            f"economics_label:{index}",
            economics_valid,
            (
                f"Candidate {key} correctly labels historical "
                "economics as unverified."
                if economics_valid
                else f"Candidate {key} has an incorrect economics status."
            ),
            refs,
        )

        if not amount_valid:
            continue

        total += amount

        scope_id = key[0]

        scope_spending[scope_id] = (
            scope_spending.get(
                scope_id,
                Decimal("0"),
            )
            + amount
        )

        # Candidate-specific spending ceiling
        candidate_cap = (
            _decimal(
                _get(candidate, "max_spend_usd")
            )
            if candidate is not None
            else None
        )

        candidate_cap_valid = (
            candidate_cap is not None
            and candidate_cap >= 0
            and amount <= candidate_cap
        )

        record(
            f"candidate_cap:{index}",
            candidate_cap_valid,
            (
                f"Candidate {key} is within its spending cap."
                if candidate_cap_valid
                else (
                    f"Candidate {key} exceeds its cap "
                    "or the cap is unknown."
                )
            ),
            refs,
        )

    # ---------------------------------------------------------
    # 5. Shared original scope ceilings
    # ---------------------------------------------------------

    for scope_id, spent in scope_spending.items():
        cap = scope_caps.get(scope_id)

        scope_cap_valid = (
            cap is not None
            and spent <= cap
        )

        record(
            f"scope_cap:{scope_id}",
            scope_cap_valid,
            (
                f"Scope {scope_id} spending is within its original cap."
                if scope_cap_valid
                else f"Scope {scope_id} cap is missing or exceeded."
            ),
        )

    # ---------------------------------------------------------
    # 6. Aggregate campaign budget
    # ---------------------------------------------------------

    if budget_valid:
        campaign_budget_valid = total <= budget

        record(
            "campaign_budget",
            campaign_budget_valid,
            (
                f"Allocated ${total} against budget ${budget}."
                if campaign_budget_valid
                else (
                    f"Allocation ${total} exceeds "
                    f"budget ${budget}."
                )
            ),
        )

        expected_unallocated = budget - total

        reported_unallocated = _decimal(
            optimization_data.get(
                "unallocated_budget_usd"
            )
        )

        unallocated_valid = (
            expected_unallocated >= 0
            and reported_unallocated is not None
            and reported_unallocated == expected_unallocated
        )

        record(
            "unallocated_budget",
            unallocated_valid,
            (
                "Unallocated budget arithmetic is correct."
                if unallocated_valid
                else (
                    "Unallocated budget does not match "
                    "independent arithmetic."
                )
            ),
        )

    # ---------------------------------------------------------
    # 7. Independent allocation total
    # ---------------------------------------------------------

    reported_total = _decimal(
        optimization_data.get("allocated_usd")
    )

    allocated_total_valid = (
        reported_total is not None
        and reported_total == total
    )

    record(
        "allocated_total",
        allocated_total_valid,
        (
            "Reported allocation total matches independently "
            "summed allocations."
            if allocated_total_valid
            else (
                "Reported allocation total does not match "
                "allocation records."
            )
        ),
    )

    # ---------------------------------------------------------
    # 8. Economics warning
    # ---------------------------------------------------------

    warnings.append(
        "Historical reported CPO was not independently verified "
        "and is not treated as a guaranteed future unit cost."
    )

    # ---------------------------------------------------------
    # 9. Final audit result
    # ---------------------------------------------------------

    passed = (
        bool(checks)
        and all(check.passed for check in checks)
    )

    return AuditResult(
        case_id=case_id,
        passed=passed,
        checks=checks,
        violations=violations,
        warnings=warnings,
    )
