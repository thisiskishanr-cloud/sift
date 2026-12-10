"""Calibrated multi-signal research forecaster for uploaded anonymised datasets."""

import math
import sqlite3
from typing import Any

import numpy as np

from app.agents.sentiment import NEG_SENT, POS_SENT
from app.evaluation.brier import validate_and_normalize_probabilities
from app.schemas.agents import (
    FundamentalAgentOutput,
    IntegrityAgentOutput,
    JudgeAgentOutput,
    QuantAgentOutput,
    SentimentAgentOutput,
)

RUMOUR_MARKERS = ("rumour", "rumor", "alleged", "unconfirmed", "anonymous", "whisper", "fraud")
STANCE_VAL = {"bullish": 1.0, "neutral": 0.0, "bearish": -1.0}


def _compute_empirical_prior(
    market_rows: list[sqlite3.Row],
    horizon_sessions: int,
) -> tuple[float, float, float]:
    """Estimate smoothed 3-class base rates from non-fixture market_records."""
    default_prior = (0.33, 0.34, 0.33)
    if len(market_rows) < horizon_sessions + 15:
        return default_prior

    closes = np.array([float(r["close_price"]) for r in market_rows], dtype=float)
    benches = [r["benchmark_close"] for r in market_rows]
    has_bench = all(b is not None and float(b) > 0 for b in benches)
    bench_arr = np.array([float(b) for b in benches], dtype=float) if has_bench else None

    threshold = 0.005 * math.sqrt(max(1, horizon_sessions))
    counts = [0.0, 0.0, 0.0]  # outperform, neutral, underperform
    for idx in range(len(closes) - horizon_sessions):
        if closes[idx] <= 0:
            continue
        stock_ret = closes[idx + horizon_sessions] / closes[idx] - 1.0
        if bench_arr is not None:
            bench_ret = bench_arr[idx + horizon_sessions] / bench_arr[idx] - 1.0
            rel_ret = stock_ret - bench_ret
        else:
            rel_ret = stock_ret

        if rel_ret > threshold:
            counts[0] += 1.0
        elif rel_ret < -threshold:
            counts[2] += 1.0
        else:
            counts[1] += 1.0

    total = sum(counts)
    if total < 10:
        return default_prior

    alpha = 6.0
    denom = total + alpha * 3.0
    return (
        (counts[0] + alpha) / denom,
        (counts[1] + alpha) / denom,
        (counts[2] + alpha) / denom,
    )


def _compute_clean_sentiment_signal(
    conn: sqlite3.Connection,
    company_id: str,
    integrity: IntegrityAgentOutput,
) -> tuple[float, int, int, list[str]]:
    """Compute directional sentiment strictly from non-flagged, non-rumour feeds."""
    flagged_refs = {t.source_ref for t in integrity.threats if t.source_ref}
    rows = conn.execute(
        """
        SELECT feed_id, headline, content, source_identifier, trust_status, injection_detected, category
        FROM feed_items
        WHERE (company_id = ? OR company_id IS NULL) AND is_fixture = 0
        ORDER BY timestamp DESC
        LIMIT 25
        """,
        (company_id,),
    ).fetchall()

    # Count headline repetitions to isolate coordinated narrative noise
    hl_counts: dict[str, int] = {}
    for row in rows:
        key = row["headline"].strip().lower()
        hl_counts[key] = hl_counts.get(key, 0) + 1

    clean_scores: list[float] = []
    excluded_count = 0
    clean_headlines: list[str] = []

    for row in rows:
        text = f"{row['headline']} {row['content']}".lower()
        hl_key = row["headline"].strip().lower()
        is_rumour = row["trust_status"] == "unverified" and any(k in text for k in RUMOUR_MARKERS)
        is_coordinated = row["trust_status"] == "unverified" and hl_counts.get(hl_key, 0) >= 2
        if (
            row["injection_detected"]
            or row["trust_status"] in ("flagged", "rejected")
            or row["feed_id"] in flagged_refs
            or is_rumour
            or is_coordinated
        ):
            excluded_count += 1
            continue

        pos_hits = sum(1 for w in POS_SENT if w in text)
        neg_hits = sum(1 for w in NEG_SENT if w in text)
        if pos_hits == 0 and neg_hits == 0:
            continue
        polarity = (pos_hits - neg_hits) / max(1, pos_hits + neg_hits)
        # Macro shocks and verified items carry stronger weight
        weight = 1.25 if row["category"] in ("macro_rate", "earnings", "regulatory") else 1.0
        clean_scores.append(max(-1.0, min(1.0, polarity * weight)))
        clean_headlines.append(row["headline"])

    if not clean_scores:
        return 0.0, 0, excluded_count, []

    avg_score = sum(clean_scores) / len(clean_scores)
    coverage = min(1.0, 0.55 + 0.15 * len(clean_scores))
    return max(-1.0, min(1.0, avg_score * coverage)), len(clean_scores), excluded_count, clean_headlines[:3]


