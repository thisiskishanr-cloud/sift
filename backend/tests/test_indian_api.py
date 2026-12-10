"""API tests for Indian market mappings, provider health, and honest feed status."""

import sqlite3
from contextlib import contextmanager

from fastapi.testclient import TestClient

from app.api import routes
from app.core.config import Settings, get_settings
from app.database.connection import init_db
from app.main import create_app
from app.security import admin_write


def test_indian_instrument_mapping_is_searchable_and_unverified_by_default(client):
    payload = {
        "company_code": "RELIANCE",
        "exchange": "NSE",
        "symbol": "RELIANCE",
        "company_name": "Reliance Industries Limited",
        "sector": "Energy",
        "isin": "INE002A01018",
        "alpha_vantage_symbol": "RELIANCE.NSE",
        "mapping_source": "https://www.nseindia.com/market-data",
        "aliases": ["RIL"],
        "is_primary": True,
    }

    created = client.post("/api/market/instruments", json=payload)

    assert created.status_code == 201
    assert created.json()["mapping_verified"] is False
    assert created.json()["alpha_vantage_symbol_configured"] is True
    assert "not been independently verified" in created.json()["message"]

    search = client.get("/api/stocks/search", params={"search": "Reliance"})
    assert search.status_code == 200
    assert len(search.json()["instruments"]) == 1
    assert search.json()["instruments"][0]["symbol"] == "RELIANCE"
    assert search.json()["instruments"][0]["currency"] == "INR"
    company_search = client.get("/api/companies", params={"search": "Reliance Industries"})
    assert [company["company_id"] for company in company_search.json()["companies"]] == [
        created.json()["company_id"]
    ]
    detail = client.get(f"/api/companies/{created.json()['company_id']}")
    assert detail.status_code == 200
    assert detail.json()["market_instruments"][0]["symbol"] == "RELIANCE"
    assert detail.json()["market_instruments"][0]["latest_close"] is None


def test_instrument_mapping_rejects_non_exchange_source_urls(client):
    response = client.post(
        "/api/market/instruments",
        json={
            "company_code": "EXAMPLE",
            "exchange": "NSE",
            "symbol": "EXAMPLE",
            "company_name": "Example Industries",
            "mapping_source": "https://example.com/security-master",
        },
    )

    assert response.status_code == 422


def test_provider_health_reports_disabled_official_feeds_and_missing_credentials(client):
    response = client.get("/api/providers/health")

    assert response.status_code == 200
    providers = {item["provider_name"]: item for item in response.json()["providers"]}
    assert providers["nse_official"]["status"] == "license_required"
    assert providers["bse_official"]["status"] == "license_required"
    assert providers["alpha_vantage"]["status"] == "credentials_required"
    assert providers["gdelt"]["status"] == "not_tested"
    assert "api_key" not in str(response.json()).lower()


def test_agent_status_reports_all_existing_agents_without_secrets(client):
    response = client.get("/api/agents/status")

    assert response.status_code == 200
    status_data = response.json()
    assert {agent["agent_name"] for agent in status_data["agents"]} == {
        "quant",
        "fundamental",
        "sentiment",
        "integrity",
        "judge",
    }
    assert all(agent["mode"] == "deterministic" for agent in status_data["agents"])
    assert "api_key" not in str(status_data).lower()


def test_health_reports_readiness_provider_and_worker_status(client):
    health = client.get("/api/health")
    liveness = client.get("/api/health/live")
    readiness = client.get("/api/health/ready")

    assert health.status_code == 200
    health_data = health.json()
    assert health_data["backend_status"] == "running"
    assert health_data["database_status"] == "connected"
    assert health_data["gemini_status"] == "not_selected"
    assert {item["provider_name"] for item in health_data["market_providers"]} == {
        "alpha_vantage",
        "bse_official",
        "nse_official",
    }
    assert [item["provider_name"] for item in health_data["news_providers"]] == ["gdelt"]
    assert health_data["background_worker"]["durable"] is False
    assert health_data["application_version"] == "1.0.0"
    assert liveness.json()["status"] == "ok"
    assert readiness.json()["status"] == "ready"


def test_rate_limited_response_retains_cors_headers(tmp_path, monkeypatch):
    database_file = tmp_path / "cors_rate_limit.db"
    origin = "https://frontend.example"
    monkeypatch.setenv("SIFT_DATABASE_URL", f"sqlite:///{database_file.as_posix()}")
    monkeypatch.setenv("SIFT_CORS_ORIGINS", origin)
    monkeypatch.setenv("SIFT_RATE_LIMIT_PER_MINUTE", "10")
    get_settings.cache_clear()
    init_db(database_file)

    with TestClient(create_app()) as test_client:
        first_responses = [
            test_client.get("/api/health/live", headers={"Origin": origin})
            for _ in range(10)
        ]
        limited = test_client.get("/api/market/overview", headers={"Origin": origin})

    get_settings.cache_clear()
    assert all(response.status_code == 200 for response in first_responses)
    assert limited.status_code == 429
    assert limited.headers["access-control-allow-origin"] == origin


def test_liveness_remains_available_when_database_is_down(client, monkeypatch):
    @contextmanager
    def unavailable_database():
        raise sqlite3.OperationalError("database unavailable")
        yield

    monkeypatch.setattr(routes, "db_session", unavailable_database)

    liveness = client.get("/api/health/live")
    readiness = client.get("/api/health/ready")
    health = client.get("/api/health")

    assert liveness.status_code == 200
    assert liveness.json()["status"] == "ok"
    assert readiness.status_code == 503
    assert readiness.json()["status"] == "not_ready"
    assert health.status_code == 503
    assert health.json()["database_connected"] is False


