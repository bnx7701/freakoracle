
"""FREAKORACLE deterministic case reasoning engine.

Combines deterministic subsystem outputs into an auditable
case-level assessment.

The engine does not authorize actions or override hard constraints.
"""

from dataclasses import dataclass, field
from typing import Any


def _as_dict(value):
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    if hasattr(value, "to_dict"):
        result = value.to_dict()
        return result if isinstance(result, dict) else {}
    return {}


def _get(value, key, default=None):
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def _candidate_key(item):
    scope_id = _get(item, "scope_id")
    ad_id = _get(item, "ad_id")

    if scope_id is None or ad_id is None:
        return None

    scope_id = str(scope_id).strip()
    ad_id = str(ad_id).strip()

    if not scope_id or not ad_id:
        return None

    return scope_id, ad_id


@dataclass
class ReasoningResult:
    case_id: str
    campaign_id: str
    decision_status: str
    decision_summary: str
    hard_constraints_passed: bool
    allocation_allowed: bool
    evidence_status: str
    key_findings: list[dict] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    unresolved_questions: list[str] = field(default_factory=list)
    evidence_refs: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)

    def to_dict(self):
        return {
            "case_id": self.case_id,
            "campaign_id": self.campaign_id,
            "decision_status": self.decision_status,
            "decision_summary": self.decision_summary,
            "hard_constraints_passed": self.hard_constraints_passed,
            "allocation_allowed": self.allocation_allowed,
            "evidence_status": self.evidence_status,
            "key_findings": self.key_findings,
            "risks": self.risks,
            "unresolved_questions": self.unresolved_questions,
            "evidence_refs": self.evidence_refs,
            "limitations": self.limitations,
        }