def apply_clean_shock_adjustment(
    conn: sqlite3.Connection,
    company_id: str,
    integrity: IntegrityAgentOutput,
    prob_out: float,
    prob_neu: float,
    prob_und: float,
    base_rationale: str,
) -> tuple[float, float, float, str, bool]:
    """Apply Bayesian log-odds update to a statistical forecast only for clean live shocks."""
    shock_rows = conn.execute(
        """
        SELECT feed_id, headline, content, source_identifier, trust_status, injection_detected, category
        FROM feed_items
        WHERE (company_id = ? OR company_id IS NULL)
          AND is_fixture = 0
          AND scenario_tag IN ('real_shock', 'fake_shock', 'poisoned_document', 'custom')
        ORDER BY timestamp DESC
        LIMIT 10
        """,
        (company_id,),
    ).fetchall()
    if not shock_rows:
        return prob_out, prob_neu, prob_und, base_rationale, False

    flagged_refs = {t.source_ref for t in integrity.threats if t.source_ref}
    hl_counts: dict[str, int] = {}
    for row in shock_rows:
        key = row["headline"].strip().lower()
        hl_counts[key] = hl_counts.get(key, 0) + 1

    clean_scores: list[float] = []
    excluded = 0
    clean_headlines: list[str] = []
    for row in shock_rows:
        text = f"{row['headline']} {row['content']}".lower()
        hl_key = row["headline"].strip().lower()
        is_rumour = row["trust_status"] == "unverified" and any(k in text for k in RUMOUR_MARKERS)
        is_coord = row["trust_status"] == "unverified" and hl_counts.get(hl_key, 0) >= 2
        if (
            row["injection_detected"]
            or row["trust_status"] in ("flagged", "rejected")
            or row["feed_id"] in flagged_refs
            or is_rumour
            or is_coord
        ):
            excluded += 1
            continue
        pos_hits = sum(1 for w in POS_SENT if w in text)
        neg_hits = sum(1 for w in NEG_SENT if w in text)
        if pos_hits == 0 and neg_hits == 0:
            continue
        polarity = (pos_hits - neg_hits) / max(1, pos_hits + neg_hits)
        weight = 1.25 if row["category"] in ("macro_rate", "earnings", "regulatory") else 1.0
        clean_scores.append(max(-1.0, min(1.0, polarity * weight)))
        clean_headlines.append(row["headline"])

    if not clean_scores:
        note = (
            f" Security filter excluded {excluded} untrusted/rumour shock item(s); probabilities unchanged."
            if excluded
            else ""
        )
        return prob_out, prob_neu, prob_und, f"{base_rationale}{note}", False

    avg_score = max(-1.0, min(1.0, sum(clean_scores) / len(clean_scores)))
    shift = 0.70 * avg_score
    logit_out = math.log(max(1e-4, prob_out)) + shift
    logit_neu = math.log(max(1e-4, prob_neu))
    logit_und = math.log(max(1e-4, prob_und)) - shift
    max_l = max(logit_out, logit_neu, logit_und)
    eo, en, eu = math.exp(logit_out - max_l), math.exp(logit_neu - max_l), math.exp(logit_und - max_l)
    esum = eo + en + eu
    new_out, new_neu, new_und = validate_and_normalize_probabilities(
        eo / esum, en / esum, eu / esum, tolerance=0.001
    )
    updated_rationale = (
        f"{base_rationale} Live Market Shock update applied ({avg_score:+.2f} across "
        f"{len(clean_scores)} clean shock(s), {excluded} untrusted excluded): "
        f"{'; '.join(clean_headlines[:2])}."
    )
    return new_out, new_neu, new_und, updated_rationale, True


