"""Chronological logistic-regression forecast tests."""

from datetime import date, datetime, timedelta

import numpy as np
import pytest

from app.core.config import get_settings
from app.database.connection import db_session, init_db
from app.forecasting.model import (
    SUPPORTED_HORIZONS,
    forecast_instrument,
    get_model_forecast_evaluation,
    list_model_forecasts,
    resolve_model_forecast_outcome,
)


def _initialize_database(tmp_path, monkeypatch, *, mapping_verified=True, is_fixture=False):
    database_path = tmp_path / "model_forecast.db"
    monkeypatch.setenv("SIFT_DATABASE_URL", f"sqlite:///{database_path.as_posix()}")
    get_settings.cache_clear()
    init_db(database_path)
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO companies(company_id, code, sector, description)
            VALUES ('ril', 'RELIANCE', 'Energy', 'Reliance Industries Limited')
            """
        )
        conn.execute(
            """
            INSERT INTO market_instruments(
                instrument_id, company_id, exchange, symbol, company_name,
                mapping_source, mapping_verified, is_primary
            ) VALUES ('ril_nse', 'ril', 'NSE', 'RELIANCE', 'Reliance Industries Limited',
                      'https://www.nseindia.com/example', ?, 1)
            """,
            (1 if mapping_verified else 0,),
        )
        rng = np.random.default_rng(42)
        returns = rng.normal(loc=0.0002, scale=0.014, size=360)
        closes = 100.0 * np.cumprod(1.0 + returns)
        trade_day = date(2024, 1, 1)
        bars = []
        for index, close in enumerate(closes):
            while trade_day.weekday() >= 5:
                trade_day += timedelta(days=1)
            day = trade_day.isoformat()
            bars.append(
                (
                    "ril_nse",
                    day,
                    float(close),
                    float(100_000 + rng.integers(0, 20_000)),
                    "alpha_vantage",
                    f"{day}T16:00:00+05:30",
                    datetime.now().astimezone().isoformat(),
                    "historical",
                    1 if is_fixture else 0,
                )
            )
            trade_day += timedelta(days=1)
        conn.executemany(
            """
            INSERT INTO market_bars (
                instrument_id, trade_date, close_price, volume, provider_name,
                source_timestamp, retrieved_at, feed_type, is_fixture
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            bars,
        )
        last_day = date.fromisoformat(bars[-1][1])
        holiday = last_day + timedelta(days=1)
        while holiday.weekday() >= 5:
            holiday += timedelta(days=1)
        conn.execute(
            """
            INSERT INTO exchange_calendar_imports(
                exchange, calendar_year, source_url, verified_at, verification_note, holiday_count
            ) VALUES ('NSE', ?, 'https://www.nseindia.com/holidays',
                      '2026-01-01T00:00:00Z', 'Complete verified test calendar.', 1)
            """,
            (holiday.year,),
        )
        conn.execute(
            """
            INSERT INTO exchange_holidays(exchange, holiday_date, holiday_name, source_url, verified_at, calendar_year)
            VALUES ('NSE', ?, 'Test exchange holiday', 'https://www.nseindia.com/holidays',
                    '2026-01-01T00:00:00Z', ?)
            """,
            (holiday.isoformat(), holiday.year),
        )
    return bars[-1][1], holiday.isoformat()


def test_logistic_forecasts_use_chronological_backtest_and_verified_holiday_rows(
    tmp_path, monkeypatch
):
    last_trade_date, holiday_date = _initialize_database(tmp_path, monkeypatch)

    forecasts = [forecast_instrument("ril_nse", horizon) for horizon in SUPPORTED_HORIZONS]

    assert all(forecast["status"] == "available" for forecast in forecasts)
    assert [forecast["horizon_sessions"] for forecast in forecasts] == [1, 5, 20]
    for forecast in forecasts:
        assert round(
            forecast["prob_rise"] + forecast["prob_stable"] + forecast["prob_fall"], 6
        ) == 1.0
        assert forecast["sample_count"] > 90
        assert forecast["validation_brier_score"] >= 0
        assert forecast["test_brier_score"] >= 0
        assert forecast["walk_forward_brier_score"] >= 0
        assert forecast["test_calibration_error"] >= 0
        assert forecast["model_name"] == "multinomial_logistic_regression"

    one_session = forecasts[0]
    assert one_session["source_max_timestamp"].startswith(last_trade_date)
    assert one_session["target_date"] != holiday_date
    assert one_session["calendar_basis"] == "verified_exchange_calendar"
    assert len(list_model_forecasts("ril_nse")) == 3
    resolved = resolve_model_forecast_outcome(
        one_session["model_forecast_id"],
        "rise",
        0.01,
    )
    assert 0.0 <= resolved["brier_score"] <= 2.0
    assert get_model_forecast_evaluation()["resolved_count"] == 1
    with pytest.raises(ValueError, match="already been resolved"):
        resolve_model_forecast_outcome(
            one_session["model_forecast_id"],
            "rise",
            0.01,
        )


def test_forecast_refuses_unverified_mapping_and_fixture_history(tmp_path, monkeypatch):
    _initialize_database(tmp_path, monkeypatch, mapping_verified=False)

    result = forecast_instrument("ril_nse", 5)

    assert result["status"] == "insufficient_data"
    assert "mapping has not been independently verified" in result["reason"]
    assert list_model_forecasts("ril_nse") == []


def test_forecast_excludes_synthetic_bars(tmp_path, monkeypatch):
    _initialize_database(tmp_path, monkeypatch, is_fixture=True)

    result = forecast_instrument("ril_nse", 20)

    assert result["status"] == "insufficient_data"
    assert result["observations"] == 0
    assert "non-fixture daily bars" in result["reason"]
