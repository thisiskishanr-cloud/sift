"""Compatibility checks for additive Indian market database migrations."""

from app.database.connection import get_connection, init_db
from app.database.schema import SCHEMA_SQL


def test_india_migration_preserves_existing_sift_records(tmp_path):
    database_path = tmp_path / "existing_sift.db"
    conn = get_connection(database_path)
    conn.executescript(SCHEMA_SQL)
    conn.execute(
        "INSERT INTO companies (company_id, code) VALUES (?, ?)",
        ("existing-company", "EXISTING"),
    )
    conn.commit()
    conn.close()

    init_db(database_path)
    init_db(database_path)

    conn = get_connection(database_path)
    try:
        assert conn.execute(
            "SELECT code FROM companies WHERE company_id = ?",
            ("existing-company",),
        ).fetchone()["code"] == "EXISTING"
        assert [
            row["version"]
            for row in conn.execute(
                "SELECT version FROM schema_migrations ORDER BY version"
            ).fetchall()
        ] == [1, 2]
        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        assert {
            "market_instruments",
            "market_bars",
            "news_articles",
            "provider_health",
            "provider_sync_state",
            "provider_request_events",
            "ai_usage",
            "research_jobs",
            "exchange_holidays",
            "exchange_calendar_imports",
            "model_forecasts",
            "model_forecast_outcomes",
        } <= tables
    finally:
        conn.close()