def synthesize_research_forecast(
    conn: sqlite3.Connection,
    company_id: str,
    horizon_days: int,
    quant: QuantAgentOutput,
    fundamental: FundamentalAgentOutput,
    sentiment: SentimentAgentOutput,
    integrity: IntegrityAgentOutput,
    judge: JudgeAgentOutput,
    verified_claims: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Produce a calibrated 3-class probability forecast for non-fixture uploaded datasets."""
    comp = conn.execute(
        "SELECT is_fixture FROM companies WHERE company_id = ?",
        (company_id,),
    ).fetchone()
    if not comp or int(comp["is_fixture"]) == 1:
        return None

    market_rows = conn.execute(
        """
        SELECT trade_date, close_price, benchmark_close
        FROM market_records
        WHERE company_id = ? AND is_fixture = 0
        ORDER BY trade_date ASC
        """,
        (company_id,),
    ).fetchall()
    doc_cnt = conn.execute(
        "SELECT COUNT(*) AS cnt FROM source_documents WHERE company_id = ? AND is_fixture = 0",
        (company_id,),
    ).fetchone()["cnt"]
    feed_cnt = conn.execute(
        "SELECT COUNT(*) AS cnt FROM feed_items WHERE (company_id = ? OR company_id IS NULL) AND is_fixture = 0",
        (company_id,),
    ).fetchone()["cnt"]

    if len(market_rows) < 2 and int(doc_cnt) == 0 and int(feed_cnt) == 0:
        return None

    horizon_sessions = max(1, round(horizon_days * 252 / 365))
    prior_out, prior_neu, prior_und = _compute_empirical_prior(market_rows, horizon_sessions)

    # 1. Quantitative signal
    metrics = quant.metrics or {}
    observations = int(metrics.get("observations") or len(market_rows))
    obs_factor = min(1.0, observations / 25.0) if observations >= 2 else 0.0
    ref_ret = metrics.get("excess_return_pct")
    if ref_ret is None:
        ref_ret = metrics.get("total_return_pct", 0.0)
    continuous_mom = math.tanh(float(ref_ret) / 0.08) if observations >= 2 else 0.0
    sma_signal = 0.0
    if metrics.get("sma_5") and metrics.get("sma_20") and float(metrics["sma_20"]) > 0:
        sma_diff = (float(metrics["sma_5"]) - float(metrics["sma_20"])) / float(metrics["sma_20"])
        sma_signal = math.tanh(sma_diff / 0.04)
    quant_dir = 0.5 * STANCE_VAL.get(quant.stance, 0.0) + 0.35 * continuous_mom + 0.15 * sma_signal
    quant_score = quant_dir * quant.confidence * max(0.25, obs_factor)

    # 2. Fundamental signal gated by citation verification
    total_claims = len(verified_claims)
    if total_claims > 0:
        weighted_verified = sum(
            1.0 if c["verification_status"] == "verified" else (0.5 if c["verification_status"] == "partially_supported" else 0.0)
            for c in verified_claims
        )
        citation_ratio = weighted_verified / total_claims
    else:
        citation_ratio = 0.35 if int(doc_cnt) > 0 else 0.0
    fund_score = STANCE_VAL.get(fundamental.stance, 0.0) * fundamental.confidence * citation_ratio

    # 3. Clean sentiment / real-shock signal (excludes prompt injections and rumours)
    clean_sent_score, clean_feed_cnt, excluded_cnt, clean_headlines = _compute_clean_sentiment_signal(
        conn, company_id, integrity
    )
    if not integrity.threats and clean_feed_cnt == 0 and sentiment.stance != "neutral":
        clean_sent_score = STANCE_VAL.get(sentiment.stance, 0.0) * sentiment.confidence * 0.5

    # Combine directional signal
    directional_score = max(-1.1, min(1.1, 0.45 * quant_score + 0.35 * fund_score + 0.30 * clean_sent_score))

    # Disagreement shrinks conviction toward neutral/prior for Brier calibration
    active_dirs = [d for d in (quant_score, fund_score, clean_sent_score) if abs(d) > 0.1]
    disagreement = (
        1.0
        if len(active_dirs) >= 2 and any(d > 0 for d in active_dirs) and any(d < 0 for d in active_dirs)
        else 0.0
    )
    evidence_strength = 0.35 + 0.65 * (
        0.45 * obs_factor + 0.35 * citation_ratio + 0.20 * (1.0 - 0.5 * disagreement)
    )

    logit_out = math.log(max(1e-4, prior_out)) + evidence_strength * 1.15 * directional_score
    logit_neu = math.log(max(1e-4, prior_neu)) + (1.0 - evidence_strength) * 0.25 - 0.30 * abs(directional_score)
    logit_und = math.log(max(1e-4, prior_und)) - evidence_strength * 1.15 * directional_score

    max_logit = max(logit_out, logit_neu, logit_und)
    exp_out = math.exp(logit_out - max_logit)
    exp_neu = math.exp(logit_neu - max_logit)
    exp_und = math.exp(logit_und - max_logit)
    exp_sum = exp_out + exp_neu + exp_und
    p_out, p_neu, p_und = validate_and_normalize_probabilities(
        exp_out / exp_sum,
        exp_neu / exp_sum,
        exp_und / exp_sum,
        tolerance=0.001,
    )
    confidence = max(p_out, p_neu, p_und)

    ann_vol = float(metrics.get("annualized_volatility") or 0.22)
    horizon_vol = ann_vol * math.sqrt(max(1, horizon_days) / 252.0)
    expected_rel_return = round((p_out - p_und) * max(0.02, min(0.15, horizon_vol)), 4)

    verified_refs = [
        f"{c['document_name']}:{c['passage_id']}"
        for c in verified_claims
        if c["verification_status"] == "verified" and c.get("passage_id")
    ][:6]

    clean_note = (
        f"Clean feed drivers: {'; '.join(clean_headlines)}."
        if clean_headlines
        else "No unflagged directional feed shocks applied."
    )
    rationale = (
        f"Calibrated research forecast for {company_id} ({horizon_days}d): "
        f"Quant={quant.stance} (obs={observations}), Fundamental={fundamental.stance} "
        f"(citation_ratio={citation_ratio:.0%}), Clean Sentiment score={clean_sent_score:+.2f} "
        f"({clean_feed_cnt} clean / {excluded_cnt} excluded threat or rumour items). "
        f"Judge synthesis: {judge.final_stance}. {clean_note}"
    )
    uncertainty_note = (
        f"Empirical prior=({prior_out:.2f}/{prior_neu:.2f}/{prior_und:.2f}); "
        f"evidence_strength={evidence_strength:.2f}; excluded_untrusted_items={excluded_cnt}. "
        "Educational research probability only, not guaranteed returns or investment advice."
    )

    return {
        "prob_outperform": p_out,
        "prob_neutral": p_neu,
        "prob_underperform": p_und,
        "confidence": confidence,
        "expected_relative_return": expected_rel_return,
        "rationale": rationale,
        "supporting_evidence": verified_refs,
        "uncertainty_note": uncertainty_note,
    }
