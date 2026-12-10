"""Tests for deterministic OHLCV indicators."""

from datetime import date, timedelta

from app.services.market_analysis import compute_market_indicators


def test_market_indicators_use_historical_windows_and_preserve_provenance():
    first_day = date(2026, 1, 1)
    bars = [
        {
            "close_price": 100.0 + index,
            "volume": 100.0 + index if index < 59 else 200.0,
            "feed_type": "historical",
            "source_timestamp": f"{first_day + timedelta(days=index)}T16:00:00+05:30",
            "retrieved_at": "2026-04-01T10:00:00Z",
        }
        for index in range(60)
    ]

    result = compute_market_indicators(bars)

    assert result["observations"] == 60
    assert result["moving_averages"]["sma_5"] == 157.0
    assert result["moving_averages"]["sma_20"] == 149.5
    assert result["moving_averages"]["sma_50"] == 134.5
    assert result["moving_averages"]["sma_200"] is None
    assert result["rsi_14"] == 100.0
    assert result["macd"]["line"] > result["macd"]["signal"]
    assert result["volatility_annualized_20"] is not None
    assert result["latest_volume_zscore_20"] > 0
    assert result["trend"] == "bullish"
    assert result["feed_type"] == "historical"
    assert result["source_timestamp"] == "2026-03-01T16:00:00+05:30"


def test_market_indicators_return_insufficient_values_for_short_history():
    bars = [
        {
            "close_price": 100.0 + index,
            "volume": None,
            "feed_type": "unavailable",
            "source_timestamp": None,
            "retrieved_at": None,
        }
        for index in range(3)
    ]

    result = compute_market_indicators(bars)

    assert result["moving_averages"]["sma_5"] is None
    assert result["rsi_14"] is None
    assert result["macd"] == {"line": None, "signal": None, "histogram": None}
    assert result["volatility_annualized_20"] is None
    assert result["latest_volume_zscore_20"] is None
    assert result["trend"] == "insufficient_data"
