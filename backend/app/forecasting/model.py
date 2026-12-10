"""Chronological logistic-regression forecasts from non-fixture OHLCV history."""

import json
import sqlite3
import uuid
from contextlib import nullcontext
from datetime import UTC, date, datetime, timedelta
from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from app.database.connection import db_session
from app.evaluation.brier import validate_and_normalize_probabilities
from app.security.audit import record_audit_event

MODEL_NAME = "multinomial_logistic_regression"
MODEL_VERSION = "1"
MODEL_RATIONALE = (
    "Probabilities are produced by a multinomial logistic-regression baseline "
    "trained on non-fixture OHLCV history. They are not LLM-generated."
)
SUPPORTED_HORIZONS = (1, 5, 20)
LOOKBACK_SESSIONS = 20
MIN_TRAIN_SAMPLES = 60
MIN_VALIDATION_SAMPLES = 15
MIN_TEST_SAMPLES = 15
CLASS_ORDER = (0, 1, 2)  # fall, stable, rise
CLASS_NAMES = {0: "fall", 1: "stable", 2: "rise"}


def _feature_vector(
    closes: np.ndarray,
    volumes: np.ndarray,
    index: int,
) -> np.ndarray:
    window_returns = np.diff(np.log(closes[index - LOOKBACK_SESSIONS : index + 1]))
    short_average = float(np.mean(closes[index - 4 : index + 1]))
    long_average = float(np.mean(closes[index - LOOKBACK_SESSIONS + 1 : index + 1]))
    volume_window = volumes[index - LOOKBACK_SESSIONS + 1 : index + 1]
    valid_volumes = volume_window[np.isfinite(volume_window) & (volume_window >= 0)]
    volume_zscore = 0.0
    if len(valid_volumes) >= 5:
        log_volumes = np.log1p(valid_volumes)
        deviation = float(np.std(log_volumes, ddof=1))
        if deviation > 0:
            volume_zscore = float((log_volumes[-1] - np.mean(log_volumes[:-1])) / deviation)
    return np.array(
        [
            window_returns[-1],
            np.log(closes[index] / closes[index - 5]),
            np.log(closes[index] / closes[index - LOOKBACK_SESSIONS]),
            short_average / long_average - 1.0,
            float(np.std(window_returns, ddof=1)),
            volume_zscore,
        ],
        dtype=float,
    )


def _classify_return(relative_return: float, horizon_sessions: int) -> int:
    threshold = 0.005 * np.sqrt(horizon_sessions)
    if relative_return > threshold:
        return 2
    if relative_return < -threshold:
        return 0
    return 1


def _multiclass_brier(y_true: np.ndarray, probabilities: np.ndarray) -> float:
    one_hot = np.eye(3, dtype=float)[y_true]
    return round(float(np.mean(np.sum((probabilities - one_hot) ** 2, axis=1))), 6)


def _ordered_probabilities(model, features: np.ndarray) -> np.ndarray:
    raw = model.predict_proba(features)
    ordered = np.zeros((len(features), 3), dtype=float)
    for column, class_id in enumerate(model.classes_):
        ordered[:, int(class_id)] = raw[:, column]
    return ordered


def _calibration_error(y_true: np.ndarray, probabilities: np.ndarray) -> float:
    confidence = np.max(probabilities, axis=1)
    predicted = np.argmax(probabilities, axis=1)
    correct = (predicted == y_true).astype(float)
    error = 0.0
    boundaries = np.linspace(0.0, 1.0, 11)
    for index in range(len(boundaries) - 1):
        lower = boundaries[index]
        upper = boundaries[index + 1]
        in_bin = (confidence >= lower) & (
            confidence <= upper if index == len(boundaries) - 2 else confidence < upper
        )
        if np.any(in_bin):
            error += float(np.mean(in_bin)) * abs(
                float(np.mean(confidence[in_bin])) - float(np.mean(correct[in_bin]))
            )
    return round(error, 6)


def _insufficient(reason: str, observations: int, sample_count: int) -> dict[str, Any]:
    return {
        "status": "insufficient_data",
        "reason": reason,
        "observations": observations,
        "sample_count": sample_count,
    }


