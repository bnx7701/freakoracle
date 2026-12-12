
"""FREAKORACLE shared contracts and submission schema."""

from dataclasses import dataclass, field
from typing import Any


OUTPUT_COLUMNS = (
    "case_id",
    "allocations_json",
    "unallocated_budget_usd",
    "decision_metrics_json",
    "creative_recommendations_json",
    "comparisons_json",
    "evidence_refs_json",
    "rationale",
)


@dataclass(frozen=True)
class SubmissionRecord:
    case_id: str
    allocations_json: str
    unallocated_budget_usd: str
    decision_metrics_json: str
    creative_recommendations_json: str
    comparisons_json: str
    evidence_refs_json: str
    rationale: str

    def to_dict(self) -> dict[str, str]:
        """Return fields in the exact submission column order."""
        return {
            column: getattr(self, column)
            for column in OUTPUT_COLUMNS
        }

    def validate(self) -> None:
        """Validate required fields and JSON-encoded columns."""
        import json

        if not self.case_id:
            raise ValueError("case_id cannot be empty.")

        json_columns = (
            "allocations_json",
            "decision_metrics_json",
            "creative_recommendations_json",
            "comparisons_json",
            "evidence_refs_json",
        )

        for column in json_columns:
            value = getattr(self, column)
            try:
                json.loads(value)
            except (TypeError, json.JSONDecodeError) as exc:
                raise ValueError(
                    f"Invalid JSON in {column} for {self.case_id}"
                ) from exc


@dataclass
class CaseRunResult:
    """Complete internal result for one campaign request."""

    case_id: str
    status: str = "not_processed"
    parsed_request: Any = None
    evidence: Any = None
    temporal_evidence: Any = None
    metrics: Any = None
    constraints: Any = None
    optimization: Any = None
    uncertainty: Any = None
    creative_analysis: Any = None
    experiment_analysis: Any = None
    reasoning: Any = None
    provenance: Any = None
    evidence_graph: Any = None
    submission: SubmissionRecord | None = None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
