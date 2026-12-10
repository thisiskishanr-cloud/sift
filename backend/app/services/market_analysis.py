"""Deterministic technical indicators computed from stored OHLCV bars."""

import math
from typing import Any

import numpy as np


def _ema(values: np.ndarray, period: int) -> np.ndarray:
    alpha = 2.0 / (period + 1.0)
    result = np.empty_like(values, dtype=float)
    result[0] = values[0]
    for index in range(1, len(values)):
        result[index] = alpha * values[index] + (1.0 - alpha) * result[index - 1]
    return result


def compute_market_indicators(bars: list[Any]) -> dict[str, Any]:
    """Return indicators with null values when the requested history window is unavailable."""
    closes = np.asarray([float(bar["close_price"]) for bar in bars], dtype=float)
    volumes = np.asarray(
        [float(bar["volume"]) if bar["volume"] is not None else np.nan for bar in bars],
        dtype=float,
    )
    count = len(closes)
    moving_averages = {
        f"sma_{period}": round(float(np.mean(closes[-period:])), 6) if count >= period else None
        for period in (5, 20, 50, 200)
    }

    rsi_14 = None
    if count >= 15:
        changes = np.diff(closes[-15:])
        gains = np.maximum(changes, 0.0)
        losses = np.maximum(-changes, 0.0)
        average_gain = float(np.mean(gains))
        average_loss = float(np.mean(losses))
        if average_loss == 0:
            rsi_14 = 50.0 if average_gain == 0 else 100.0
        else:
            rsi_14 = 100.0 - 100.0 / (1.0 + average_gain / average_loss)

    macd_line = macd_signal = macd_histogram = None
    if count >= 34:
        macd_values = _ema(closes, 12) - _ema(closes, 26)
        signal_values = _ema(macd_values[25:], 9)
        macd_line = float(macd_values[-1])
        macd_signal = float(signal_values[-1])
        macd_histogram = macd_line - macd_signal

    volatility_annualized = None
    if count >= 21:
        returns = np.diff(closes[-21:]) / closes[-21:-1]
        volatility_annualized = float(np.std(returns, ddof=1) * math.sqrt(252))

    volume_zscore = None
    if count >= 21 and np.all(np.isfinite(volumes[-21:])):
        prior_volumes = volumes[-21:-1]
        prior_std = float(np.std(prior_volumes, ddof=1))
        if prior_std > 0:
            volume_zscore = float((volumes[-1] - np.mean(prior_volumes)) / prior_std)

    trend = "insufficient_data"
    sma_20 = moving_averages["sma_20"]
    sma_50 = moving_averages["sma_50"]
    if sma_20 is not None and sma_50 is not None:
        if closes[-1] > sma_20 > sma_50:
            trend = "bullish"
        elif closes[-1] < sma_20 < sma_50:
            trend = "bearish"
        else:
            trend = "neutral"

    return {
        "observations": count,
        "latest_close": round(float(closes[-1]), 6) if count else None,
        "moving_averages": moving_averages,
        "rsi_14": round(rsi_14, 6) if rsi_14 is not None else None,
        "macd": {
            "line": round(macd_line, 6) if macd_line is not None else None,
            "signal": round(macd_signal, 6) if macd_signal is not None else None,
            "histogram": round(macd_histogram, 6) if macd_histogram is not None else None,
        },
        "volatility_annualized_20": (
            round(volatility_annualized, 6) if volatility_annualized is not None else None
        ),
        "latest_volume_zscore_20": (
            round(volume_zscore, 6) if volume_zscore is not None else None
        ),
        "trend": trend,
        "feed_type": bars[-1]["feed_type"] if count else "unavailable",
        "source_timestamp": bars[-1]["source_timestamp"] if count else None,
        "retrieved_at": bars[-1]["retrieved_at"] if count else None,
    }
