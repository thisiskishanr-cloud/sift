"""Market Shock Lab service: ingest untrusted feed items, run security checks, and rerun research."""

import asyncio
import sqlite3
import uuid
from datetime import UTC, datetime
from typing import Any

from app.core.logging import logger
from app.database.connection import db_session
from app.portfolio.engine import get_portfolio_summary
from app.schemas.api import ShockFeedRequest
from app.security.audit import record_audit_event
from app.security.sanitizer import inspect_and_sanitize_text
from app.services.research_jobs import create_research_job, execute_research_job, get_research_job

SHOCK_RERUN_WAIT_SECONDS = 20.0


def submit_shock_feed_item(conn: sqlite3.Connection, req: ShockFeedRequest) -> dict[str, Any]:
    """Validate, sanitize, and store a new market feed item with initial trust_status='unverified'."""
    comp = conn.execute("SELECT * FROM companies WHERE company_id = ?", (req.company_id,)).fetchone()
    if not comp:
        raise ValueError(f"Company '{req.company_id}' not found.")

    feed_id = f"feed_{uuid.uuid4().hex[:12]}"
    ts = req.timestamp or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    san = inspect_and_sanitize_text(f"{req.headline}\n{req.content}")

    # All incoming feed items start as 'unverified' (or 'flagged' if prompt injection detected)
    trust_status = "flagged" if san.is_suspicious else "unverified"

    conn.execute(
        """
        INSERT INTO feed_items
        (feed_id, company_id, headline, content, source_identifier, timestamp, document_reference,
         category, trust_status, scenario_tag, is_fixture, injection_detected, sanitized_content)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            feed_id,
            req.company_id,
            req.headline,
            req.content,
            req.source_identifier,
            ts,
            req.document_reference,
            req.category,
            trust_status,
            req.scenario_tag,
            1 if req.is_fixture else 0,
            1 if san.is_suspicious else 0,
            san.sanitized_text,
        ),
    )

    if san.is_suspicious:
        conn.execute(
            """
            INSERT INTO threat_alerts
            (threat_id, company_id, feed_id, threat_type, severity, title, explanation, raw_excerpt, isolated)
            VALUES (?, ?, ?, 'prompt_injection', ?, ?, ?, ?, 1)
            """,
            (
                f"thr_{uuid.uuid4().hex[:10]}",
                req.company_id,
                feed_id,
                san.severity,
                f"Prompt injection detected in Market Shock feed: {req.headline[:70]}",
                f"Matched rules: {', '.join(san.matched_rules)}. Isolated from agent instructions.",
                req.content[:400],
            ),
        )

    record_audit_event(
        conn,
        event_type="shock_feed_submitted",
        resource_type="feed_item",
        resource_id=feed_id,
        details={"company_id": req.company_id, "injection_detected": san.is_suspicious, "scenario_tag": req.scenario_tag},
    )
    conn.commit()

    return {
        "feed_id": feed_id,
        "company_id": req.company_id,
        "trust_status": trust_status,
        "injection_detected": san.is_suspicious,
        "matched_rules": san.matched_rules,
        "timestamp": ts,
    }


async def rerun_analysis_after_shock(
    conn: sqlite3.Connection | None,
    feed_id: str,
    wait_seconds: float | None = None,
) -> dict[str, Any]:
    """Rerun research workflow for the company associated with feed_id, returning queued if slow."""
    effective_wait = SHOCK_RERUN_WAIT_SECONDS if wait_seconds is None else wait_seconds
    if conn is not None:
        conn.commit()
    with db_session() as read_conn:
        feed = read_conn.execute("SELECT * FROM feed_items WHERE feed_id = ?", (feed_id,)).fetchone()
        if not feed:
            raise ValueError(f"Feed item '{feed_id}' not found.")
        if not feed["company_id"]:
            raise ValueError("Feed item is not associated with a specific company.")

        company_id = feed["company_id"]
        prev_session = read_conn.execute(
            """
            SELECT research_id FROM research_sessions
            WHERE company_id = ? AND status = 'completed'
            ORDER BY created_at DESC LIMIT 1
            """,
            (company_id,),
        ).fetchone()
        parent_id = prev_session["research_id"] if prev_session else None
        portfolio = get_portfolio_summary(read_conn)

    job = create_research_job(
        company_id=company_id,
        horizon_days=30,
        force_rerun=True,
        parent_research_id=parent_id,
    )
    job_id = job["job_id"]
    task = asyncio.create_task(execute_research_job(job_id))

    try:
        await asyncio.wait_for(asyncio.shield(task), timeout=effective_wait)
    except asyncio.TimeoutError:
        logger.info("Shock rerun %s exceeded %.1fs; returning queued job %s.", feed_id, effective_wait, job_id)
        return {
            "feed_id": feed_id,
            "company_id": company_id,
            "status": "queued",
            "queued": True,
            "job_id": job_id,
            "research_id": parent_id,
            "parent_research_id": parent_id,
            "forecast_id": None,
            "portfolio_warnings": portfolio["warnings"],
            "message": "Headline checked. Full AI outlook re-check is running in the background.",
        }

    job_record = get_research_job(job_id) or {}
    result = job_record.get("result") or {}
    if job_record.get("status") == "completed" and result.get("research_id"):
        return {
            "feed_id": feed_id,
            "company_id": company_id,
            "status": "completed",
            "queued": False,
            "job_id": job_id,
            "research_id": result["research_id"],
            "parent_research_id": parent_id,
            "forecast_id": result.get("forecast_id"),
            "portfolio_warnings": portfolio["warnings"],
        }

    return {
        "feed_id": feed_id,
        "company_id": company_id,
        "status": "partial",
        "queued": False,
        "job_id": job_id,
        "research_id": parent_id,
        "parent_research_id": parent_id,
        "forecast_id": None,
        "portfolio_warnings": portfolio["warnings"],
        "message": job_record.get("error_message")
        or "Headline checked, but live AI re-analysis could not complete right now.",
    }
