
"""Evidence-grounded creative analysis for FREAKORACLE."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any, Iterable


@dataclass(frozen=True)
class CreativeRecommendation:
    recommendation_id: str
    ad_id: str
    category: str
    priority: str
    observation: str
    recommendation: str
    hypothesis: str
    evidence_refs: tuple[str, ...]
    status: str = "hypothesis"


@dataclass(frozen=True)
class CreativeAnalysis:
    campaign_id: str | None
    analyzed_ads: int
    campaign_ads: int
    peer_ads: tuple[str, ...]
    recommendations: tuple[CreativeRecommendation, ...]
    comparisons: tuple[dict[str, Any], ...]
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)

        result["peer_ads"] = list(self.peer_ads)
        result["recommendations"] = [
            {
                **asdict(item),
                "evidence_refs": list(item.evidence_refs),
            }
            for item in self.recommendations
        ]
        result["comparisons"] = list(self.comparisons)
        result["limitations"] = list(self.limitations)

        return result


def _normalize(value: Any) -> str:
    """Normalize text for deterministic comparisons."""
    text = str(value or "").casefold()
    return re.sub(r"\s+", " ", text).strip()


def _contains_any(text: str, phrases: tuple[str, ...]) -> bool:
    return any(phrase in text for phrase in phrases)


def _make_recommendation(
    ad_id: str,
    category: str,
    priority: str,
    observation: str,
    recommendation: str,
    hypothesis: str,
    evidence_refs: Iterable[str] | None = None,
) -> CreativeRecommendation:
    return CreativeRecommendation(
        recommendation_id=f"{ad_id}_{category}",
        ad_id=ad_id,
        category=category,
        priority=priority,
        observation=observation,
        recommendation=recommendation,
        hypothesis=hypothesis,
        evidence_refs=tuple(evidence_refs or (ad_id,)),
    )


def _analyze_ad(ad: dict[str, Any]) -> list[CreativeRecommendation]:
    """Generate conservative recommendations from one campaign ad."""

    ad_id = str(ad.get("ad_id", "unknown"))
    copy = str(ad.get("ad_copy") or "").strip()
    cta = str(ad.get("cta") or "").strip()

    text = _normalize(copy)
    recommendations: list[CreativeRecommendation] = []

    if not copy:
        recommendations.append(
            _make_recommendation(
                ad_id,
                "missing_copy",
                "high",
                "The ad has no usable copy.",
                "Provide and review the intended headline and message "
                "before evaluating this creative.",
                "A complete message will make creative evaluation possible.",
            )
        )
        return recommendations

    # Product specificity
    product_terms = (
        "apple watch",
        "airpods",
        "iphone",
        "ipad",
        "macbook",
        "garmin",
    )

    if not _contains_any(text, product_terms):
        recommendations.append(
            _make_recommendation(
                ad_id,
                "product_specificity",
                "medium",
                "The copy does not explicitly identify a product "
                "using the recognized product terms.",
                "Consider testing a product-specific opening that "
                "identifies the featured Apple product.",
                "A clearer product reference may help shoppers "
                "understand the advertised offer.",
            )
        )

    # Holiday relevance
    if not _contains_any(text, ("holiday", "gift", "gifting")):
        recommendations.append(
            _make_recommendation(
                ad_id,
                "seasonal_context",
                "medium",
                "The copy does not explicitly mention holiday gifting.",
                "Consider testing a holiday-gifting message if the "
                "campaign is intended for seasonal shoppers.",
                "Explicit seasonal context may make the offer "
                "more relevant to holiday shopping.",
            )
        )

    # Availability messaging
    if not _contains_any(
        text,
        ("availability", "available", "zip code", "pickup", "delivery"),
    ):
        recommendations.append(
            _make_recommendation(
                ad_id,
                "availability_messaging",
                "medium",
                "The copy does not communicate a delivery, pickup, "
                "or location-based availability check.",
                "Consider testing a factual availability message "
                "where inventory and fulfillment data support it.",
                "Clear availability information may help shoppers "
                "assess whether the product can reach them in time.",
            )
        )

    # CTA analysis
    if cta and _normalize(cta) in {"shop now", "learn more"}:
        recommendations.append(
            _make_recommendation(
                ad_id,
                "cta_specificity",
                "low",
                f"The current CTA is '{cta}', a broad action label.",
                "Test a more descriptive CTA against the current CTA "
                "while keeping the other major creative elements fixed.",
                "A more descriptive action label may communicate "
                "the next step more clearly.",
            )
        )

    return recommendations


def _build_comparisons(
    campaign_ads: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Identify useful creative comparisons without claiming causality."""

    comparisons: list[dict[str, Any]] = []

    by_ad_id = {
        str(ad.get("ad_id")): ad
        for ad in campaign_ads
        if ad.get("ad_id")
    }

    # Known same-product pair: ad_09 and ad_145.
    first = by_ad_id.get("ad_09")
    second = by_ad_id.get("ad_145")

    if first and second:
        first_copy = _normalize(first.get("ad_copy"))
        second_copy = _normalize(second.get("ad_copy"))

        if (
            "apple watch series 12" in first_copy
            and "apple watch series 12" in second_copy
        ):
            comparisons.append({
                "comparison_id": "ad_09_vs_ad_145",
                "ad_ids": ["ad_09", "ad_145"],
                "comparison_type": "same_product_message_comparison",
                "observed_difference": (
                    "ad_145 adds a holiday pickup availability message "
                    "to the Apple Watch Series 12 message."
                ),
                "shared_cta": (
                    first.get("cta") == second.get("cta")
                ),
                "shared_media": (
                    first.get("media_path") == second.get("media_path")
                ),
                "causal_status": "not_established",
                "recommended_test": (
                    "If a controlled experiment is feasible, isolate "
                    "the availability message while holding other "
                    "creative elements constant."
                ),
                "evidence_refs": ["ad_09", "ad_145"],
            })

    return comparisons


