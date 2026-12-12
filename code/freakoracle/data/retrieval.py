
"""FREAKORACLE case-level evidence retrieval service.

Connects request loading, campaign evidence retrieval, and
temporal filtering while preserving excluded evidence records.
"""

from dataclasses import dataclass
from typing import Any

from freakoracle.data.repository import (
    CaseEvidence,
    MarketingRepository,
)
from freakoracle.data.request_loader import (
    CampaignBrief,
    MarketingRequest,
    RequestLoader,
)
from freakoracle.evidence.temporal import (
    TemporalResult,
    filter_evidence_by_cutoff,
)


@dataclass(frozen=True)
class CaseRetrievalResult:
    """Complete retrieval result for one marketing request."""

    request: MarketingRequest
    campaign_brief: CampaignBrief
    evidence: CaseEvidence
    temporal_evidence: dict[str, TemporalResult]
    status: str
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible retrieval summary."""

        temporal_summary = {}

        for name, result in self.temporal_evidence.items():
            temporal_summary[name] = {
                "eligible_count": len(result.eligible),
                "after_cutoff_count": len(result.after_cutoff),
                "missing_date_count": len(result.missing_date),
                "invalid_date_count": len(result.invalid_date),
            }

        return {
            "case_id": self.request.case_id,
            "campaign_id": self.request.campaign_id,
            "as_of": self.request.as_of.isoformat(),
            "decision_deadline": (
                self.request.decision_deadline.isoformat()
            ),
            "status": self.status,
            "evidence_counts": {
                "scopes": len(self.evidence.scopes),
                "ads": len(self.evidence.ads),
                "deliveries": len(self.evidence.deliveries),
                "outcomes": len(self.evidence.outcomes),
                "secondary_reports": len(
                    self.evidence.secondary_reports
                ),
                "ad_limits": len(self.evidence.ad_limits),
                "ab_tests": len(self.evidence.ab_tests),
                "video_metrics": len(self.evidence.video_metrics),
            },
            "temporal_summary": temporal_summary,
            "warnings": list(self.warnings),
        }


class CaseRetrievalService:
    """Retrieves and temporally filters evidence for marketing cases."""

    def __init__(
        self,
        request_loader=None,
        repository=None,
    ):
        self.request_loader = request_loader or RequestLoader()
        self.repository = repository or MarketingRepository()

    def retrieve_case(
        self,
        request: MarketingRequest,
        *,
        campaign_briefs=None,
    ) -> CaseRetrievalResult:
        """Retrieve all available evidence for one request."""

        if not isinstance(request, MarketingRequest):
            raise TypeError(
                "request must be a MarketingRequest instance."
            )

        if campaign_briefs is None:
            campaign_briefs = (
                self.request_loader.load_campaign_briefs()
            )

        brief = campaign_briefs.get(request.campaign_id)

        if brief is None:
            raise ValueError(
                f"Campaign brief not found: {request.campaign_id}"
            )

        evidence = self.repository.get_case_evidence(
            case_id=request.case_id,
            campaign_id=request.campaign_id,
        )

        temporal_evidence = filter_evidence_by_cutoff(
            evidence,
            request.as_of,
        )

        warnings = []

        if not evidence.scopes:
            warnings.append(
                "No case-specific audience scopes were found."
            )

        if not evidence.ads:
            warnings.append(
                "No campaign advertisements were found."
            )

        if not evidence.deliveries:
            warnings.append(
                "No matching delivery records were found."
            )

        if not temporal_evidence["deliveries"].eligible:
            warnings.append(
                "No delivery records have a valid date on or "
                "before the request cutoff."
            )

        for name, result in temporal_evidence.items():
            if result.after_cutoff:
                warnings.append(
                    f"{name}: {len(result.after_cutoff)} record(s) "
                    "were reported after the request cutoff."
                )

            if result.missing_date:
                warnings.append(
                    f"{name}: {len(result.missing_date)} record(s) "
                    "have missing dates."
                )

            if result.invalid_date:
                warnings.append(
                    f"{name}: {len(result.invalid_date)} record(s) "
                    "have invalid dates."
                )

        status = (
            "retrieved"
            if evidence.scopes or evidence.ads or evidence.deliveries
            else "no_evidence"
        )

        return CaseRetrievalResult(
            request=request,
            campaign_brief=brief,
            evidence=evidence,
            temporal_evidence=temporal_evidence,
            status=status,
            warnings=tuple(warnings),
        )

    def retrieve_all(
        self,
        requests=None,
        *,
        campaign_briefs=None,
    ) -> list[CaseRetrievalResult]:
        """Retrieve evidence for every supplied or loaded request."""

        if requests is None or campaign_briefs is None:
            loaded_requests, loaded_briefs = (
                self.request_loader.load_all()
            )

            if requests is None:
                requests = loaded_requests

            if campaign_briefs is None:
                campaign_briefs = loaded_briefs

        results = []

        for request in requests:
            results.append(
                self.retrieve_case(
                    request,
                    campaign_briefs=campaign_briefs,
                )
            )

        return results
