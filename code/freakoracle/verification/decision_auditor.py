
"""FREAKORACLE independent decision auditor.

Independently validates optimizer output against:
- Request budget
- Candidate hard-constraint decisions
- Candidate spending ceilings
- Shared scope spending ceilings
- Allocation unit costs and arithmetic
- Aggregate optimization totals

The auditor does not trust the optimizer's status field.
Unknown evidence is never interpreted as a pass.
"""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any


def _get(record, key, default=None):
    if isinstance(record, dict):
        return record.get(key, default)
    return getattr(record, key, default)


def _as_dict(value):
    if value is None:
        return {}

    if isinstance(value, dict):
        return value

    if hasattr(value, "to_dict"):
        result = value.to_dict()
        return result if isinstance(result, dict) else {}

    return {}


def _decimal(value):
    if value is None or value == "":
        return None

    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _positive_integer(value):
    if isinstance(value, bool):
        return None

    try:
        number = int(value)

        if number <= 0 or str(number) != str(value).strip():
            return None

        return number

    except (ValueError, TypeError):
        return None


def _candidate_key(record):
    scope_id = _get(record, "scope_id")
    ad_id = _get(record, "ad_id")

    if scope_id is None or ad_id is None:
        return None

    scope_id = str(scope_id).strip()
    ad_id = str(ad_id).strip()

    if not scope_id or not ad_id:
        return None

    return scope_id, ad_id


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
            "passed_checks": sum(
                1 for check in self.checks if check.passed
            ),
            "failed_checks": sum(
                1 for check in self.checks if not check.passed
            ),
            "checks": [
                check.to_dict()
                for check in self.checks
            ],
            "violations": list(self.violations),
            "warnings": list(self.warnings),
        }


class DecisionAuditor:
    """Independent verification service for FREAKORACLE decisions."""

    def audit(
        self,
        request,
        constraints,
        optimization,
        *,
        scopes=(),
    ):
        return audit_decision(
            request,
            constraints,
            optimization,
            scopes=scopes,
        )


