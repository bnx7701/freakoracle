
"""FREAKORACLE data repository: case-level evidence retrieval."""

from dataclasses import dataclass

from .database import SQLiteRepository


@dataclass(frozen=True)
class CaseEvidence:
    case_id: str
    campaign_id: str
    scopes: list
    ads: list
    deliveries: list
    outcomes: list
    secondary_reports: list
    ad_limits: list
    ab_tests: list
    video_metrics: list


class MarketingRepository:
    """Retrieves related campaign evidence without modifying source databases."""

    def __init__(self, database=None):
        self.database = database or SQLiteRepository()
        self._cache = {}

    def _table(self, database_name, table_name):
        key = (database_name, table_name)

        if key not in self._cache:
            query = f'SELECT * FROM "{table_name}"'
            self._cache[key] = self.database.fetch_all(
                database_name,
                query,
            )

        return self._cache[key]

    @staticmethod
    def _matching(rows, **conditions):
        return [
            row for row in rows
            if all(
                row.get(key) == value
                for key, value in conditions.items()
            )
        ]

    @staticmethod
    def _values(rows, column):
        return {
            row[column]
            for row in rows
            if row.get(column) is not None
        }

    def get_campaign_ads(self, campaign_id):
        return self._matching(
            self._table("ads", "ads"),
            campaign_id=campaign_id,
        )

    def get_case_scopes(self, case_id):
        return self._matching(
            self._table("case_scopes", "case_scopes"),
            case_id=case_id,
        )

    def get_case_evidence(self, case_id, campaign_id):
        scopes = self.get_case_scopes(case_id)
        ads = self.get_campaign_ads(campaign_id)

        scope_ids = self._values(scopes, "scope_id")
        ad_ids = self._values(ads, "ad_id")

        all_deliveries = self._table(
            "delivery_report", "delivery_report"
        )
        deliveries = [
            row for row in all_deliveries
            if row.get("scope_id") in scope_ids
            and row.get("ad_id") in ad_ids
        ]

        delivery_ids = self._values(deliveries, "delivery_id")

        outcomes = [
            row for row in self._table(
                "outcome_reports", "outcome_reports"
            )
            if row.get("delivery_id") in delivery_ids
        ]

        secondary = [
            row for row in self._table(
                "secondary_reports", "secondary_reports"
            )
            if row.get("delivery_id") in delivery_ids
        ]

        limits = [
            row for row in self._table("ad_limits", "ad_limits")
            if row.get("scope_id") in scope_ids
            and row.get("ad_id") in ad_ids
        ]

        ab_tests = [
            row for row in self._table("ab_tests", "ab_tests")
            if row.get("delivery_id") in delivery_ids
        ]

        video = [
            row for row in self._table(
                "video_segment_metrics", "video_segment_metrics"
            )
            if row.get("delivery_id") in delivery_ids
        ]

        return CaseEvidence(
            case_id=case_id,
            campaign_id=campaign_id,
            scopes=scopes,
            ads=ads,
            deliveries=deliveries,
            outcomes=outcomes,
            secondary_reports=secondary,
            ad_limits=limits,
            ab_tests=ab_tests,
            video_metrics=video,
        )

    def cache_stats(self):
        return {
            "cached_tables": len(self._cache),
            "tables": sorted(
                table for _, table in self._cache
            ),
        }
