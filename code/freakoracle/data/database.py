
from contextlib import closing
from pathlib import Path
import sqlite3
from typing import Any


class SQLiteRepository:
    """Read-only access layer for FREAKORACLE's SQLite evidence databases."""

    DATABASES = {
        "ab_tests": "ab_tests.sqlite",
        "ad_limits": "ad_limits.sqlite",
        "ads": "ads.sqlite",
        "case_scopes": "case_scopes.sqlite",
        "delivery_report": "delivery_report.sqlite",
        "outcome_reports": "outcome_reports.sqlite",
        "secondary_reports": "secondary_reports.sqlite",
        "video_segment_metrics": "video_segment_metrics.sqlite",
    }

    def __init__(self, dataset_dir: str | Path | None = None):
        if dataset_dir is None:
            dataset_dir = Path(__file__).resolve().parents[3] / "dataset"

        self.dataset_dir = Path(dataset_dir).resolve()

    def _database_path(self, database: str) -> Path:
        if database not in self.DATABASES:
            raise ValueError(f"Unknown database: {database}")

        path = self.dataset_dir / self.DATABASES[database]

        if not path.is_file():
            raise FileNotFoundError(f"Database not found: {path}")

        return path

    def _connect(self, database: str) -> sqlite3.Connection:
        path = self._database_path(database)
        uri = path.as_uri() + "?mode=ro"

        connection = sqlite3.connect(
            uri,
            uri=True,
            timeout=10,
        )

        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA query_only = ON")
            return connection
        except Exception:
            connection.close()
            raise

    def fetch_all(
        self,
        database: str,
        query: str,
        parameters: tuple[Any, ...] = (),
    ) -> list[dict[str, Any]]:
        with closing(self._connect(database)) as connection:
            cursor = connection.execute(query, parameters)
            return [dict(row) for row in cursor.fetchall()]

    def fetch_one(
        self,
        database: str,
        query: str,
        parameters: tuple[Any, ...] = (),
    ) -> dict[str, Any] | None:
        with closing(self._connect(database)) as connection:
            cursor = connection.execute(query, parameters)
            row = cursor.fetchone()
            return dict(row) if row is not None else None

    def count(self, database: str, table: str) -> int:
        allowed_tables = {
            "ab_tests": {"ab_tests"},
            "ad_limits": {"ad_limits"},
            "ads": {"ads"},
            "case_scopes": {"case_scopes"},
            "delivery_report": {"delivery_report"},
            "outcome_reports": {"outcome_reports"},
            "secondary_reports": {"secondary_reports"},
            "video_segment_metrics": {"video_segment_metrics"},
        }

        if table not in allowed_tables.get(database, set()):
            raise ValueError(
                f"Table '{table}' is not allowed for database '{database}'"
            )

        query = f'SELECT COUNT(*) AS total FROM "{table}"'

        result = self.fetch_one(database, query)
        return int(result["total"]) if result else 0

    def verify_databases(self) -> dict[str, Any]:
        results = {}

        for database, filename in self.DATABASES.items():
            path = self.dataset_dir / filename

            if not path.is_file():
                results[database] = {
                    "exists": False,
                    "valid": False,
                    "error": "Database file not found",
                }
                continue

            try:
                with closing(self._connect(database)) as connection:
                    integrity = connection.execute(
                        "PRAGMA integrity_check"
                    ).fetchone()[0]

                    tables = connection.execute(
                        """
                        SELECT name
                        FROM sqlite_master
                        WHERE type = 'table'
                        ORDER BY name
                        """
                    ).fetchall()

                results[database] = {
                    "exists": True,
                    "valid": integrity == "ok",
                    "integrity": integrity,
                    "tables": [row["name"] for row in tables],
                }

            except sqlite3.Error as exc:
                results[database] = {
                    "exists": True,
                    "valid": False,
                    "error": str(exc),
                }

        return results
