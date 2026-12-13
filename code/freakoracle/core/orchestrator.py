
"""FREAKORACLE central case orchestration pipeline."""

from dataclasses import asdict, dataclass, is_dataclass
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

from freakoracle.data.retrieval import CaseRetrievalService

from freakoracle.intelligence.request_parser import RequestParser
from freakoracle.intelligence.creative_agent import CreativeAgent
from freakoracle.intelligence.experiment_agent import ExperimentAgent
from freakoracle.intelligence.reasoning_engine import ReasoningEngine

from freakoracle.decision.constraints import evaluate_constraints
from freakoracle.decision.metrics import calculate_case_metrics
from freakoracle.decision.candidate_builder import build_candidates
from freakoracle.decision.allocator import allocate_budget

from freakoracle.evidence.provenance import build_outcome_provenance
from freakoracle.evidence.uncertainty import summarize_uncertainty
from freakoracle.evidence.evidence_graph import build_case_evidence_graph

from freakoracle.verification.decision_auditor import DecisionAuditor


def _serialize(value: Any):
    """Convert pipeline objects into JSON-compatible values."""

    if is_dataclass(value):
        return _serialize(asdict(value))

    if isinstance(value, dict):
        return {
            str(key): _serialize(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple, set)):
        return [_serialize(item) for item in value]

    if isinstance(value, (date, datetime)):
        return value.isoformat()

    if isinstance(value, Decimal):
        return str(value)

    if hasattr(value, "to_dict") and callable(value.to_dict):
        return _serialize(value.to_dict())

    return value


@dataclass
class OrchestrationResult:
    """Complete output from processing one marketing request."""

    case_id: str
    campaign_id: str
    status: str
    parsed_request: Any
    retrieval: Any
    metrics: Any
    constraints: Any
    provenance: Any
    uncertainty: Any
    evidence_graph: Any
    creative_analysis: Any
    experiment_analysis: Any
    reasoning: Any
    warnings: tuple[str, ...]
    audit_report: Any = None
    candidate_build: Any = None
    allocation: Any = None

    def to_dict(self):
        return {
            "case_id": self.case_id,
            "campaign_id": self.campaign_id,
            "status": self.status,
            "parsed_request": _serialize(self.parsed_request),
            "retrieval": _serialize(self.retrieval),
            "metrics": _serialize(self.metrics),
            "constraints": _serialize(self.constraints),
            "provenance": _serialize(self.provenance),
            "uncertainty": _serialize(self.uncertainty),
            "evidence_graph": _serialize(self.evidence_graph),
            "creative_analysis": _serialize(self.creative_analysis),
            "experiment_analysis": _serialize(
                self.experiment_analysis
            ),
            "reasoning": _serialize(self.reasoning),
            "warnings": list(self.warnings),
            "audit_report": _serialize(self.audit_report),
            "candidate_build": _serialize(self.candidate_build),
            "allocation": _serialize(self.allocation),
        }