def reason_about_case(
    request,
    *,
    constraints=None,
    metrics=None,
    uncertainty=None,
    optimization=None,
    creative_analysis=None,
    experiment_analysis=None,
):
    """Build a conservative, auditable case-level decision."""

    constraints_data = _as_dict(constraints)
    metrics_data = _as_dict(metrics)
    uncertainty_data = _as_dict(uncertainty)
    optimization_data = _as_dict(optimization)
    creative_data = _as_dict(creative_analysis)
    experiment_data = _as_dict(experiment_analysis)

    case_id = str(_get(request, "case_id", "unknown"))
    campaign_id = str(_get(request, "campaign_id", "unknown"))

    # 1. Constraint assessment.
    # Structured candidates are authoritative when supplied.
    # Legacy "checks" are treated as global hard gates.
    structured_mode = "candidates" in constraints_data

    if structured_mode:
        checks = constraints_data.get("candidates") or []

        allowed_candidates = [
            item for item in checks
            if _get(item, "allowed") is True
        ]

        blocked_candidates = [
            item for item in checks
            if _get(item, "allowed") is not True
        ]

        constraints_passed = bool(allowed_candidates)

    else:
        checks = constraints_data.get("checks") or []

        allowed_candidates = []
        blocked_candidates = [
            item for item in checks
            if _get(item, "allowed") is not True
        ]

        # A legacy check list represents required global gates:
        # every gate must pass.
        constraints_passed = (
            bool(checks)
            and all(_get(item, "allowed") is True for item in checks)
        )

    findings = []
    risks = []
    unresolved = []
    refs = set()
    limitations = []

    if checks:
        findings.append({
            "type": "constraint_assessment",
            "mode": (
                "structured_candidates"
                if structured_mode else "legacy_global_checks"
            ),
            "allowed_candidates": (
                len(allowed_candidates)
                if structured_mode
                else int(constraints_passed)
            ),
            "blocked_or_unknown_candidates": len(blocked_candidates),
        })

        if blocked_candidates:
            risks.append(
                f"{len(blocked_candidates)} constraint item(s) "
                "were blocked or remain insufficiently verified."
            )
    else:
        unresolved.append(
            "No candidate constraint assessment was supplied."
        )

    for item in checks:
        item_refs = _get(item, "evidence_refs", []) or []
        for ref in item_refs:
            refs.add(str(ref))

        # Structured constraint reports store evidence references
        # inside individual checks.
        nested_checks = _get(item, "checks", []) or []
        for nested in nested_checks:
            for ref in (_get(nested, "evidence_refs", []) or []):
                refs.add(str(ref))

    # 2. Performance metrics.
    metric_values = metrics_data.get("metrics", metrics_data)

    if metric_values:
        findings.append({
            "type": "performance_metrics",
            "data": metric_values,
        })
    else:
        unresolved.append("Performance metrics are unavailable.")

    # 3. Evidence quality.
    evidence_status = uncertainty_data.get("status", "unavailable")

    if evidence_status != "confirmed":
        risks.append(
    f"Evidence status is {evidence_status}; "
    "do not treat unresolved evidence as confirmed."
)
           
        

    if uncertainty_data:
        findings.append({
            "type": "evidence_quality",
            "data": uncertainty_data,
        })

    # 4. Optimization and allocation validation.
    allocations = optimization_data.get("allocations") or []
    unallocated = optimization_data.get("unallocated_budget_usd")

    if structured_mode:
        allowed_candidate_keys = {
            key
            for item in allowed_candidates
            if (key := _candidate_key(item)) is not None
        }

        # Structured allocations must identify both scope and ad.
        allocation_matches_constraints = (
            bool(allocations)
            and bool(allowed_candidate_keys)
            and all(
                (key := _candidate_key(item)) is not None
                and key in allowed_candidate_keys
                for item in allocations
            )
        )
    else:
        # Legacy checks don't provide candidate identities.
        # Their global gates still control allocation permission.
        allocation_matches_constraints = (
            bool(allocations) and constraints_passed
        )

    allocation_allowed = (
        constraints_passed
        and allocation_matches_constraints
    )

    if allocations:
        findings.append({
            "type": "optimization",
            "allocation_count": len(allocations),
            "allocations": allocations,
            "unallocated_budget_usd": unallocated,
        })

        if not allocation_matches_constraints:
            risks.append(
                "One or more proposed allocations do not match "
                "the verified constraint assessment."
            )
            unresolved.append(
                "The proposed allocation failed constraint validation."
            )
    else:
        unresolved.append(
            "No feasible allocation was produced from the supplied inputs."
        )

    # 5. Creative analysis.
    if creative_data:
        recommendations = creative_data.get("recommendations", [])

        findings.append({
            "type": "creative_analysis",
            "recommendation_count": len(recommendations),
            "status": "hypothesis_only",
        })

        limitations.append(
            "Creative recommendations are hypotheses, "
            "not measured performance."
        )

    # 6. Experiment analysis.
    if experiment_data:
        comparisons = experiment_data.get("comparisons", [])

        supported = [
            item for item in comparisons
            if _get(item, "causal_status") == "design_supported"
        ]

        findings.append({
            "type": "experiment_analysis",
            "comparison_count": len(comparisons),
            "design_supported_count": len(supported),
        })

        limitations.append(
            "Experiment design support does not establish "
            "statistical significance or business lift."
        )

    # 7. Final decision.
    if not constraints_passed:
        decision_status = "blocked_or_unverified"
        summary = (
            "Allocation is not authorized because the required "
            "hard constraints did not all pass, or no eligible "
            "candidate was established."
        )
        allocation_allowed = False

    elif allocation_allowed:
        decision_status = "feasible"
        summary = (
            "A feasible allocation was produced using inputs "
            "that passed the applicable constraint validation."
        )

    elif allocations:
        decision_status = "blocked_or_unverified"
        summary = (
            "The proposed allocation failed constraint validation. "
            "Allocation is not authorized."
        )

    else:
        decision_status = "insufficient_information"
        summary = (
            "Hard constraints passed, but no valid allocation "
            "was produced from the available evidence."
        )

    # 8. Global limitations.
    limitations.extend([
        "This assessment does not replace the independent decision auditor.",
        "Missing values are not interpreted as zero.",
        "Projected results are not confirmed outcomes.",
        "Allocation identity validation does not independently "
        "verify spending caps, unit costs, or objective calculations.",
    ])

    return ReasoningResult(
        case_id=case_id,
        campaign_id=campaign_id,
        decision_status=decision_status,
        decision_summary=summary,
        hard_constraints_passed=constraints_passed,
        allocation_allowed=allocation_allowed,
        evidence_status=evidence_status,
        key_findings=findings,
        risks=risks,
        unresolved_questions=unresolved,
        evidence_refs=sorted(refs),
        limitations=limitations,
    )


class ReasoningEngine:
    """Object-oriented interface for the reasoning engine."""

    def reason(self, request, **kwargs):
        return reason_about_case(request, **kwargs)
