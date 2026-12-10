"""Forecast creation, immutable version history, and outcome resolution."""

import json
import sqlite3
import uuid
from datetime import UTC, datetime
from typing import Any

from app.evaluation.brier import (
    calculate_multiclass_brier_score,
    compute_calibration_summary,
    validate_and_normalize_probabilities,
)
from app.security.audit import record_audit_event


def create_forecast(
    conn: sqlite3.Connection,
    research_id: str,
    company_id: str,
    horizon_days: int,
    prob_outperform: float,
    prob_neutral: float,
    prob_underperform: float,
    confidence: float,
    rationale: str,
    supporting_evidence: list[str],
    expected_relative_return: float | None = None,
    uncertainty_note: str = "",
) -> dict[str, Any]:
    """Create an immutable versioned forecast after validating probabilities."""
    p_out, p_neu, p_und = validate_and_normalize_probabilities(
        prob_outperform, prob_neutral, prob_underperform
    )

    row = conn.execute(
        "SELECT COALESCE(MAX(version), 0) AS max_ver FROM forecasts WHERE company_id = ?",
        (company_id,),
    ).fetchone()
    next_version = int(row["max_ver"]) + 1

    conn.execute("UPDATE forecasts SET is_active = 0 WHERE company_id = ?", (company_id,))

    forecast_id = f"fc_{uuid.uuid4().hex[:12]}"
    forecast_date = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    conn.execute(
        """
        INSERT INTO forecasts (
            forecast_id, version, research_id, company_id, forecast_date, horizon_days,
            prob_outperform, prob_underperform, prob_neutral, expected_relative_return,
            confidence, uncertainty_note, rationale, supporting_evidence_json, is_active
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
        """,
        (
            forecast_id,
            next_version,
            research_id,
            company_id,
            forecast_date,
            horizon_days,
            p_out,
            p_und,
            p_neu,
            expected_relative_return,
            round(max(0.0, min(1.0, confidence)), 4),
            uncertainty_note,
            rationale,
            json.dumps(supporting_evidence),
        ),
    )

    record_audit_event(
        conn,
        event_type="forecast_created",
        resource_type="forecast",
        resource_id=forecast_id,
        details={"company_id": company_id, "version": next_version},
    )

    return {
        "forecast_id": forecast_id,
        "version": next_version,
        "research_id": research_id,
        "company_id": company_id,
        "forecast_date": forecast_date,
        "horizon_days": horizon_days,
        "prob_outperform": p_out,
        "prob_neutral": p_neu,
        "prob_underperform": p_und,
        "expected_relative_return": expected_relative_return,
        "confidence": round(max(0.0, min(1.0, confidence)), 4),
        "uncertainty_note": uncertainty_note,
        "rationale": rationale,
        "supporting_evidence": supporting_evidence,
        "is_active": True,
    }


def resolve_forecast_outcome(
    conn: sqlite3.Connection,
    forecast_id: str,
    actual_class: str,
    actual_relative_return: float | None = None,
    resolved_date: str | None = None,
) -> dict[str, Any]:
    """Resolve a forecast against an observed outcome and compute Brier score."""
    fc = conn.execute("SELECT * FROM forecasts WHERE forecast_id = ?", (forecast_id,)).fetchone()
    if not fc:
        raise ValueError(f"Forecast '{forecast_id}' not found.")

    existing = conn.execute(
        "SELECT * FROM forecast_outcomes WHERE forecast_id = ?", (forecast_id,)
    ).fetchone()
    if existing:
        raise ValueError(f"Forecast '{forecast_id}' has already been resolved.")

    brier = calculate_multiclass_brier_score(
        fc["prob_outperform"],
        fc["prob_neutral"],
        fc["prob_underperform"],
        actual_class,
    )
    outcome_id = f"out_{uuid.uuid4().hex[:10]}"
    r_date = resolved_date or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    conn.execute(
        """
        INSERT INTO forecast_outcomes
        (outcome_id, forecast_id, resolved_date, actual_class, actual_relative_return, brier_score)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (outcome_id, forecast_id, r_date, actual_class, actual_relative_return, brier),
    )

    record_audit_event(
        conn,
        event_type="forecast_resolved",
        resource_type="forecast",
        resource_id=forecast_id,
        details={"actual_class": actual_class, "brier_score": brier},
    )

    return {
        "outcome_id": outcome_id,
        "forecast_id": forecast_id,
        "resolved_date": r_date,
        "actual_class": actual_class,
        "actual_relative_return": actual_relative_return,
        "brier_score": brier,
    }


def get_brier_evaluation(conn: sqlite3.Connection) -> dict[str, Any]:
    """Fetch all resolved forecasts and compute calibration metrics."""
    rows = conn.execute(
        """
        SELECT f.forecast_id, f.company_id, f.version, f.forecast_date,
               f.prob_outperform, f.prob_neutral, f.prob_underperform, f.confidence,
               o.outcome_id, o.resolved_date, o.actual_class, o.actual_relative_return, o.brier_score
        FROM forecast_outcomes o
        JOIN forecasts f ON f.forecast_id = o.forecast_id
        ORDER BY o.created_at DESC
        """
    ).fetchall()
    outcomes = [dict(r) for r in rows]
    summary = compute_calibration_summary(outcomes)
    summary["outcomes"] = outcomes
    return summary
