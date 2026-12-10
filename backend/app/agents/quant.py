"""Agent 1 — Quant Agent: deterministic price/volume/benchmark analytics + optional LLM synthesis."""

import math
import sqlite3
from typing import Any

import numpy as np

from app.agents.llm_client import LLMClient
from app.agents.prompts import QUANT_SYSTEM_PROMPT
from app.schemas.agents import QuantAgentOutput


def compute_quant_metrics(conn: sqlite3.Connection, company_id: str) -> dict[str, Any]:
    """Compute deterministic quantitative metrics strictly from company market_records."""
    rows = conn.execute(
        """
        SELECT trade_date, close_price, volume, benchmark_close
        FROM market_records
        WHERE company_id = ?
        ORDER BY trade_date ASC
        """,
        (company_id,),
    ).fetchall()

    if len(rows) < 2:
        return {
            "observations": len(rows),
            "insufficient_data": True,
            "latest_close": float(rows[-1]["close_price"]) if rows else None,
        }

    closes = np.array([float(r["close_price"]) for r in rows], dtype=float)
    returns = np.diff(closes) / np.where(closes[:-1] > 0, closes[:-1], 1.0)
    total_return = (closes[-1] - closes[0]) / closes[0] if closes[0] > 0 else 0.0
    vol_ann = float(np.std(returns, ddof=1) * math.sqrt(252)) if len(returns) >= 2 else None

    # Max drawdown
    peaks = np.maximum.accumulate(closes)
    drawdowns = (peaks - closes) / np.where(peaks > 0, peaks, 1.0)
    max_dd = float(np.max(drawdowns))

    # Moving averages
    sma_5 = float(np.mean(closes[-5:])) if len(closes) >= 5 else None
    sma_20 = float(np.mean(closes[-20:])) if len(closes) >= 20 else None

    # Volume spike detection
    volumes = [float(r["volume"]) for r in rows if r["volume"] is not None]
    vol_zscore: float | None = None
    if len(volumes) >= 5:
        v_arr = np.array(volumes, dtype=float)
        v_std = float(np.std(v_arr[:-1], ddof=1))
        if v_std > 0:
            vol_zscore = round((v_arr[-1] - float(np.mean(v_arr[:-1]))) / v_std, 2)

    # Benchmark-relative return where benchmark_close is available
    bench_vals = [r["benchmark_close"] for r in rows]
    bench_return: float | None = None
    excess_return: float | None = None
    if bench_vals[0] is not None and bench_vals[-1] is not None and float(bench_vals[0]) > 0:
        bench_return = (float(bench_vals[-1]) - float(bench_vals[0])) / float(bench_vals[0])
        excess_return = total_return - bench_return

    return {
        "observations": len(rows),
        "insufficient_data": False,
        "start_date": rows[0]["trade_date"],
        "end_date": rows[-1]["trade_date"],
        "latest_close": round(float(closes[-1]), 4),
        "total_return_pct": round(float(total_return), 4),
        "benchmark_return_pct": round(float(bench_return), 4) if bench_return is not None else None,
        "excess_return_pct": round(float(excess_return), 4) if excess_return is not None else None,
        "annualized_volatility": round(vol_ann, 4) if vol_ann is not None else None,
        "max_drawdown_pct": round(max_dd, 4),
        "sma_5": round(sma_5, 4) if sma_5 is not None else None,
        "sma_20": round(sma_20, 4) if sma_20 is not None else None,
        "latest_volume_zscore": vol_zscore,
    }


def _deterministic_quant_output(metrics: dict[str, Any]) -> QuantAgentOutput:
    if metrics.get("insufficient_data"):
        return QuantAgentOutput(
            stance="neutral",
            summary=f"Insufficient market price observations ({metrics.get('observations', 0)}) for quantitative trend inference.",
            trend_signals=[],
            anomalies_detected=[],
            metrics=metrics,
            risks=["Insufficient historical price series in dataset."],
            claims=[],
            confidence=0.25,
        )

    excess = metrics.get("excess_return_pct")
    tot = metrics["total_return_pct"]
    ref_ret = excess if excess is not None else tot

    stance = "neutral"
    if ref_ret > 0.03:
        stance = "bullish"
    elif ref_ret < -0.03:
        stance = "bearish"

    signals: list[str] = [f"Total period return: {tot:.2%} over {metrics['observations']} trading sessions."]
    if excess is not None:
        signals.append(f"Benchmark-relative excess return: {excess:+.2%}.")
    if metrics.get("sma_5") and metrics.get("sma_20"):
        rel = "above" if metrics["sma_5"] > metrics["sma_20"] else "below"
        signals.append(f"5-day SMA ({metrics['sma_5']}) is {rel} 20-day SMA ({metrics['sma_20']}).")

    anomalies: list[str] = []
    vz = metrics.get("latest_volume_zscore")
    if vz is not None and abs(vz) >= 2.0:
        anomalies.append(f"Unusual latest session volume (z-score={vz:+.2f}).")

    risks: list[str] = [f"Historical max drawdown observed: {metrics['max_drawdown_pct']:.2%}."]
    if metrics.get("annualized_volatility") is not None:
        risks.append(f"Annualized volatility: {metrics['annualized_volatility']:.2%}.")

    conf = min(0.85, 0.35 + min(metrics["observations"], 60) / 120.0)
    return QuantAgentOutput(
        stance=stance,
        summary=f"Quantitative analysis across {metrics['observations']} sessions indicates a {stance} price/relative-return posture.",
        trend_signals=signals,
        anomalies_detected=anomalies,
        metrics=metrics,
        risks=risks,
        claims=[],
        confidence=round(conf, 3),
    )


async def run_quant_agent(
    conn: sqlite3.Connection,
    company_id: str,
    llm_client: LLMClient,
) -> tuple[QuantAgentOutput, bool, str | None]:
    """Execute Quant Agent with deterministic calculations and optional LLM reasoning."""
    metrics = compute_quant_metrics(conn, company_id)
    det_out = _deterministic_quant_output(metrics)

    if not llm_client.is_configured or metrics.get("insufficient_data"):
        return det_out, False, None

    user_prompt = (
        f"Company Code: {company_id}\n"
        f"Computed Deterministic Metrics (JSON):\n{metrics}\n\n"
        "Produce a QuantAgentOutput JSON summarizing trends, anomalies, risks, and stance."
    )
    llm_out, res = await llm_client.generate_structured(
        QUANT_SYSTEM_PROMPT,
        user_prompt,
        QuantAgentOutput,
        purpose="quant",
    )
    if llm_out is not None:
        # Preserve deterministic metrics so LLM cannot alter computed numbers
        llm_out.metrics = metrics
        return llm_out, True, None
    return det_out, False, res.error