def audit_decision(
    request,
    constraints,
    optimization,
    *,
    scopes=(),
):
    """Audit an optimization result independently.

    Args:
        request:
            MarketingRequest or equivalent dictionary.

        constraints:
            ConstraintReport or its dictionary representation.

        optimization:
            OptimizationResult or its dictionary representation.

        scopes:
            Original case scope records. Required to independently
            verify shared scope spending ceilings.

    Returns:
        AuditResult

    A missing scope budget fails closed when an allocation uses
    that scope. Candidate ceilings alone cannot prove that multiple
    allocations respect a shared scope ceiling.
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
            severity="error",
            evidence_refs=tuple(str(ref) for ref in refs),
        )

        checks.append(check)

        if not passed:
            violations.append(message)

    # ---------------------------------------------------------
    # 1. Validate request budget
    # ---------------------------------------------------------

    request_budget = _decimal(
        _get(request, "budget_usd")
    )

    if request_budget is None or request_budget < 0:
        record(
            "request_budget",
            False,
            "Request budget is missing, invalid, or negative.",
        )
        request_budget_valid = False
    else:
        record(
            "request_budget",
            True,
            f"Request budget is valid: ${request_budget}.",
        )
        request_budget_valid = True

    # ---------------------------------------------------------
    # 2. Validate candidate authorization
    # ---------------------------------------------------------

    candidates = constraint_data.get("candidates", []) or []

    candidate_map = {}

    for candidate in candidates:
        key = _candidate_key(candidate)

        if key is None:
            warnings.append(
                "A constraint candidate has missing identity fields."
            )
            continue

        if key in candidate_map:
            candidate_map[key] = None
            warnings.append(
                f"Duplicate constraint candidate identity: {key}."
            )
        else:
            candidate_map[key] = candidate

    allocations = optimization_data.get(
        "allocations",
        [],
    ) or []

    for key, candidate in candidate_map.items():
        if candidate is None:
            continue

        candidate_allowed = (
            _get(candidate, "allowed") is True
        )

        candidate_checks = _get(candidate, "checks", []) or []

        checks_passed = all(
            _get(item, "status") == "pass"
            for item in candidate_checks
        )

        if not candidate_checks:
            checks_passed = False

        record(
            f"candidate_authorization:{key[0]}:{key[1]}",
            candidate_allowed and checks_passed,
            (
                f"Candidate {key} passed authorization."
                if candidate_allowed and checks_passed
                else f"Candidate {key} is blocked, unknown, "
                     "or has incomplete constraint evidence."
            ),
        )

    # ---------------------------------------------------------
    # 3. Build original scope-budget map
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
        else:
            # Conflicting records are treated conservatively.
            existing = scope_caps[scope_id]

            if existing is not None:
                scope_caps[scope_id] = min(existing, cap)

    # ---------------------------------------------------------
    # 4. Validate individual allocations
    # ---------------------------------------------------------

    total_allocated = Decimal("0")
    scope_spending = {}
    candidate_spending = {}
    seen_allocations = set()

    allocation_records_valid = True

    for index, allocation in enumerate(allocations):

        key = _candidate_key(allocation)

        if key is None:
            record(
                f"allocation_identity:{index}",
                False,
                f"Allocation {index} has missing scope_id or ad_id.",
            )
            allocation_records_valid = False
            continue

        if key in seen_allocations:
            record(
                f"allocation_duplicate:{index}",
                False,
                f"Duplicate allocation for candidate {key}.",
            )
            allocation_records_valid = False
            continue

        seen_allocations.add(key)

        candidate = candidate_map.get(key)

        authorized = (
            candidate is not None
            and _get(candidate, "allowed") is True
            and bool(_get(candidate, "checks", []))
            and all(
                _get(item, "status") == "pass"
                for item in _get(candidate, "checks", [])
            )
        )

        record(
            f"allocation_authorization:{index}",
            authorized,
            (
                f"Allocation {key} uses an authorized candidate."
                if authorized
                else f"Allocation {key} does not match a fully "
                     "authorized candidate."
            ),
        )

        if not authorized:
            allocation_records_valid = False

        # Units must be positive integers.
        units = _positive_integer(
            _get(allocation, "units")
        )

        record(
            f"allocation_units:{index}",
            units is not None,
            (
                f"Allocation {key} has {units} valid units."
                if units is not None
                else f"Allocation {key} has invalid units."
            ),
        )

        if units is None:
            allocation_records_valid = False
            continue

        # Unit cost must be valid and positive.
        unit_cost = _decimal(
            _get(allocation, "unit_cost_usd")
        )

        record(
            f"allocation_unit_cost:{index}",
            unit_cost is not None and unit_cost > 0,
            (
                f"Allocation {key} has valid unit cost."
                if unit_cost is not None and unit_cost > 0
                else f"Allocation {key} has missing or invalid unit cost."
            ),
        )

        if unit_cost is None or unit_cost <= 0:
            allocation_records_valid = False
            continue

        # Recalculate the allocation independently.
        expected_amount = unit_cost * units

        reported_amount = _decimal(
            _get(allocation, "allocated_usd")
        )

        amount_valid = (
            reported_amount is not None
            and reported_amount == expected_amount
        )

        record(
            f"allocation_arithmetic:{index}",
            amount_valid,
            (
                f"Allocation {key} amount verified: ${expected_amount}."
                if amount_valid
                else f"Allocation {key} amount mismatch. "
                     f"Expected ${expected_amount}; "
                     f"received {reported_amount}."
            ),
        )

        if not amount_valid:
            allocation_records_valid = False

        # Do not aggregate an unverified reported amount.
        if not amount_valid:
            continue

        total_allocated += reported_amount

        scope_id, ad_id = key

        scope_spending[scope_id] = (
            scope_spending.get(scope_id, Decimal("0"))
            + reported_amount
        )

        candidate_spending[key] = (
            candidate_spending.get(key, Decimal("0"))
            + reported_amount
        )

        # Candidate-specific spend ceiling.
        candidate_cap = (
            _decimal(_get(candidate, "max_spend_usd"))
            if candidate is not None
            else None
        )

        candidate_cap_valid = (
            candidate_cap is not None
            and candidate_cap >= 0
        )

        record(
            f"candidate_spend_cap:{index}",
            (
                candidate_cap_valid
                and candidate_spending[key] <= candidate_cap
            ),
            (
                f"Candidate {key} spending is within its cap."
                if (
                    candidate_cap_valid
                    and candidate_spending[key] <= candidate_cap
                )
                else f"Candidate {key} exceeds its cap "
                     "or its spending ceiling is unknown."
            ),
        )

        # Original scope cap, not the optimizer's derived value.
        scope_cap = scope_caps.get(scope_id)

        scope_cap_valid = (
            scope_cap is not None
            and scope_cap >= 0
        )

        record(
            f"shared_scope_cap:{scope_id}:{index}",
            (
                scope_cap_valid
                and scope_spending[scope_id] <= scope_cap
            ),
            (
                f"Scope {scope_id} spending is within its shared cap."
                if (
                    scope_cap_valid
                    and scope_spending[scope_id] <= scope_cap
                )
                else f"Scope {scope_id} shared cap is unavailable "
                     "or spending exceeds it."
            ),
        )

    # ---------------------------------------------------------
    # 5. Validate aggregate request budget
    # ---------------------------------------------------------

    if request_budget_valid:
        record(
            "total_budget_limit",
            total_allocated <= request_budget,
            (
                f"Total allocation ${total_allocated} is within "
                f"request budget ${request_budget}."
                if total_allocated <= request_budget
                else f"Total allocation ${total_allocated} exceeds "
                     f"request budget ${request_budget}."
            ),
        )

    # ---------------------------------------------------------
    # 6. Validate optimizer aggregate totals
    # ---------------------------------------------------------

    reported_allocated = _decimal(
        optimization_data.get("allocated_usd")
    )

    reported_unallocated = _decimal(
        optimization_data.get("unallocated_budget_usd")
    )

    record(
        "reported_allocated_total",
        (
            reported_allocated is not None
            and reported_allocated == total_allocated
        ),
        (
            "Optimizer allocated total matches independently "
            "recalculated allocations."
            if (
                reported_allocated is not None
                and reported_allocated == total_allocated
            )
            else "Optimizer allocated total is missing or incorrect."
        ),
    )

    if request_budget_valid:
        expected_unallocated = request_budget - total_allocated

        record(
            "unallocated_budget",
            (
                expected_unallocated >= 0
                and reported_unallocated is not None
                and reported_unallocated == expected_unallocated
            ),
            (
                "Unallocated budget matches independent calculation."
                if (
                    expected_unallocated >= 0
                    and reported_unallocated is not None
                    and reported_unallocated == expected_unallocated
                )
                else "Unallocated budget is missing, incorrect, "
                     "or total allocation exceeds request budget."
            ),
        )

    # ---------------------------------------------------------
    # 7. Validate objective identity
    # ---------------------------------------------------------

    request_objective = _get(request, "objective")
    optimizer_objective = optimization_data.get("objective")

    record(
        "objective_identity",
        (
            request_objective is not None
            and request_objective == optimizer_objective
        ),
        (
            "Optimizer objective matches the request."
            if (
                request_objective is not None
                and request_objective == optimizer_objective
            )
            else "Optimizer objective does not match the request."
        ),
    )

    # ---------------------------------------------------------
    # 8. Final audit decision
    # ---------------------------------------------------------

    passed = (
        bool(checks)
        and all(check.passed for check in checks)
        and allocation_records_valid
    )

    if not allocations:
        warnings.append(
            "No allocations were supplied. "
            "This audit cannot authorize an allocation."
        )
        passed = False

    return AuditResult(
        case_id=case_id,
        passed=passed,
        checks=checks,
        violations=violations,
        warnings=warnings,
    )
