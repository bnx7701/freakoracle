
import sqlite3

import pytest

from freakoracle.data.database import SQLiteRepository


def test_all_databases_exist_and_pass_integrity_check():
    repository = SQLiteRepository()
    results = repository.verify_databases()

    assert len(results) == 8

    for result in results.values():
        assert result["exists"] is True
        assert result["valid"] is True
        assert result["integrity"] == "ok"


def test_fetch_all_returns_dictionary_rows():
    repository = SQLiteRepository()

    rows = repository.fetch_all(
        "ads",
        "SELECT ad_id, campaign_id FROM ads LIMIT 5",
    )

    assert isinstance(rows, list)

    for row in rows:
        assert isinstance(row, dict)
        assert "ad_id" in row
        assert "campaign_id" in row


def test_fetch_one_returns_one_record():
    repository = SQLiteRepository()

    row = repository.fetch_one(
        "ads",
        "SELECT ad_id FROM ads LIMIT 1",
    )

    assert row is not None
    assert "ad_id" in row


def test_fetch_one_returns_none_when_no_record_matches():
    repository = SQLiteRepository()

    row = repository.fetch_one(
        "ads",
        "SELECT ad_id FROM ads WHERE ad_id = ?",
        ("nonexistent_ad",),
    )

    assert row is None


def test_count_matches_database_records():
    repository = SQLiteRepository()

    total = repository.count("ads", "ads")
    rows = repository.fetch_all("ads", "SELECT ad_id FROM ads")

    assert total == len(rows)
    assert total > 0


def test_unknown_database_is_rejected():
    repository = SQLiteRepository()

    with pytest.raises(ValueError):
        repository.fetch_all("unknown", "SELECT 1")


def test_unapproved_table_is_rejected():
    repository = SQLiteRepository()

    with pytest.raises(ValueError):
        repository.count("ads", "sqlite_master")


def test_database_is_read_only():
    repository = SQLiteRepository()

    with pytest.raises(sqlite3.OperationalError):
        repository.fetch_all(
            "ads",
            "CREATE TABLE unauthorized_table (id INTEGER)",
        )
