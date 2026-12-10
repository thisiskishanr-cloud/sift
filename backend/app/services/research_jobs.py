"""Persisted in-process background execution for long-running research requests."""

import json
import sqlite3
import uuid
from datetime import UTC, datetime
from typing import Any

from app.agents.orchestrator import execute_research_workflow
from app.core.logging import logger
from app.database.connection import db_session


def create_research_job(
    company_id: str,
    horizon_days: int,
    force_rerun: bool,
    parent_research_id: str | None = None,
) -> dict[str, Any]:
    job_id = f"job_{uuid.uuid4().hex[:12]}"
    request = {
        "company_id": company_id,
        "horizon_days": horizon_days,
        "force_rerun": force_rerun,
        "parent_research_id": parent_research_id,
    }
    with db_session() as conn:
        company = conn.execute(
            "SELECT 1 FROM companies WHERE company_id = ?",
            (company_id,),
        ).fetchone()
        if company is None:
            raise ValueError(f"Company '{company_id}' not found.")
        conn.execute(
            """
            INSERT INTO research_jobs(job_id, company_id, status, request_json)
            VALUES (?, ?, 'queued', ?)
            """,
            (job_id, company_id, json.dumps(request, sort_keys=True)),
        )
    return {"job_id": job_id, "status": "queued"}


async def execute_research_job(job_id: str) -> None:
    with db_session() as conn:
        job = conn.execute(
            "SELECT company_id, request_json FROM research_jobs WHERE job_id = ?",
            (job_id,),
        ).fetchone()
        if job is None:
            logger.error("Research job %s is missing from persistence.", job_id)
            return
        request = json.loads(job["request_json"])
        conn.execute(
            "UPDATE research_jobs SET status = 'running', started_at = ? WHERE job_id = ?",
            (datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"), job_id),
        )

    try:
        with db_session() as conn:
            result = await execute_research_workflow(
                conn,
                company_id=job["company_id"],
                horizon_days=request["horizon_days"],
                force_rerun=request["force_rerun"],
                parent_research_id=request.get("parent_research_id"),
            )
    except (ValueError, KeyError, TypeError, RuntimeError, OSError, sqlite3.Error) as error:
        logger.error("Research job %s failed with %s.", job_id, type(error).__name__)
        with db_session() as conn:
            conn.execute(
                """
                UPDATE research_jobs
                SET status = 'failed', error_message = ?, completed_at = ?
                WHERE job_id = ?
                """,
                (
                    "Research execution failed; consult server logs for the error category.",
                    datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
                    job_id,
                ),
            )
        return

    with db_session() as conn:
        conn.execute(
            """
            UPDATE research_jobs
            SET status = 'completed', result_json = ?, completed_at = ?
            WHERE job_id = ?
            """,
            (
                json.dumps(result, sort_keys=True),
                datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
                job_id,
            ),
        )


def get_research_job(job_id: str) -> dict[str, Any] | None:
    with db_session() as conn:
        job = conn.execute(
            """
            SELECT job_id, company_id, status, result_json, error_message,
                   created_at, started_at, completed_at
            FROM research_jobs WHERE job_id = ?
            """,
            (job_id,),
        ).fetchone()
    if job is None:
        return None
    result = dict(job)
    result["result"] = json.loads(result.pop("result_json")) if result["result_json"] else None
    return result
