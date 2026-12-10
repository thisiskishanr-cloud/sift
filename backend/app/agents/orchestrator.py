"""Multi-agent research orchestrator with caching, parallel agent execution, verification, and diffing."""

import asyncio
import hashlib
import json
import sqlite3
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from app.agents.fundamental import run_fundamental_agent
from app.agents.integrity import run_integrity_agent
from app.agents.judge import run_judge_agent
from app.agents.llm_client import LLMClient
from app.agents.quant import run_quant_agent
from app.agents.sentiment import run_sentiment_agent
from app.core.config import get_settings
from app.forecasting.engine import create_forecast
from app.forecasting.model import SUPPORTED_HORIZONS, forecast_company_instruments
from app.forecasting.research_forecaster import (
    apply_clean_shock_adjustment,
    synthesize_research_forecast,
)
from app.security.audit import record_audit_event
from app.security.guardrails import apply_judge_guardrails
from app.services.verification import verify_and_store_claims


def compute_company_data_fingerprint(conn: sqlite3.Connection, company_id: str) -> str:
    """Compute a deterministic fingerprint of all data relevant to company_id."""
    settings = get_settings()
    mr = conn.execute(
        "SELECT COUNT(*) AS cnt, MAX(trade_date) AS max_dt FROM market_records WHERE company_id = ?",
        (company_id,),
    ).fetchone()
    docs = conn.execute(
        "SELECT COUNT(*) AS cnt, GROUP_CONCAT(file_hash) AS hashes FROM source_documents WHERE company_id = ?",
        (company_id,),
    ).fetchone()
    feeds = conn.execute(
        "SELECT COUNT(*) AS cnt, MAX(created_at) AS max_ts FROM feed_items WHERE company_id = ? OR company_id IS NULL",
        (company_id,),
    ).fetchone()
    news = conn.execute(
        "SELECT COUNT(*) AS cnt, MAX(retrieved_at) AS max_ts FROM news_articles WHERE company_id = ?",
        (company_id,),
    ).fetchone()

    raw = json.dumps(
        {
            "company_id": company_id,
            "mr_cnt": mr["cnt"],
            "mr_max": mr["max_dt"],
            "doc_cnt": docs["cnt"],
            "doc_hashes": docs["hashes"],
            "feed_cnt": feeds["cnt"],
            "feed_max": feeds["max_ts"],
            "news_cnt": news["cnt"],
            "news_max": news["max_ts"],
            "provider": settings.llm_provider,
            "model": settings.llm_model,
        },
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _save_agent_run(
    conn: sqlite3.Connection,
    research_id: str,
    agent_name: str,
    agent_role: str,
    stance: str,
    summary: str,
    arguments: list[str],
    risks: list[str],
    metrics: dict[str, Any],
    rebuttals: list[str],
    confidence: float,
    duration_ms: int,
    ai_executed: bool,
    error_message: str | None,
) -> None:
    run_id = f"run_{uuid.uuid4().hex[:10]}"
    finding_id = f"fnd_{uuid.uuid4().hex[:10]}"
    status = "completed_with_fallback" if error_message else "completed"

    conn.execute(
        """
        INSERT INTO agent_runs
        (run_id, research_id, agent_name, agent_role, status, confidence, duration_ms, ai_executed, error_message)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (run_id, research_id, agent_name, agent_role, status, confidence, duration_ms, 1 if ai_executed else 0, error_message),
    )
    conn.execute(
        """
        INSERT INTO agent_findings
        (finding_id, run_id, research_id, agent_name, stance, summary, arguments_json, risks_json, metrics_json, rebuttals_json, confidence)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            finding_id,
            run_id,
            research_id,
            agent_name,
            stance,
            summary,
            json.dumps(arguments),
            json.dumps(risks),
            json.dumps(metrics),
            json.dumps(rebuttals),
            confidence,
        ),
    )


