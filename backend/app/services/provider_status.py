"""Persist and expose safe provider health without disclosing credentials."""

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

from app.providers.base import ProviderHealth

PROVIDER_HEALTH_MAX_AGE = timedelta(hours=24)


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def record_provider_health(
    conn: sqlite3.Connection,
    health: ProviderHealth,
    *,
    latest_data_at: str | None = None,
    latency_ms: int | None = None,
) -> None:
    checked_at = utc_now()
    conn.execute(
        """
        INSERT INTO provider_health (
            provider_name, provider_kind, status, message, last_checked_at,
            last_success_at, latest_data_at, feed_type, latency_ms, details_json, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '{}', ?)
        ON CONFLICT(provider_name) DO UPDATE SET
            provider_kind = excluded.provider_kind,
            status = excluded.status,
            message = excluded.message,
            last_checked_at = excluded.last_checked_at,
            last_success_at = CASE
                WHEN excluded.status = 'available' THEN excluded.last_checked_at
                ELSE provider_health.last_success_at
            END,
            latest_data_at = COALESCE(excluded.latest_data_at, provider_health.latest_data_at),
            feed_type = excluded.feed_type,
            latency_ms = excluded.latency_ms,
            updated_at = excluded.updated_at
        """,
        (
            health.provider_name,
            health.provider_kind,
            health.status,
            health.message,
            checked_at,
            checked_at if health.status == "available" else None,
            latest_data_at or health.latest_data_at,
            health.feed_type,
            latency_ms,
            checked_at,
        ),
    )


def list_provider_health(conn: sqlite3.Connection, defaults: list[ProviderHealth]) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT provider_name, provider_kind, status, message, last_checked_at,
               last_success_at, latest_data_at, feed_type, latency_ms
        FROM provider_health
        ORDER BY provider_name
        """
    ).fetchall()
    checked_now = datetime.now(UTC)
    recorded = {row["provider_name"]: dict(row) for row in rows}
    for item in recorded.values():
        if item["status"] not in {"available", "unavailable", "degraded"}:
            continue
        checked_at = item.get("last_checked_at")
        try:
            parsed_checked_at = datetime.fromisoformat(checked_at) if checked_at else None
        except ValueError:
            parsed_checked_at = None
        is_stale = parsed_checked_at is None or (
            checked_now - parsed_checked_at.astimezone(UTC) > PROVIDER_HEALTH_MAX_AGE
        )
        if is_stale:
            item["status"] = "not_tested"
            item["message"] = (
                "The last provider check is older than 24 hours; current availability is unverified."
            )
    for default in defaults:
        recorded.setdefault(
            default.provider_name,
            {
                "provider_name": default.provider_name,
                "provider_kind": default.provider_kind,
                "status": default.status,
                "message": default.message,
                "last_checked_at": None,
                "last_success_at": None,
                "latest_data_at": default.latest_data_at,
                "feed_type": default.feed_type,
                "latency_ms": None,
            },
        )
    return sorted(recorded.values(), key=lambda item: item["provider_name"])


def encode_details(details: dict[str, Any]) -> str:
    """Serialize only explicitly selected, non-secret provider health details."""
    return json.dumps(details, sort_keys=True, separators=(",", ":"))