def _estimate_target_date(
    last_trade_date: str,
    horizon_sessions: int,
    holidays: set[str],
    verified_calendar_years: set[int],
) -> tuple[str, str]:
    last_day = date.fromisoformat(last_trade_date)
    current = last_day
    sessions = 0
    while sessions < horizon_sessions:
        current += timedelta(days=1)
        if current.weekday() < 5 and current.isoformat() not in holidays:
            sessions += 1
    required_years = set(range(last_day.year, current.year + 1))
    calendar_basis = (
        "verified_exchange_calendar"
        if required_years.issubset(verified_calendar_years)
        else "weekday_estimate_unverified_holidays"
    )
    return current.isoformat(), calendar_basis


def forecast_instrument(
    instrument_id: str,
    horizon_sessions: int,
    connection: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Train, backtest, and persist one horizon forecast, or return an explicit insufficiency."""
    if horizon_sessions not in SUPPORTED_HORIZONS:
        raise ValueError(f"Unsupported forecast horizon: {horizon_sessions}")

    with (db_session() if connection is None else nullcontext(connection)) as conn:
        instrument = conn.execute(
            """
            SELECT instrument_id, exchange, mapping_verified
            FROM market_instruments WHERE instrument_id = ?
            """,
            (instrument_id,),
        ).fetchone()
        if instrument is None:
            raise ValueError("Instrument not found.")
        if not instrument["mapping_verified"]:
            return _insufficient(
                "The exchange symbol mapping has not been independently verified.",
                0,
                0,
            )
        bars = conn.execute(
            """
            SELECT trade_date, close_price, volume, source_timestamp
            FROM (
                SELECT trade_date, close_price, volume, source_timestamp,
                       ROW_NUMBER() OVER (
                           PARTITION BY trade_date
                           ORDER BY CASE feed_type
                               WHEN 'live' THEN 0 WHEN 'delayed' THEN 1 ELSE 2 END,
                               retrieved_at DESC
                       ) AS source_rank
                FROM market_bars
                WHERE instrument_id = ? AND interval = '1d'
                  AND is_fixture = 0 AND feed_type IN ('live', 'delayed', 'historical')
            )
            WHERE source_rank = 1
            ORDER BY trade_date ASC
            """,
            (instrument_id,),
        ).fetchall()
        holiday_rows = conn.execute(
            """
            SELECT h.holiday_date FROM exchange_holidays h
            JOIN exchange_calendar_imports c
              ON c.exchange = h.exchange AND c.calendar_year = h.calendar_year
            WHERE h.exchange = ?
            """,
            (instrument["exchange"],),
        ).fetchall()
        verified_calendar_years = {
            row["calendar_year"]
            for row in conn.execute(
                "SELECT calendar_year FROM exchange_calendar_imports WHERE exchange = ?",
                (instrument["exchange"],),
            ).fetchall()
        }

        observations = len(bars)
        minimum_bars = (
            LOOKBACK_SESSIONS
            + horizon_sessions
            + MIN_TRAIN_SAMPLES
            + MIN_VALIDATION_SAMPLES
            + MIN_TEST_SAMPLES
        )
        if observations < minimum_bars:
            return _insufficient(
                f"At least {minimum_bars} non-fixture daily bars are required for this horizon.",
                observations,
                0,
            )

        dates = [row["trade_date"] for row in bars]
        closes = np.asarray([float(row["close_price"]) for row in bars], dtype=float)
        volumes = np.asarray(
            [float(row["volume"]) if row["volume"] is not None else np.nan for row in bars],
            dtype=float,
        )
        source_max_timestamp = bars[-1]["source_timestamp"] or bars[-1]["trade_date"]
        holiday_dates = {row["holiday_date"] for row in holiday_rows}

        samples: list[np.ndarray] = []
        targets: list[int] = []
        sample_dates: list[str] = []
        sample_bar_indices: list[int] = []
        target_end_indices: list[int] = []
        for index in range(LOOKBACK_SESSIONS, observations - horizon_sessions):
            features = _feature_vector(closes, volumes, index)
            if not np.all(np.isfinite(features)):
                continue
            future_return = closes[index + horizon_sessions] / closes[index] - 1.0
            samples.append(features)
            targets.append(_classify_return(float(future_return), horizon_sessions))
            sample_dates.append(dates[index])
            sample_bar_indices.append(index)
            target_end_indices.append(index + horizon_sessions)

        x = np.asarray(samples, dtype=float)
        y = np.asarray(targets, dtype=int)
        sample_count = len(y)
        train_end = int(sample_count * 0.70)
        validation_end = int(sample_count * 0.85)
        test_count = sample_count - validation_end
        if (
            train_end < MIN_TRAIN_SAMPLES
            or validation_end - train_end < MIN_VALIDATION_SAMPLES
            or test_count < MIN_TEST_SAMPLES
        ):
            return _insufficient(
                "Chronological train, validation, and test partitions are too small.",
                observations,
                sample_count,
            )
        validation_start_bar = sample_bar_indices[train_end]
        train_indices = np.asarray(
            [
                index for index in range(train_end)
                if target_end_indices[index] < validation_start_bar
            ],
            dtype=int,
        )
        if len(train_indices) < MIN_TRAIN_SAMPLES:
            return _insufficient(
                "The purged chronological training partition is too small.",
                observations,
                sample_count,
            )
        if set(np.unique(y[train_indices])) != set(CLASS_ORDER):
            return _insufficient(
                "The chronological training period does not contain all three outcome classes.",
                observations,
                sample_count,
            )

        validation_model = make_pipeline(
            StandardScaler(),
            LogisticRegression(max_iter=1000, random_state=0),
        )
        validation_model.fit(x[train_indices], y[train_indices])
        validation_probabilities = _ordered_probabilities(
            validation_model, x[train_end:validation_end]
        )
        validation_brier = _multiclass_brier(y[train_end:validation_end], validation_probabilities)

        holdout_model = make_pipeline(
            StandardScaler(),
            LogisticRegression(max_iter=1000, random_state=0),
        )
        test_start_bar = sample_bar_indices[validation_end]
        holdout_indices = np.asarray(
            [
                index for index in range(validation_end)
                if target_end_indices[index] < test_start_bar
            ],
            dtype=int,
        )
        if len(holdout_indices) < MIN_TRAIN_SAMPLES or set(
            np.unique(y[holdout_indices])
        ) != set(CLASS_ORDER):
            return _insufficient(
                "The purged training window before the test period is insufficient.",
                observations,
                sample_count,
            )
        holdout_model.fit(x[holdout_indices], y[holdout_indices])
        test_probabilities = _ordered_probabilities(holdout_model, x[validation_end:])
        test_brier = _multiclass_brier(y[validation_end:], test_probabilities)
        test_calibration_error = _calibration_error(y[validation_end:], test_probabilities)

        walk_forward_probabilities: list[np.ndarray] = []
        walk_forward_targets: list[int] = []
        walk_start = max(validation_end, sample_count - 30)
        for test_index in range(walk_start, sample_count):
            feature_bar_index = sample_bar_indices[test_index]
            prior_indices = np.asarray(
                [
                    index for index in range(test_index)
                    if target_end_indices[index] < feature_bar_index
                ],
                dtype=int,
            )
            prior_targets = y[prior_indices]
            if set(np.unique(prior_targets)) != set(CLASS_ORDER):
                continue
            walk_model = make_pipeline(
                StandardScaler(),
                LogisticRegression(max_iter=1000, random_state=0),
            )
            walk_model.fit(x[prior_indices], prior_targets)
            walk_forward_probabilities.append(_ordered_probabilities(walk_model, x[test_index : test_index + 1])[0])
            walk_forward_targets.append(int(y[test_index]))
        if not walk_forward_targets:
            return _insufficient(
                "Walk-forward evaluation could not form a three-class training window.",
                observations,
                sample_count,
            )
        walk_forward_scores = np.asarray(walk_forward_probabilities, dtype=float)
        walk_forward_labels = np.asarray(walk_forward_targets, dtype=int)
        walk_forward_brier = _multiclass_brier(walk_forward_labels, walk_forward_scores)

        final_model = make_pipeline(
            StandardScaler(),
            LogisticRegression(max_iter=1000, random_state=0),
        )
        final_model.fit(x, y)
        latest_features = _feature_vector(closes, volumes, observations - 1)
        latest_probabilities = _ordered_probabilities(
            final_model, latest_features.reshape(1, -1)
        )[0]
        prob_fall, prob_stable, prob_rise = (
            float(latest_probabilities[0]),
            float(latest_probabilities[1]),
            float(latest_probabilities[2]),
        )
        prob_rise, prob_stable, prob_fall = validate_and_normalize_probabilities(
            prob_rise, prob_stable, prob_fall, tolerance=0.00001
        )
        confidence = max(prob_rise, prob_stable, prob_fall)
        target_date, calendar_basis = _estimate_target_date(
            dates[-1], horizon_sessions, holiday_dates, verified_calendar_years
        )
        now = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
        model_run_id = f"mr_{uuid.uuid4().hex[:12]}"
        model_forecast_id = f"mf_{uuid.uuid4().hex[:12]}"
        metadata = {
            "class_threshold": round(0.005 * np.sqrt(horizon_sessions), 6),
            "class_order": ["fall", "stable", "rise"],
            "validation_brier_score": validation_brier,
            "test_brier_score": test_brier,
            "walk_forward_brier_score": walk_forward_brier,
            "walk_forward_sample_count": len(walk_forward_targets),
            "purged_gap_sessions": horizon_sessions,
            "test_calibration_error": test_calibration_error,
            "calendar_basis": calendar_basis,
            "verified_holiday_rows_applied": len(holiday_dates),
        }
        conn.execute(
            """
            INSERT INTO forecast_model_runs (
                model_run_id, model_name, model_version, instrument_id, horizon_sessions,
                train_start, train_end, validation_start, validation_end,
                test_start, test_end, sample_count, brier_score, calibration_error,
                created_at, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                model_run_id,
                MODEL_NAME,
                MODEL_VERSION,
                instrument_id,
                horizon_sessions,
                sample_dates[int(train_indices[0])],
                dates[max(target_end_indices[index] for index in train_indices)],
                sample_dates[train_end],
                sample_dates[validation_end - 1],
                sample_dates[validation_end],
                sample_dates[-1],
                sample_count,
                test_brier,
                test_calibration_error,
                now,
                json.dumps(metadata, sort_keys=True),
            ),
        )
        conn.execute(
            """
            INSERT INTO model_forecasts (
                model_forecast_id, model_run_id, instrument_id, forecast_at, target_date,
                horizon_sessions, prob_rise, prob_stable, prob_fall, source_max_timestamp,
                confidence, rationale, feature_summary_json, model_name, model_version, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                model_forecast_id,
                model_run_id,
                instrument_id,
                now,
                target_date,
                horizon_sessions,
                prob_rise,
                prob_stable,
                prob_fall,
                source_max_timestamp,
                confidence,
                MODEL_RATIONALE,
                json.dumps(
                    {
                        "latest_close": float(closes[-1]),
                        "return_1_session": float(latest_features[0]),
                        "return_5_sessions": float(latest_features[1]),
                        "return_20_sessions": float(latest_features[2]),
                        "volatility_20_sessions": float(latest_features[4]),
                    },
                    sort_keys=True,
                ),
                MODEL_NAME,
                MODEL_VERSION,
                now,
            ),
        )

    return {
        "status": "available",
        "model_forecast_id": model_forecast_id,
        "model_run_id": model_run_id,
        "instrument_id": instrument_id,
        "horizon_sessions": horizon_sessions,
        "target_date": target_date,
        "prob_rise": prob_rise,
        "prob_stable": prob_stable,
        "prob_fall": prob_fall,
        "confidence": confidence,
        "rationale": MODEL_RATIONALE,
        "source_max_timestamp": source_max_timestamp,
        "observations": observations,
        "sample_count": sample_count,
        "validation_brier_score": validation_brier,
        "test_brier_score": test_brier,
        "walk_forward_brier_score": walk_forward_brier,
        "test_calibration_error": test_calibration_error,
        "calendar_basis": calendar_basis,
        "model_name": MODEL_NAME,
        "model_version": MODEL_VERSION,
    }


def forecast_company_instruments(
    company_id: str,
    connection: sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    with (db_session() if connection is None else nullcontext(connection)) as conn:
        instrument_rows = conn.execute(
            """
            SELECT instrument_id FROM market_instruments
            WHERE company_id = ?
            ORDER BY is_primary DESC, exchange ASC, instrument_id ASC
            """,
            (company_id,),
        ).fetchall()
        outcomes: list[dict[str, Any]] = []
        for instrument_row in instrument_rows:
            for horizon in SUPPORTED_HORIZONS:
                outcomes.append(
                    forecast_instrument(
                        instrument_row["instrument_id"],
                        horizon,
                        connection=conn,
                    )
                )
        return outcomes


def list_model_forecasts(instrument_id: str | None = None) -> list[dict[str, Any]]:
    query = """
        SELECT f.*, i.company_id, i.exchange, i.symbol, i.company_name,
               r.brier_score AS test_brier_score,
               r.calibration_error AS test_calibration_error,
               r.metadata_json AS evaluation_metadata_json
        FROM model_forecasts f
        JOIN market_instruments i ON i.instrument_id = f.instrument_id
        LEFT JOIN forecast_model_runs r ON r.model_run_id = f.model_run_id
        WHERE i.mapping_verified = 1
    """
    params: list[Any] = []
    if instrument_id:
        query += " AND f.instrument_id = ?"
        params.append(instrument_id)
    query += " ORDER BY f.created_at DESC LIMIT 100"
    with db_session() as conn:
        rows = conn.execute(query, params).fetchall()
    forecasts = []
    for row in rows:
        forecast = dict(row)
        forecast["feature_summary"] = json.loads(forecast.pop("feature_summary_json") or "{}")
        forecast["evaluation_metadata"] = json.loads(
            forecast.pop("evaluation_metadata_json") or "{}"
        )
        forecasts.append(forecast)
    return forecasts


def resolve_model_forecast_outcome(
    model_forecast_id: str,
    actual_class: str,
    actual_return: float,
    resolved_at: str | None = None,
) -> dict[str, Any]:
    if actual_class not in CLASS_NAMES.values():
        raise ValueError(f"Invalid actual outcome class: {actual_class}")
    with db_session() as conn:
        forecast = conn.execute(
            """
            SELECT prob_rise, prob_stable, prob_fall
            FROM model_forecasts WHERE model_forecast_id = ?
            """,
            (model_forecast_id,),
        ).fetchone()
        if forecast is None:
            raise ValueError("Model forecast not found.")
        existing = conn.execute(
            "SELECT 1 FROM model_forecast_outcomes WHERE model_forecast_id = ?",
            (model_forecast_id,),
        ).fetchone()
        if existing:
            raise ValueError("Model forecast outcome has already been resolved.")
        actual = {
            "rise": (1.0, 0.0, 0.0),
            "stable": (0.0, 1.0, 0.0),
            "fall": (0.0, 0.0, 1.0),
        }[actual_class]
        probabilities = (
            forecast["prob_rise"],
            forecast["prob_stable"],
            forecast["prob_fall"],
        )
        brier_score = round(
            sum((predicted - observed) ** 2 for predicted, observed in zip(probabilities, actual)),
            6,
        )
        outcome_id = f"mfo_{uuid.uuid4().hex[:12]}"
        resolved_time = resolved_at or datetime.now(UTC).isoformat(timespec="seconds").replace(
            "+00:00", "Z"
        )
        conn.execute(
            """
            INSERT INTO model_forecast_outcomes (
                outcome_id, model_forecast_id, actual_class, actual_return,
                resolved_at, brier_score
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                outcome_id,
                model_forecast_id,
                actual_class,
                actual_return,
                resolved_time,
                brier_score,
            ),
        )
        record_audit_event(
            conn,
            event_type="model_forecast_resolved",
            resource_type="model_forecast",
            resource_id=model_forecast_id,
            details={"actual_class": actual_class, "brier_score": brier_score},
        )
    return {
        "outcome_id": outcome_id,
        "model_forecast_id": model_forecast_id,
        "actual_class": actual_class,
        "actual_return": actual_return,
        "resolved_at": resolved_time,
        "brier_score": brier_score,
    }


def get_model_forecast_evaluation() -> dict[str, Any]:
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT f.model_forecast_id, f.prob_rise, f.prob_stable, f.prob_fall,
                   o.actual_class, o.actual_return, o.resolved_at, o.brier_score
            FROM model_forecast_outcomes o
            JOIN model_forecasts f ON f.model_forecast_id = o.model_forecast_id
            ORDER BY o.resolved_at DESC
            """
        ).fetchall()
    outcomes = [dict(row) for row in rows]
    correct = 0
    for outcome in outcomes:
        predicted = max(
            (
                ("rise", outcome["prob_rise"]),
                ("stable", outcome["prob_stable"]),
                ("fall", outcome["prob_fall"]),
            ),
            key=lambda item: item[1],
        )[0]
        correct += int(predicted == outcome["actual_class"])
    return {
        "resolved_count": len(outcomes),
        "mean_brier_score": (
            round(sum(row["brier_score"] for row in outcomes) / len(outcomes), 6)
            if outcomes
            else None
        ),
        "directional_accuracy": round(correct / len(outcomes), 4) if outcomes else None,
        "outcomes": outcomes,
    }