async def execute_research_workflow(
    conn: sqlite3.Connection,
    company_id: str,
    horizon_days: int = 30,
    force_rerun: bool = False,
    parent_research_id: str | None = None,
    llm_client: LLMClient | None = None,
) -> dict[str, Any]:
    """Run the complete 5-agent research, debate, verification, and forecasting workflow."""
    comp = conn.execute("SELECT * FROM companies WHERE company_id = ?", (company_id,)).fetchone()
    if not comp:
        raise ValueError(f"Company '{company_id}' not found.")

    fingerprint = compute_company_data_fingerprint(conn, company_id)

    if not force_rerun and not parent_research_id:
        cached = conn.execute(
            """
            SELECT research_id FROM research_sessions
            WHERE company_id = ? AND data_fingerprint = ? AND status = 'completed'
            ORDER BY created_at DESC LIMIT 1
            """,
            (company_id, fingerprint),
        ).fetchone()
        if cached:
            return {"research_id": cached["research_id"], "cached": True}

    settings = get_settings()
    client = llm_client or LLMClient(settings)
    research_id = f"res_{uuid.uuid4().hex[:12]}"

    conn.execute(
        """
        INSERT INTO research_sessions
        (research_id, company_id, status, data_fingerprint, llm_provider, llm_model, parent_research_id)
        VALUES (?, ?, 'running', ?, ?, ?, ?)
        """,
        (
            research_id,
            company_id,
            fingerprint,
            settings.llm_provider,
            settings.selected_llm_model or None,
            parent_research_id,
        ),
    )
    conn.commit()

    try:
        return await _run_research_pipeline(
            conn=conn,
            research_id=research_id,
            company_id=company_id,
            horizon_days=horizon_days,
            parent_research_id=parent_research_id,
            client=client,
        )
    except Exception:
        conn.execute(
            "UPDATE research_sessions SET status = 'failed' WHERE research_id = ?",
            (research_id,),
        )
        conn.commit()
        raise


