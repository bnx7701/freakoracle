
"""Deterministic request interpretation for FREAKORACLE."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any


VALID_OBJECTIVES = {
    "net_value",
    "cost_per_outcome",
    "max_confirmed_outcomes",
}

VALID_OPERATORS = {"<", "<=", "=", ">=", ">"}


@dataclass(frozen=True)
class ParsedRequest:
    """Normalized interpretation of a marketing decision request."""

    case_id: str
    campaign_id: str
    question: str

    as_of: date | None
    decision_deadline: date | None
    budget_usd: Decimal | None

    objective: str | None
    success_event: str | None

    secondary_metric: str | None
    secondary_operator: str | None
    secondary_limit_pct: Decimal | None

    requested_entities: tuple[str, ...]
    intent_signals: tuple[str, ...]
    ambiguities: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible representation."""
        result = asdict(self)

        for field in ("as_of", "decision_deadline"):
            value = result[field]
            result[field] = value.isoformat() if value else None

        if result["budget_usd"] is not None:
            result["budget_usd"] = str(result["budget_usd"])

        if result["secondary_limit_pct"] is not None:
            result["secondary_limit_pct"] = str(
                result["secondary_limit_pct"]
            )

        for field in (
            "requested_entities",
            "intent_signals",
            "ambiguities",
        ):
            result[field] = list(result[field])

        return result


def _get(request: Any, field: str, default: Any = None) -> Any:
    """Read a field from either a dataclass-like object or dictionary."""
    if isinstance(request, dict):
        return request.get(field, default)

    return getattr(request, field, default)


def _parse_date(value: Any) -> date | None:
    if value is None or value == "":
        return None

    if isinstance(value, date):
        return value

    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def _parse_decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None

    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None

    if not result.is_finite():
        return None

    return result


def _extract_entities(question: str) -> tuple[str, ...]:
    """Extract explicit ad identifiers and campaign-style identifiers."""
    patterns = (
        r"\b(?:ad|creative)[\s_-]*\d+\b",
        r"\bcampaign[\s_-]*\d+\b",
    )

    found: list[str] = []

    for pattern in patterns:
        for match in re.finditer(pattern, question, flags=re.IGNORECASE):
            value = match.group(0).lower()
            value = re.sub(r"[\s-]+", "_", value)

            if value not in found:
                found.append(value)

    return tuple(found)


def _extract_intent_signals(question: str) -> tuple[str, ...]:
    """Identify decision-related language without assigning unsupported facts."""
    text = question.casefold()

    signal_patterns = {
        "performance_evaluation": (
            "working",
            "performing",
            "performance",
            "effective",
        ),
        "budget_allocation": (
            "allocate",
            "allocation",
            "budget",
            "spend",
        ),
        "profitability": (
            "profit",
            "profitable",
            "net value",
            "contribution",
            "revenue",
        ),
        "outcome_optimization": (
            "outcomes",
            "conversions",
            "sales",
            "fulfilled",
        ),
        "cost_efficiency": (
            "cost per",
            "cost-effective",
            "efficiency",
            "cheapest",
        ),
        "creative_analysis": (
            "creative",
            "ad copy",
            "headline",
            "cta",
            "call to action",
        ),
        "experiment_analysis": (
            "a/b",
            "experiment",
            "test",
            "variant",
            "control group",
        ),
        "risk_constraints": (
            "limit",
            "maximum",
            "cap",
            "deadline",
            "eligibility",
            "risk",
        ),
    }

    signals = []

    for signal, phrases in signal_patterns.items():
        if any(phrase in text for phrase in phrases):
            signals.append(signal)

    return tuple(signals)


def parse_request(request: Any) -> ParsedRequest:
    """
    Normalize a MarketingRequest without inventing missing information.

    Structured request fields remain authoritative. Natural-language
    signals are descriptive only and never override hard constraints.
    """

    case_id = str(_get(request, "case_id", "") or "")
    campaign_id = str(_get(request, "campaign_id", "") or "")
    question = str(_get(request, "question", "") or "").strip()

    as_of = _parse_date(_get(request, "as_of"))
    deadline = _parse_date(_get(request, "decision_deadline"))
    budget = _parse_decimal(_get(request, "budget_usd"))

    objective_value = _get(request, "objective")
    objective = (
        str(objective_value).strip()
        if objective_value not in (None, "")
        else None
    )

    success_event_value = _get(request, "success_event")
    success_event = (
        str(success_event_value).strip()
        if success_event_value not in (None, "")
        else None
    )

    secondary_metric_value = _get(request, "secondary_metric")
    secondary_metric = (
        str(secondary_metric_value).strip()
        if secondary_metric_value not in (None, "")
        else None
    )

    operator_value = _get(request, "secondary_operator")
    operator = (
        str(operator_value).strip()
        if operator_value not in (None, "")
        else None
    )

    secondary_limit = _parse_decimal(
        _get(request, "secondary_limit_pct")
    )

    ambiguities: list[str] = []

    if not case_id:
        ambiguities.append("missing_case_id")

    if not campaign_id:
        ambiguities.append("missing_campaign_id")

    if not question:
        ambiguities.append("missing_question")

    if as_of is None:
        ambiguities.append("missing_or_invalid_as_of_date")

    if deadline is None:
        ambiguities.append("missing_or_invalid_decision_deadline")
    elif as_of is not None and deadline < as_of:
        ambiguities.append("decision_deadline_before_as_of")

    if budget is None:
        ambiguities.append("missing_or_invalid_budget")
    elif budget < 0:
        ambiguities.append("negative_budget")

    if objective is None:
        ambiguities.append("missing_objective")
    elif objective not in VALID_OBJECTIVES:
        ambiguities.append("unsupported_objective")

    if success_event is None:
        ambiguities.append("missing_success_event")

    if secondary_metric is not None:
        if operator not in VALID_OPERATORS:
            ambiguities.append("missing_or_invalid_secondary_operator")

        if secondary_limit is None:
            ambiguities.append("missing_or_invalid_secondary_limit")
    elif operator is not None or secondary_limit is not None:
        ambiguities.append("incomplete_secondary_constraint")

    if secondary_limit is not None and secondary_limit < 0:
        ambiguities.append("negative_secondary_limit")

    return ParsedRequest(
        case_id=case_id,
        campaign_id=campaign_id,
        question=question,
        as_of=as_of,
        decision_deadline=deadline,
        budget_usd=budget,
        objective=objective,
        success_event=success_event,
        secondary_metric=secondary_metric,
        secondary_operator=operator,
        secondary_limit_pct=secondary_limit,
        requested_entities=_extract_entities(question),
        intent_signals=_extract_intent_signals(question),
        ambiguities=tuple(ambiguities),
    )


class RequestParser:
    """Small service wrapper for request parsing."""

    def parse(self, request: Any) -> ParsedRequest:
        return parse_request(request)
