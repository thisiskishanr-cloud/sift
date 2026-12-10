"""Tests for probability validation, Brier score, and paper portfolio risk enforcement."""

import pytest

from app.evaluation.brier import (
    calculate_multiclass_brier_score,
    compute_calibration_summary,
    validate_and_normalize_probabilities,
)


def test_probability_validation_and_normalization():
    p_out, p_neu, p_und = validate_and_normalize_probabilities(0.50, 0.30, 0.22, tolerance=0.05)
    assert round(p_out + p_neu + p_und, 6) == 1.0

    with pytest.raises(ValueError):
        validate_and_normalize_probabilities(0.8, 0.5, 0.5, tolerance=0.05)


def test_multiclass_brier_score():
    # Perfect forecast
    assert calculate_multiclass_brier_score(1.0, 0.0, 0.0, "outperform") == 0.0
    # Worst forecast
    assert calculate_multiclass_brier_score(0.0, 0.0, 1.0, "outperform") == 2.0
    # Typical calibrated forecast
    score = calculate_multiclass_brier_score(0.6, 0.25, 0.15, "outperform")
    assert score == round((0.6 - 1.0) ** 2 + 0.25 ** 2 + 0.15 ** 2, 6)

    summary = compute_calibration_summary(
        [
            {"prob_outperform": 0.7, "prob_neutral": 0.2, "prob_underperform": 0.1, "actual_class": "outperform", "brier_score": 0.14},
            {"prob_outperform": 0.2, "prob_neutral": 0.3, "prob_underperform": 0.5, "actual_class": "underperform", "brier_score": 0.38},
        ]
    )
    assert summary["resolved_count"] == 2
    assert summary["directional_accuracy"] == 1.0
    assert summary["mean_brier_score"] == 0.26


def test_portfolio_limits_enforced_in_backend(client):
    client.post("/api/dataset/load-fixtures")
    cfg = client.post(
        "/api/portfolio/configure",
        json={
            "name": "Test Desk",
            "initial_capital": 100000.0,
            "max_position_weight": 0.25,
            "max_sector_weight": 0.40,
            "max_drawdown_pct": 0.15,
        },
    )
    assert cfg.status_code == 200

    # Valid buy (~11.3% of 100,000)
    ok_buy = client.post(
        "/api/portfolio/positions",
        json={"company_id": "COMP_ALPHA", "action": "buy", "quantity": 100},
    )
    assert ok_buy.status_code == 200
    assert ok_buy.json()["positions"][0]["company_id"] == "COMP_ALPHA"

    # Exceed position limit (>25% of 100,000)
    bad_buy = client.post(
        "/api/portfolio/positions",
        json={"company_id": "COMP_ALPHA", "action": "buy", "quantity": 300},
    )
    assert bad_buy.status_code == 422
    assert "Position limit exceeded" in bad_buy.json()["detail"]

    # Sell more than held
    bad_sell = client.post(
        "/api/portfolio/positions",
        json={"company_id": "COMP_ALPHA", "action": "sell", "quantity": 500},
    )
    assert bad_sell.status_code == 422

    before_reconfigure = client.get("/api/portfolio").json()
    reconfigured = client.post(
        "/api/portfolio/configure",
        json={
            "name": "Test Desk",
            "initial_capital": 100000.0,
            "max_position_weight": 0.30,
            "max_sector_weight": 0.45,
            "max_drawdown_pct": 0.20,
        },
    )
    assert reconfigured.status_code == 200
    after_reconfigure = reconfigured.json()
    assert after_reconfigure["account_id"] == before_reconfigure["account_id"]
    assert after_reconfigure["cash_balance"] == before_reconfigure["cash_balance"]
    assert after_reconfigure["positions"] == before_reconfigure["positions"]
    assert after_reconfigure["snapshots"] == before_reconfigure["snapshots"]

    changed_capital = client.post(
        "/api/portfolio/configure",
        json={
            "name": "Test Desk",
            "initial_capital": 200000.0,
            "max_position_weight": 0.30,
            "max_sector_weight": 0.45,
            "max_drawdown_pct": 0.20,
        },
    )
    assert changed_capital.status_code == 409
    assert client.get("/api/portfolio").json()["positions"] == before_reconfigure["positions"]
