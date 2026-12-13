
"""
FREAKORACLE — Scope-Aware Cap-Based Budget Allocator.

Reported CPO is used only as a deterministic ranking heuristic.
It is not a verified forecast or allocation-unit cost.
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Iterable


CENT = Decimal("0.01")
ZERO = Decimal("0")


def to_decimal(value, field_name):
    if value is None:
        return None

    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Invalid {field_name}: {value!r}") from exc

    if not result.is_finite():
        raise ValueError(f"{field_name} must be finite.")

    return result


def _money(value, field_name, *, required=False):
    result = to_decimal(value, field_name)

    if result is None:
        if required:
            raise ValueError(f"{field_name} is required.")
        return None

    if result != result.quantize(CENT):
        raise ValueError(
            f"{field_name} must have no more than two decimal places."
        )

    return result


@dataclass(frozen=True)
class CandidateAllocation:
    scope_id: str
    ad_id: str
    allocation_usd: Decimal
    reported_cost_per_outcome_usd: Decimal
    economics_status: str
    evidence_refs: tuple[str, ...]
    reason: str


@dataclass(frozen=True)
class CandidateExclusion:
    scope_id: str
    ad_id: str
    reason: str
    evidence_refs: tuple[str, ...]


@dataclass(frozen=True)
class AllocationResult:
    case_id: str
    budget_usd: Decimal
    allocated_usd: Decimal
    unallocated_budget_usd: Decimal
    allocations: tuple[CandidateAllocation, ...]
    exclusions: tuple[CandidateExclusion, ...]
    status: str
    strategy: str

    def to_dict(self):
        return {
            "case_id": self.case_id,
            "budget_usd": str(self.budget_usd),
            "allocated_usd": str(self.allocated_usd),
            "unallocated_budget_usd": str(
                self.unallocated_budget_usd
            ),
            "allocations": [
                {
                    "scope_id": item.scope_id,
                    "ad_id": item.ad_id,
                    "allocation_usd": str(item.allocation_usd),
                    "reported_cost_per_outcome_usd": str(
                        item.reported_cost_per_outcome_usd
                    ),
                    "economics_status": item.economics_status,
                    "evidence_refs": list(item.evidence_refs),
                    "reason": item.reason,
                }
                for item in self.allocations
            ],
            "exclusions": [
                {
                    "scope_id": item.scope_id,
                    "ad_id": item.ad_id,
                    "reason": item.reason,
                    "evidence_refs": list(item.evidence_refs),
                }
                for item in self.exclusions
            ],
            "status": self.status,
            "strategy": self.strategy,
        }


def _validate_candidate(candidate):
    if not candidate.allowed:
        return "Candidate failed constraint evaluation."

    if candidate.economics_status != "reported_unverified":
        return "Candidate does not have usable reported economics."

    cpo = to_decimal(
        candidate.reported_cost_per_outcome_usd,
        "reported cost per outcome",
    )

    if cpo is None or cpo <= ZERO:
        return "Positive reported cost per outcome is unavailable."

    if not candidate.scope_id or not candidate.ad_id:
        return "Candidate scope_id or ad_id is missing."

    scope_cap = _money(
        getattr(candidate, "scope_max_spend_usd", None),
        "scope maximum spend cap",
        required=True,
    )

    if scope_cap <= ZERO:
        return "Scope maximum spend cap is not positive."

    effective_cap = _money(
        candidate.max_spend_usd,
        "candidate maximum spend cap",
        required=True,
    )

    if effective_cap <= ZERO:
        return "Candidate maximum spend cap is not positive."

    if effective_cap > scope_cap:
        return "Candidate cap exceeds its scope maximum spend cap."

    ad_cap = _money(
        getattr(candidate, "ad_max_spend_usd", None),
        "ad maximum spend cap",
    )

    if ad_cap is not None and ad_cap <= ZERO:
        return "Ad maximum spend cap is not positive."

    if ad_cap is not None and effective_cap > ad_cap:
        return "Candidate cap exceeds its ad maximum spend cap."

    return None


def allocate_budget(request, candidates: Iterable):
    """Allocate budget using reported CPO ranking and shared caps."""

    if getattr(request, "objective", None) != "cost_per_outcome":
        raise ValueError(
            "Cap-based allocator currently supports only "
            "'cost_per_outcome'."
        )

    budget = _money(
        request.budget_usd,
        "campaign budget",
        required=True,
    )

    if budget < ZERO:
        raise ValueError("Campaign budget must be non-negative.")

    allocations = []
    exclusions = []
    eligible = []
    seen_pairs = set()
    scope_caps = {}

    # Validate candidate identities and shared scope-cap consistency.
    candidates = list(candidates)

    for candidate in candidates:
        pair = (candidate.scope_id, candidate.ad_id)
        refs = tuple(getattr(candidate, "evidence_refs", ()) or ())

        if pair in seen_pairs:
            raise ValueError(
                f"Duplicate candidate identity: {pair!r}"
            )
        seen_pairs.add(pair)

        reason = _validate_candidate(candidate)

        if reason is not None:
            exclusions.append(
                CandidateExclusion(
                    scope_id=candidate.scope_id,
                    ad_id=candidate.ad_id,
                    reason=reason,
                    evidence_refs=refs,
                )
            )
            continue

        scope_id = candidate.scope_id
        scope_cap = _money(
            candidate.scope_max_spend_usd,
            "scope maximum spend cap",
            required=True,
        )

        previous_cap = scope_caps.get(scope_id)

        if previous_cap is not None and previous_cap != scope_cap:
            raise ValueError(
                f"Inconsistent scope cap for scope {scope_id!r}."
            )

        scope_caps[scope_id] = scope_cap

        cpo = to_decimal(
            candidate.reported_cost_per_outcome_usd,
            "reported cost per outcome",
        )

        cap = _money(
            candidate.max_spend_usd,
            "candidate maximum spend cap",
            required=True,
        )

        eligible.append((candidate, cpo, cap))

    eligible.sort(
        key=lambda item: (
            item[1],
            item[0].scope_id,
            item[0].ad_id,
        )
    )

    remaining_budget = budget
    remaining_by_scope = dict(scope_caps)

    for candidate, cpo, candidate_cap in eligible:
        if remaining_budget <= ZERO:
            break

        scope_id = candidate.scope_id
        scope_remaining = remaining_by_scope[scope_id]

        allocation_amount = min(
            candidate_cap,
            scope_remaining,
            remaining_budget,
        )

        allocation_amount = allocation_amount.quantize(CENT)

        if allocation_amount <= ZERO:
            continue

        allocations.append(
            CandidateAllocation(
                scope_id=scope_id,
                ad_id=candidate.ad_id,
                allocation_usd=allocation_amount,
                reported_cost_per_outcome_usd=cpo,
                economics_status=candidate.economics_status,
                evidence_refs=tuple(
                    getattr(candidate, "evidence_refs", ()) or ()
                ),
                reason=(
                    "Allocated by ascending reported CPO, subject to "
                    "campaign, shared scope, and candidate caps. "
                    "Reported economics are unverified."
                ),
            )
        )

        remaining_budget -= allocation_amount
        remaining_by_scope[scope_id] -= allocation_amount

    allocated_budget = sum(
        (item.allocation_usd for item in allocations),
        ZERO,
    )

    unallocated_budget = budget - allocated_budget

    if allocated_budget == ZERO:
        status = "unavailable"
    elif unallocated_budget > ZERO:
        status = "partially_allocated"
    else:
        status = "allocated"

    return AllocationResult(
        case_id=request.case_id,
        budget_usd=budget,
        allocated_usd=allocated_budget,
        unallocated_budget_usd=unallocated_budget,
        allocations=tuple(allocations),
        exclusions=tuple(exclusions),
        status=status,
        strategy="reported_cpo_ranked_scope_aware_cap_based",
    )