async def _run_research_pipeline(
    *,
    conn: sqlite3.Connection,
    research_id: str,
    company_id: str,
    horizon_days: int,
    parent_research_id: str | None,
    client: LLMClient,
) -> dict[str, Any]:
    # Step 1: Run 4 independent specialist agents concurrently
    t0 = time.perf_counter()
    (quant_res, fund_res, sent_res, int_res) = await asyncio.gather(
        run_quant_agent(conn, company_id, client),
        run_fundamental_agent(conn, company_id, client),
        run_sentiment_agent(conn, company_id, client),
        run_integrity_agent(conn, company_id, client),
    )
    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    quant_out, quant_ai, quant_err = quant_res
    fund_out, fund_ai, fund_err = fund_res
    sent_out, sent_ai, sent_err = sent_res
    int_out, int_ai, int_err = int_res

    _save_agent_run(
        conn, research_id, "quant", "Quantitative Price & Benchmark Analyst",
        quant_out.stance, quant_out.summary,
        quant_out.trend_signals + quant_out.anomalies_detected,
        quant_out.risks, quant_out.metrics, [], quant_out.confidence, elapsed_ms, quant_ai, quant_err,
    )
    _save_agent_run(
        conn, research_id, "fundamental", "Financial Filings & Earnings Analyst",
        fund_out.stance, fund_out.summary,
        fund_out.strengths + fund_out.earnings_highlights,
        fund_out.weaknesses + fund_out.risks, {}, [], fund_out.confidence, elapsed_ms, fund_ai, fund_err,
    )
    _save_agent_run(
        conn, research_id, "sentiment", "Market News & Narrative Analyst",
        sent_out.stance, sent_out.summary,
        sent_out.positive_drivers + sent_out.negative_drivers,
        sent_out.contradictory_reports + sent_out.coordinated_narratives + sent_out.risks,
        {}, [], sent_out.confidence, elapsed_ms, sent_ai, sent_err,
    )
    _save_agent_run(
        conn, research_id, "integrity", "Credibility & Prompt-Injection Sentinel",
        int_out.stance, int_out.summary,
        [f"[{t.severity.upper()}] {t.title}: {t.explanation}" for t in int_out.threats] + int_out.credibility_notes,
        int_out.risks, {}, [], int_out.confidence, elapsed_ms, int_ai, int_err,
    )

    # Persist Integrity threat alerts
    for t in int_out.threats:
        conn.execute(
            """
            INSERT INTO threat_alerts
            (threat_id, research_id, company_id, threat_type, severity, title, explanation, raw_excerpt, isolated)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                f"thr_{uuid.uuid4().hex[:10]}",
                research_id,
                company_id,
                t.threat_type,
                t.severity,
                t.title,
                t.explanation,
                t.source_ref or "",
            ),
        )

    # Step 2: Independent Citation Verification Engine
    verified_claims: list[dict[str, Any]] = []
    for agent_name, claims in [
        ("quant", quant_out.claims),
        ("fundamental", fund_out.claims),
        ("sentiment", sent_out.claims),
        ("integrity", int_out.claims),
    ]:
        if claims:
            verified_claims.extend(
                verify_and_store_claims(conn, research_id, company_id, agent_name, claims)
            )

    # Step 3: Judge Agent qualitative synthesis + output guardrails
    tj = time.perf_counter()
    raw_judge_out, judge_ai, judge_err = await run_judge_agent(
        company_id, quant_out, fund_out, sent_out, int_out, verified_claims, client
    )
    judge_out, guardrail_hits = apply_judge_guardrails(raw_judge_out)
    if guardrail_hits:
        record_audit_event(
            conn,
            event_type="guardrail_sanitized_output",
            resource_type="research_session",
            resource_id=research_id,
            details={"company_id": company_id, "rules": guardrail_hits},
        )
    judge_ms = int((time.perf_counter() - tj) * 1000)

    _save_agent_run(
        conn, research_id, "judge", "Chief Research Judge & Forecaster",
        judge_out.final_stance, judge_out.final_thesis,
        [f"Bull Case: {judge_out.bull_case}", f"Bear Case: {judge_out.bear_case}"],
        judge_out.unresolved_uncertainties + judge_out.rejected_claims,
        {"qualitative_stance": judge_out.final_stance},
        judge_out.rebuttals,
        round((quant_out.confidence + fund_out.confidence + int_out.confidence) / 3.0, 3),
        judge_ms, judge_ai, judge_err,
    )

    model_forecast_results = forecast_company_instruments(company_id, connection=conn)
    requested_sessions = horizon_days * 252 / 365
    selected_horizon = min(SUPPORTED_HORIZONS, key=lambda value: abs(value - requested_sessions))
    selected_model_forecast = next(
        (
            result for result in model_forecast_results
            if result.get("horizon_sessions") == selected_horizon and result.get("status") == "available"
        ),
        None,
    )
    forecast = None
    verified_refs = [
        f"{c['document_name']}:{c['passage_id']}"
        for c in verified_claims
        if c["verification_status"] == "verified" and c.get("passage_id")
    ][:6]
    if selected_model_forecast:
        p_out, p_neu, p_und, model_rationale, _ = apply_clean_shock_adjustment(
            conn,
            company_id,
            int_out,
            selected_model_forecast["prob_rise"],
            selected_model_forecast["prob_stable"],
            selected_model_forecast["prob_fall"],
            selected_model_forecast["rationale"],
        )
        forecast = create_forecast(
            conn=conn,
            research_id=research_id,
            company_id=company_id,
            horizon_days=horizon_days,
            prob_outperform=p_out,
            prob_neutral=p_neu,
            prob_underperform=p_und,
            confidence=max(p_out, p_neu, p_und),
            rationale=model_rationale,
            supporting_evidence=verified_refs,
            expected_relative_return=None,
            uncertainty_note=(
                f"Model test Brier score: {selected_model_forecast['test_brier_score']:.4f}; "
                f"walk-forward Brier score: {selected_model_forecast['walk_forward_brier_score']:.4f}. "
                f"Target date basis: {selected_model_forecast['calendar_basis']}. "
                "Confidence is the largest class probability, not a guarantee."
            ),
        )
    else:
        research_forecast = synthesize_research_forecast(
            conn=conn,
            company_id=company_id,
            horizon_days=horizon_days,
            quant=quant_out,
            fundamental=fund_out,
            sentiment=sent_out,
            integrity=int_out,
            judge=judge_out,
            verified_claims=verified_claims,
        )
        if research_forecast is not None:
            forecast = create_forecast(
                conn=conn,
                research_id=research_id,
                company_id=company_id,
                horizon_days=horizon_days,
                prob_outperform=research_forecast["prob_outperform"],
                prob_neutral=research_forecast["prob_neutral"],
                prob_underperform=research_forecast["prob_underperform"],
                confidence=research_forecast["confidence"],
                rationale=research_forecast["rationale"],
                supporting_evidence=research_forecast["supporting_evidence"],
                expected_relative_return=research_forecast["expected_relative_return"],
                uncertainty_note=research_forecast["uncertainty_note"],
            )
        else:
            conn.execute("UPDATE forecasts SET is_active = 0 WHERE company_id = ?", (company_id,))

    # Step 4: Compute diff if this is a rerun from a parent session (e.g. Market Shock Lab)
    diff_summary: dict[str, Any] = {}
    if parent_research_id:
        prev_fc = conn.execute(
            "SELECT * FROM forecasts WHERE research_id = ? ORDER BY version DESC LIMIT 1",
            (parent_research_id,),
        ).fetchone()
        prev_threats = conn.execute(
            "SELECT COUNT(*) AS cnt FROM threat_alerts WHERE research_id = ?",
            (parent_research_id,),
        ).fetchone()
        if prev_fc and forecast:
            diff_summary = {
                "previous_research_id": parent_research_id,
                "prob_outperform_delta": round(forecast["prob_outperform"] - prev_fc["prob_outperform"], 4),
                "prob_neutral_delta": round(forecast["prob_neutral"] - prev_fc["prob_neutral"], 4),
                "prob_underperform_delta": round(forecast["prob_underperform"] - prev_fc["prob_underperform"], 4),
                "confidence_delta": round(forecast["confidence"] - prev_fc["confidence"], 4),
                "previous_threats": int(prev_threats["cnt"]) if prev_threats else 0,
                "new_threats": len(int_out.threats),
            }
        elif prev_fc:
            diff_summary = {
                "previous_research_id": parent_research_id,
                "forecast_changed_to_unavailable": True,
                "previous_threats": int(prev_threats["cnt"]) if prev_threats else 0,
                "new_threats": len(int_out.threats),
            }

    any_ai = any([quant_ai, fund_ai, sent_ai, int_ai, judge_ai])
    completed_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn.execute(
        """
        UPDATE research_sessions
        SET status = 'completed', ai_executed = ?, summary = ?, bull_thesis = ?, bear_thesis = ?,
            judge_decision = ?, diff_summary_json = ?, completed_at = ?
        WHERE research_id = ?
        """,
        (
            1 if any_ai else 0,
            judge_out.final_thesis,
            judge_out.bull_case,
            judge_out.bear_case,
            judge_out.rationale,
            json.dumps(diff_summary),
            completed_at,
            research_id,
        ),
    )

    record_audit_event(
        conn,
        event_type="research_completed",
        resource_type="research_session",
        resource_id=research_id,
        details={
            "company_id": company_id,
            "ai_executed": any_ai,
            "forecast_id": forecast["forecast_id"] if forecast else None,
            "model_forecast_statuses": [
                {
                    "horizon_sessions": item.get("horizon_sessions"),
                    "status": item.get("status", "unavailable"),
                    "reason": item.get("reason"),
                }
                for item in model_forecast_results
            ],
        },
    )
    for execution in getattr(client, "executions", []):
        error_type = execution.error.split(":", 1)[0] if execution.error else None
        conn.execute(
            """
            INSERT INTO ai_usage (
                usage_id, research_id, purpose, provider_name, model_name,
                input_tokens, output_tokens, total_tokens, elapsed_ms, cache_hit,
                succeeded, error_type, request_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"usage_{uuid.uuid4().hex[:12]}",
                research_id,
                execution.purpose or "unspecified",
                execution.provider,
                execution.model,
                execution.input_tokens,
                execution.output_tokens,
                execution.total_tokens,
                execution.elapsed_ms,
                1 if execution.cache_hit else 0,
                1 if execution.executed else 0,
                error_type,
                execution.request_hash
                or hashlib.sha256(f"{research_id}:{execution.purpose}".encode()).hexdigest(),
            ),
        )
    conn.commit()
    return {
        "research_id": research_id,
        "cached": False,
        "forecast_id": forecast["forecast_id"] if forecast else None,
        "forecast_status": "available" if forecast else "insufficient_data",
    }