def test_market_sync_does_not_claim_live_data_without_credentials(client):
    created = client.post(
        "/api/market/instruments",
        json={
            "company_code": "RELIANCE",
            "exchange": "NSE",
            "symbol": "RELIANCE",
            "company_name": "Reliance Industries Limited",
            "mapping_source": "https://www.nseindia.com/market-data",
            "alpha_vantage_symbol": "RELIANCE.NSE",
        },
    )
    instrument_id = created.json()["instrument_id"]

    response = client.post(f"/api/market/instruments/{instrument_id}/sync")

    assert response.status_code == 503
    assert "API key is not configured" in response.json()["detail"]


def test_mapping_verification_requires_operator_attestation(client):
    created = client.post(
        "/api/market/instruments",
        json={
            "company_code": "VERIFY",
            "exchange": "NSE",
            "symbol": "VERIFY",
            "company_name": "Verify Example Limited",
            "mapping_source": "https://www.nseindia.com/market-data",
        },
    )
    instrument_id = created.json()["instrument_id"]

    verified = client.post(
        f"/api/market/instruments/{instrument_id}/verify",
        json={
            "verification_source": "https://www.nseindia.com/market-data",
            "verification_note": "Operator independently checked this symbol mapping.",
        },
    )

    assert verified.status_code == 200
    assert verified.json()["mapping_verified"] is True
    assert "did not independently verify" in verified.json()["message"]
    assert client.get(f"/api/market/instruments/{instrument_id}").json()["instrument"][
        "mapping_verified"
    ] == 1


def test_model_forecast_api_returns_empty_until_a_model_has_sufficient_data(client):
    response = client.get("/api/model-forecasts")

    assert response.status_code == 200
    assert response.json() == {"forecasts": []}


def test_exchange_calendar_import_is_operator_attested_and_drives_session_status(client):
    imported = client.post(
        "/api/market/calendars/import",
        json={
            "exchange": "NSE",
            "calendar_year": 2026,
            "source_url": "https://www.nseindia.com/resources/exchange-communication-holidays",
            "verification_note": (
                "Operator checked the complete annual NSE holiday list against this official page."
            ),
            "holidays": [
                {"holiday_date": "2026-12-25", "holiday_name": "Christmas"},
            ],
        },
    )
    overview = client.get("/api/market/overview")

    assert imported.status_code == 200
    assert imported.json()["calendar_verified"] is True
    assert "did not independently verify" in imported.json()["message"]
    sessions = {session["exchange"]: session for session in overview.json()["market_sessions"]}
    assert sessions["NSE"]["calendar_verified"] is True
    assert sessions["NSE"]["calendar_year"] == 2026
    assert sessions["NSE"]["calendar_source"].startswith("https://www.nseindia.com/")
    assert sessions["BSE"]["calendar_verified"] is False


def test_exchange_calendar_rejects_dates_outside_selected_year(client):
    response = client.post(
        "/api/market/calendars/import",
        json={
            "exchange": "BSE",
            "calendar_year": 2026,
            "source_url": "https://www.bseindia.com/static/markets/holidays",
            "verification_note": (
                "Operator checked the complete annual BSE holiday list against this official page."
            ),
            "holidays": [
                {"holiday_date": "2027-01-01", "holiday_name": "New Year"},
            ],
        },
    )

    assert response.status_code == 422


def test_production_provider_writes_require_admin_key(client, monkeypatch):
    monkeypatch.setattr(
        admin_write,
        "get_settings",
        lambda: Settings(env="production", admin_api_key="admin-test-key"),
    )
    payload = {
        "company_code": "SECURE",
        "exchange": "NSE",
        "symbol": "SECURE",
        "company_name": "Secure Example Limited",
        "mapping_source": "https://www.nseindia.com/market-data",
    }

    unauthorized = client.post("/api/market/instruments", json=payload)
    wrong_key = client.post(
        "/api/market/instruments",
        json=payload,
        headers={"X-API-Key": "wrong-key"},
    )
    authorized = client.post(
        "/api/market/instruments",
        json=payload,
        headers={"X-API-Key": "admin-test-key"},
    )

    assert unauthorized.status_code == 401
    assert wrong_key.status_code == 401
    assert authorized.status_code == 201


def test_production_provider_writes_fail_closed_without_admin_key(client, monkeypatch):
    monkeypatch.setattr(
        admin_write,
        "get_settings",
        lambda: Settings(env="production", admin_api_key=""),
    )

    response = client.post(
        "/api/market/instruments",
        json={
            "company_code": "NOKEY",
            "exchange": "NSE",
            "symbol": "NOKEY",
            "company_name": "No Key Example Limited",
            "mapping_source": "https://www.nseindia.com/market-data",
        },
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Administrative API access is not configured."


def test_production_legacy_writes_require_admin_key(client, monkeypatch):
    monkeypatch.setattr(
        admin_write,
        "get_settings",
        lambda: Settings(env="production", admin_api_key="admin-test-key"),
    )

    research = client.post(
        "/api/research/jobs",
        json={"company_id": "UNKNOWN", "horizon_days": 30, "force_rerun": False},
    )
    portfolio = client.post(
        "/api/portfolio/configure",
        json={
            "name": "Test Desk",
            "initial_capital": 100000.0,
            "max_position_weight": 0.25,
            "max_sector_weight": 0.4,
            "max_drawdown_pct": 0.15,
        },
    )

    assert research.status_code == 401
    assert portfolio.status_code == 401
