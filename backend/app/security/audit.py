"""Audit event logging for sensitive or state-changing operations."""

import json
import sqlite3
from typing import Any


def record_audit_event(
    conn: sqlite3.Connection,
    event_type: str,
    resource_type: str,
    resource_id: str | None = None,
    actor: str = "system",
    details: dict[str, Any] | None = None,
) -> None:
    """Persist an audit event inside the current database transaction."""
    conn.execute(
        """
        INSERT INTO audit_events (event_type, actor, resource_type, resource_id, details_json)
        VALUES (?, ?, ?, ?, ?)
        """,
        (event_type, actor, resource_type, resource_id, json.dumps(details or {})),
    )