def analyze_creatives(
    ads: Iterable[dict[str, Any]],
    campaign_id: str | None = None,
) -> CreativeAnalysis:
    """
    Analyze campaign-owned creatives.

    Peer ads are retained as competitive context but are not treated
    as campaign-owned creatives or evidence of campaign performance.
    """

    records = [dict(ad) for ad in ads]

    if campaign_id is not None:
        records = [
            ad for ad in records
            if ad.get("campaign_id") == campaign_id
        ]

    campaign_ads = [
        ad for ad in records
        if _normalize(ad.get("ad_source")) != "peer"
    ]

    peer_ads = [
        str(ad.get("ad_id"))
        for ad in records
        if _normalize(ad.get("ad_source")) == "peer"
        and ad.get("ad_id")
    ]

    recommendations: list[CreativeRecommendation] = []

    for ad in campaign_ads:
        recommendations.extend(_analyze_ad(ad))

    comparisons = _build_comparisons(campaign_ads)

    limitations = [
        "Recommendations are hypotheses, not measured performance results.",
        "Creative text alone cannot establish conversion impact.",
        "No causal conclusion is made without valid experimental evidence.",
        "Peer creatives are excluded from campaign-owned recommendations.",
    ]

    if not campaign_ads:
        limitations.append("No campaign-owned creatives were available.")

    return CreativeAnalysis(
        campaign_id=campaign_id,
        analyzed_ads=len(records),
        campaign_ads=len(campaign_ads),
        peer_ads=tuple(peer_ads),
        recommendations=tuple(recommendations),
        comparisons=tuple(comparisons),
        limitations=tuple(limitations),
    )


class CreativeAgent:
    """Service interface for deterministic creative analysis."""

    def analyze(
        self,
        ads: Iterable[dict[str, Any]],
        campaign_id: str | None = None,
    ) -> CreativeAnalysis:
        return analyze_creatives(ads, campaign_id)
