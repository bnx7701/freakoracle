"""FREAKORACLE campaign performance metrics."""

from collections import defaultdict
from decimal import Decimal, InvalidOperation


def _decimal(value):
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _sum_known(rows, field):
    values = [_decimal(row.get(field)) for row in rows]
    known = [value for value in values if value is not None]
    return {
        "value": sum(known, Decimal("0")) if known else None,
        "known_records": len(known),
        "unknown_records": len(values) - len(known),
    }


def calculate_delivery_metrics(deliveries):
    impressions = _sum_known(deliveries, "impressions")
    clicks = _sum_known(deliveries, "clicks")
    spend = _sum_known(deliveries, "spend_usd")
    interactions = _sum_known(deliveries, "interactions")

    ctr = None
    if impressions["value"] is not None and clicks["value"] is not None:
        if impressions["value"] > 0:
            ctr = clicks["value"] / impressions["value"]

    cpc = None
    if spend["value"] is not None and clicks["value"] is not None:
        if clicks["value"] > 0:
            cpc = spend["value"] / clicks["value"]

    return {
        "delivery_records": len(deliveries),
        "impressions": impressions,
        "clicks": clicks,
        "spend_usd": spend,
        "interactions": interactions,
        "click_through_rate": ctr,
        "cost_per_click_usd": cpc,
    }


def calculate_outcome_metrics(outcomes, success_event):
    matching = [
        row for row in outcomes
        if row.get("event") == success_event
    ]

    groups = defaultdict(list)
    for row in matching:
        groups[row.get("stage") or "unspecified"].append(row)

    stage_metrics = {}

    for stage, rows in sorted(groups.items()):
        stage_metrics[stage] = {
            "report_records": len(rows),
            "count": _sum_known(rows, "count"),
            "report_ids": [
                row.get("report_id") for row in rows
            ],
            "settlement_dates": [
                row.get("settles_on") for row in rows
            ],
        }

    return {
        "success_event": success_event,
        "matching_reports": len(matching),
        "unmatched_reports": len(outcomes) - len(matching),
        "stages": stage_metrics,
    }


def calculate_case_metrics(evidence, success_event):
    return {
        "delivery": calculate_delivery_metrics(evidence.deliveries),
        "outcomes": calculate_outcome_metrics(
            evidence.outcomes, success_event
        ),
    }
