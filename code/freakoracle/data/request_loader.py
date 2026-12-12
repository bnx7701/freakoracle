"""Load and validate FREAKORACLE requests and campaign briefs."""

import csv
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path


REQUEST_COLUMNS = (
    "case_id", "campaign_id", "question", "as_of",
    "decision_deadline", "budget_usd", "objective",
    "success_event", "outcome_value_usd", "incentive_cost_usd",
    "secondary_metric", "secondary_operator", "secondary_limit_pct",
)


def optional_decimal(value):
    if value is None or not value.strip():
        return None
    try:
        return Decimal(value.strip())
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal: {value!r}") from exc


@dataclass(frozen=True)
class MarketingRequest:
    case_id: str
    campaign_id: str
    question: str
    as_of: date
    decision_deadline: date
    budget_usd: Decimal
    objective: str
    success_event: str
    outcome_value_usd: Decimal | None
    incentive_cost_usd: Decimal | None
    secondary_metric: str
    secondary_operator: str
    secondary_limit_pct: Decimal | None


@dataclass(frozen=True)
class CampaignBrief:
    campaign_id: str
    title: str
    content: str
    path: Path


class RequestLoader:

    def __init__(self, dataset_dir=None):
        self.dataset_dir = (
            Path(dataset_dir).resolve()
            if dataset_dir is not None
            else Path(__file__).resolve().parents[3] / "dataset"
        )

        if not self.dataset_dir.is_dir():
            raise FileNotFoundError(self.dataset_dir)

    def load_requests(self, filename="marketing_requests.csv"):
        path = self.dataset_dir / filename
        requests = []
        seen_ids = set()

        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)

            if tuple(reader.fieldnames or ()) != REQUEST_COLUMNS:
                raise ValueError(f"Unexpected CSV header: {reader.fieldnames}")

            for line_number, row in enumerate(reader, start=2):
                case_id = (row.get("case_id") or "").strip()

                if not case_id:
                    raise ValueError(f"Missing case_id on line {line_number}")
                if case_id in seen_ids:
                    raise ValueError(f"Duplicate case_id: {case_id}")

                seen_ids.add(case_id)

                try:
                    request = MarketingRequest(
                        case_id=case_id,
                        campaign_id=row["campaign_id"].strip(),
                        question=row["question"],
                        as_of=date.fromisoformat(row["as_of"]),
                        decision_deadline=date.fromisoformat(row["decision_deadline"]),
                        budget_usd=Decimal(row["budget_usd"]),
                        objective=row["objective"].strip(),
                        success_event=row["success_event"].strip(),
                        outcome_value_usd=optional_decimal(row["outcome_value_usd"]),
                        incentive_cost_usd=optional_decimal(row["incentive_cost_usd"]),
                        secondary_metric=row["secondary_metric"].strip(),
                        secondary_operator=row["secondary_operator"].strip(),
                        secondary_limit_pct=optional_decimal(row["secondary_limit_pct"]),
                    )
                except (ValueError, InvalidOperation, KeyError) as exc:
                    raise ValueError(
                        f"Invalid request on line {line_number}: {exc}"
                    ) from exc

                if request.budget_usd < 0:
                    raise ValueError(f"Negative budget: {case_id}")
                if request.decision_deadline < request.as_of:
                    raise ValueError(f"Deadline precedes cutoff: {case_id}")

                requests.append(request)

        return requests

    def load_campaign_briefs(self):
        directory = self.dataset_dir / "campaign_briefs"
        briefs = {}

        for path in sorted(directory.glob("*.md")):
            content = path.read_text(encoding="utf-8")
            match = re.search(
                r"Campaign ID\*\*\s*`\s*(campaign_\d+)\s*`",
                content,
                flags=re.IGNORECASE,
            )

            if not match:
                raise ValueError(f"Campaign ID missing in {path.name}")

            campaign_id = match.group(1)

            if campaign_id in briefs:
                raise ValueError(f"Duplicate campaign brief: {campaign_id}")

            briefs[campaign_id] = CampaignBrief(
                campaign_id=campaign_id,
                title=content.splitlines()[0].lstrip("#").strip(),
                content=content,
                path=path,
            )

        return briefs

    def load_all(self, filename="marketing_requests.csv"):
        requests = self.load_requests(filename)
        briefs = self.load_campaign_briefs()

        missing = sorted({
            request.campaign_id
            for request in requests
            if request.campaign_id not in briefs
        })

        if missing:
            raise ValueError(f"Missing campaign briefs: {missing}")

        return requests, briefs