class FREAKORACLEOrchestrator:
    """
    Coordinates retrieval, evidence assessment, constraints,
    candidate construction, allocation, independent auditing,
    and conservative decision reasoning.
    """

    def __init__(
        self,
        retrieval_service=None,
        request_parser=None,
        creative_agent=None,
        experiment_agent=None,
        reasoning_engine=None,
        decision_auditor=None,
    ):
        self.retrieval_service = (
            retrieval_service or CaseRetrievalService()
        )

        self.request_parser = request_parser or RequestParser()

        self.creative_agent = creative_agent or CreativeAgent()

        self.experiment_agent = (
            experiment_agent or ExperimentAgent()
        )

        self.reasoning_engine = (
            reasoning_engine or ReasoningEngine()
        )

        self.decision_auditor = (
            decision_auditor or DecisionAuditor()
        )

    @staticmethod
    def _temporal_records(temporal_evidence, key):
        result = temporal_evidence.get(key)

        if result is None:
            return []

        return list(result.eligible)

    def run_case(self, request, *, campaign_briefs=None):
        """Execute the complete analysis pipeline for one request."""

        # 1. Parse structured request fields.
        parsed = self.request_parser.parse(request)

        # 2. Retrieve case-specific evidence.
        retrieval = self.retrieval_service.retrieve_case(
            request,
            campaign_briefs=campaign_briefs,
        )

        evidence = retrieval.evidence
        temporal = retrieval.temporal_evidence

        deliveries = self._temporal_records(
            temporal, "deliveries"
        )

        outcomes = self._temporal_records(
            temporal, "outcomes"
        )

        secondary = self._temporal_records(
            temporal, "secondary_reports"
        )

        limits = self._temporal_records(
            temporal, "ad_limits"
        )

        ab_tests = self._temporal_records(
            temporal, "ab_tests"
        )

        video_metrics = self._temporal_records(
            temporal, "video_metrics"
        )

        # 3. Calculate metrics using eligible evidence.
        filtered_evidence = SimpleNamespace(
            deliveries=deliveries,
            outcomes=outcomes,
        )

        metrics = calculate_case_metrics(
            filtered_evidence,
            parsed.success_event,
        )

        # 4. Build outcome provenance and uncertainty.
        provenance = build_outcome_provenance(
            outcomes,
            as_of=parsed.as_of,
        )

        uncertainty = summarize_uncertainty(
            provenance.records
        )

        # 5. Evaluate hard constraints.
        constraints = evaluate_constraints(
            parsed,
            scopes=evidence.scopes,
            campaign_ads=evidence.ads,
            deliveries=deliveries,
            ad_limits=limits,
            secondary_reports=secondary,
        )

        # 6. Construct candidate-level evidence.
        candidate_build = build_candidates(
            parsed,
            evidence,
            constraints,
        )

        # 7. Allocate budget conservatively.
        allocation_result = None
        allocation_error = None

        if parsed.objective == "cost_per_outcome":
            try:
                allocation_result = allocate_budget(
                    parsed,
                    candidate_build.candidates,
                )

            except (ValueError, TypeError, ArithmeticError) as exc:
                allocation_error = (
                    f"Cost-per-outcome allocation could not be "
                    f"completed: {exc}"
                )

        else:
            allocation_error = (
                f"Objective '{parsed.objective}' requires "
                "objective-specific verified unit economics. "
                "The current candidate evidence does not provide "
                "those required fields. No allocation was made."
            )

        if allocation_result is not None:
            optimization = {
                "status": allocation_result.status,
                "allocations": _serialize(
                    allocation_result.allocations
                ),
                "exclusions": _serialize(
                    allocation_result.exclusions
                ),
                "allocated_usd": str(
                    allocation_result.allocated_usd
                ),
                "unallocated_budget_usd": str(
                    allocation_result.unallocated_budget_usd
                ),
                "strategy": allocation_result.strategy,
                "reason": (
                    "Allocation ranked eligible candidates using "
                    "reported historical cost per outcome and "
                    "enforced candidate, scope, and campaign caps. "
                    "Historical economics remain unverified."
                ),
            }

        else:
            optimization = {
                "status": "insufficient_information",
                "allocations": [],
                "exclusions": [],
                "allocated_usd": "0.00",
                "unallocated_budget_usd": (
                    str(parsed.budget_usd)
                    if parsed.budget_usd is not None
                    else None
                ),
                "strategy": None,
                "reason": allocation_error,
            }

        # 8. Build the evidence graph.
        evidence_graph = build_case_evidence_graph(
            parsed,
            scopes=evidence.scopes,
            campaign_ads=evidence.ads,
            deliveries=deliveries,
            outcome_reports=outcomes,
            secondary_reports=secondary,
            ad_limits=limits,
            ab_tests=ab_tests,
            video_metrics=video_metrics,
        )

        # 9. Analyze campaign creatives.
        creative_analysis = self.creative_agent.analyze(
            evidence.ads,
            campaign_id=parsed.campaign_id,
        )

        # 10. Analyze experiment design.
        experiment_analysis = self.experiment_agent.analyze(
            ab_tests,
            deliveries=deliveries,
            outcome_reports=outcomes,
            as_of=parsed.as_of,
            success_event=parsed.success_event,
        )

        # 11. Run independent decision audit.
        audit_report = None

        if allocation_result is not None:
            try:
                audit = self.decision_auditor.audit(
                    parsed,
                    constraints,
                    allocation_result,
                    scopes=evidence.scopes,
                )

                audit_report = audit.to_dict()

            except Exception as exc:
                audit_report = {
                    "case_id": parsed.case_id,
                    "passed": False,
                    "status": "audit_error",
                    "reason": str(exc),
                }

        else:
            audit_report = {
                "case_id": parsed.case_id,
                "passed": None,
                "status": "not_run",
                "reason": (
                    "Independent audit was not run because "
                    "no valid allocation was produced."
                ),
            }

        # 12. Produce conservative decision reasoning.
        reasoning = self.reasoning_engine.reason(
            parsed,
            constraints=constraints,
            metrics=metrics,
            uncertainty=uncertainty,
            optimization=optimization,
            creative_analysis=creative_analysis,
            experiment_analysis=experiment_analysis,
        )

        # 13. Collect warnings.
        warnings = list(retrieval.warnings)
        warnings.extend(parsed.ambiguities)

        if allocation_error is not None:
            warnings.append(
                "Budget allocation was unavailable: "
                f"{allocation_error}"
            )

        elif allocation_result is not None:
            warnings.append(
                "Allocation uses reported historical CPO for ranking "
                "only. Economics are not independently verified."
            )

            if allocation_result.unallocated_budget_usd > 0:
                warnings.append(
                    "Some campaign budget remains unallocated "
                    "because eligible candidate and scope caps "
                    "limit allocation."
                )

        if audit_report.get("status") == "audit_error":
            warnings.append(
                "Independent decision audit encountered an error."
            )

        elif audit_report.get("status") == "not_run":
            warnings.append(
                "Independent decision audit was not run because "
                "no valid allocation was available."
            )

        elif audit_report.get("passed") is False:
            warnings.append(
                "Independent decision audit failed. "
                "Allocation must not be treated as audited."
            )

        # 14. Return complete orchestration result.
        return OrchestrationResult(
            case_id=parsed.case_id,
            campaign_id=parsed.campaign_id,
            status=reasoning.decision_status,
            parsed_request=parsed,
            retrieval=retrieval,
            metrics=metrics,
            constraints=constraints,
            provenance=provenance,
            uncertainty=uncertainty,
            evidence_graph=evidence_graph,
            creative_analysis=creative_analysis,
            experiment_analysis=experiment_analysis,
            reasoning=reasoning,
            warnings=tuple(dict.fromkeys(warnings)),
            audit_report=audit_report,
            candidate_build=candidate_build,
            allocation=allocation_result,
        )

    def run_all(self, requests=None, *, campaign_briefs=None):
        """Process multiple requests independently."""

        retrieval_results = self.retrieval_service.retrieve_all(
            requests,
            campaign_briefs=campaign_briefs,
        )

        return [
            self.run_case(
                result.request,
                campaign_briefs={
                    result.request.campaign_id: result.campaign_brief
                },
            )
            for result in retrieval_results
        ]
