"""Persisted, quota-aware market-data synchronization and lookup services."""

import hashlib
import uuid
from collections import defaultdict
from datetime import UTC, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.core.config import get_settings
from app.database.connection import db_session
from app.providers.base import ProviderError, ProviderHealth
from app.providers.market import AlphaVantageMarketProvider, official_market_providers
from app.services.market_analysis import compute_market_indicators
from app.services.provider_status import record_provider_health, utc_now

MARKET_CACHE_SECONDS = 6 * 60 * 60
ALPHA_QUOTA_WINDOW = timedelta(hours=24)


def _parse_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed.astimezone(UTC)


def _market_provider_defaults() -> list[ProviderHealth]:
    provider = AlphaVantageMarketProvider()
    return [item.health() for item in official_market_providers()] + [provider.health()]


def provider_health_defaults() -> list[ProviderHealth]:
    return _market_provider_defaults()


def _consume_alpha_vantage_quota(limit: int) -> None:
    """Apply a conservative rolling 24-hour cap before calling the external API."""
    now = datetime.now(UTC)
    requested_at = utc_now()
    cutoff = (now - ALPHA_QUOTA_WINDOW).isoformat(timespec="seconds").replace("+00:00", "Z")
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        count = conn.execute(
            """
            SELECT COUNT(*) AS count FROM provider_request_events
            WHERE provider_name = 'alpha_vantage' AND requested_at >= ?
            """,
            (cutoff,),
        ).fetchone()["count"]
        if int(count) >= limit:
            raise ProviderError(
                "local_quota_limit",
                "Alpha Vantage local rolling 24-hour request limit reached.",
            )
        conn.execute(
            """
            INSERT INTO provider_request_events(request_id, provider_name, requested_at)
            VALUES (?, 'alpha_vantage', ?)
            """,
            (f"request_{uuid.uuid4().hex[:16]}", requested_at),
        )


def _store_provider_failure(error: ProviderError, instrument_id: str) -> None:
    provider = AlphaVantageMarketProvider()
    status = (
        "credentials_required"
        if error.code == "credentials_required"
        else "unavailable"
        if error.code in {"timeout", "network_error", "http_error"}
        else "degraded"
    )
    with db_session() as conn:
        record_provider_health(
            conn,
            ProviderHealth(
                provider_name=provider.provider_name,
                provider_kind="supplementary_market_data",
                status=status,
                message=str(error),
            ),
        )
        conn.execute(
            """
            INSERT INTO provider_sync_state(
                provider_name, resource_key, last_synced_at, status, error_type
            ) VALUES ('alpha_vantage', ?, ?, ?, ?)
            ON CONFLICT(provider_name, resource_key) DO UPDATE SET
                last_synced_at = excluded.last_synced_at,
                status = excluded.status,
                error_type = excluded.error_type
            """,
            (instrument_id, utc_now(), status, error.code),
        )


async def sync_market_instrument(instrument_id: str, *, force: bool = False) -> dict[str, Any]:
    settings = get_settings()
    provider = AlphaVantageMarketProvider()
    with db_session() as conn:
        instrument = conn.execute(
            """
            SELECT instrument_id, company_id, exchange, symbol, company_name,
                   alpha_vantage_symbol, mapping_source, mapping_verified
            FROM market_instruments WHERE instrument_id = ?
            """,
            (instrument_id,),
        ).fetchone()
        if instrument is None:
            raise ValueError("Instrument not found.")
        cached = conn.execute(
            """
            SELECT COUNT(*) AS count, MAX(retrieved_at) AS latest_retrieved_at,
                   MAX(trade_date) AS latest_trade_date
            FROM market_bars
            WHERE instrument_id = ? AND provider_name = 'alpha_vantage'
            """,
            (instrument_id,),
        ).fetchone()

    if not provider.api_key.strip():
        error = ProviderError("credentials_required", "Alpha Vantage API key is not configured.")
        _store_provider_failure(error, instrument_id)
        raise error
    if not instrument["alpha_vantage_symbol"]:
        error = ProviderError(
            "symbol_mapping_required",
            "No explicitly validated Alpha Vantage symbol is configured for this exchange listing.",
        )
        _store_provider_failure(error, instrument_id)
        raise error
    if not force:
        latest_retrieved = _parse_utc(cached["latest_retrieved_at"])
        if (
            int(cached["count"]) > 0
            and latest_retrieved is not None
            and (datetime.now(UTC) - latest_retrieved).total_seconds() < MARKET_CACHE_SECONDS
        ):
            return {
                "status": "available",
                "cached": True,
                "provider": provider.provider_name,
                "feed_type": "historical",
                "latest_trade_date": cached["latest_trade_date"],
                "mapping_verified": bool(instrument["mapping_verified"]),
                "bars_imported": 0,
            }

    try:
        _consume_alpha_vantage_quota(settings.alpha_vantage_daily_limit)
        bars = await provider.fetch_daily_bars(instrument["alpha_vantage_symbol"])
    except ProviderError as error:
        _store_provider_failure(error, instrument_id)
        raise

    if not bars:
        error = ProviderError("no_market_data", "Provider returned no daily bars.")
        _store_provider_failure(error, instrument_id)
        raise error

    retrieved_at = utc_now()
    latest_data_at = max(bar.source_timestamp or bar.trade_date for bar in bars)
    with db_session() as conn:
        for bar in bars:
            conn.execute(
                """
                INSERT INTO market_bars (
                    instrument_id, interval, trade_date, open_price, high_price, low_price,
                    close_price, adjusted_close, volume, provider_name, source_timestamp,
                    retrieved_at, feed_type, is_fixture
                ) VALUES (?, '1d', ?, ?, ?, ?, ?, ?, ?, 'alpha_vantage', ?, ?, 'historical', 0)
                ON CONFLICT(instrument_id, interval, trade_date, provider_name) DO UPDATE SET
                    open_price = excluded.open_price,
                    high_price = excluded.high_price,
                    low_price = excluded.low_price,
                    close_price = excluded.close_price,
                    adjusted_close = excluded.adjusted_close,
                    volume = excluded.volume,
                    source_timestamp = excluded.source_timestamp,
                    retrieved_at = excluded.retrieved_at,
                    feed_type = excluded.feed_type,
                    is_fixture = 0
                """,
                (
                    instrument_id,
                    bar.trade_date,
                    bar.open_price,
                    bar.high_price,
                    bar.low_price,
                    bar.close_price,
                    bar.adjusted_close,
                    bar.volume,
                    bar.source_timestamp,
                    retrieved_at,
                ),
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO market_records (
                    company_id, trade_date, open_price, high_price, low_price,
                    close_price, volume, benchmark_close, is_fixture
                ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 0)
                """,
                (
                    instrument["company_id"],
                    bar.trade_date,
                    bar.open_price,
                    bar.high_price,
                    bar.low_price,
                    bar.close_price,
                    bar.volume,
                ),
            )
        record_provider_health(
            conn,
            ProviderHealth(
                provider_name=provider.provider_name,
                provider_kind="supplementary_market_data",
                status="available",
                message="Historical daily OHLCV retrieved; this feed is not live or delayed.",
                feed_type="historical",
                latest_data_at=latest_data_at,
            ),
            latest_data_at=latest_data_at,
        )
        conn.execute(
            """
            INSERT INTO provider_sync_state(
                provider_name, resource_key, last_synced_at, last_success_at,
                latest_data_at, status, error_type
            ) VALUES ('alpha_vantage', ?, ?, ?, ?, 'available', NULL)
            ON CONFLICT(provider_name, resource_key) DO UPDATE SET
                last_synced_at = excluded.last_synced_at,
                last_success_at = excluded.last_success_at,
                latest_data_at = excluded.latest_data_at,
                status = 'available',
                error_type = NULL
            """,
            (instrument_id, retrieved_at, retrieved_at, latest_data_at),
        )

    return {
        "status": "available",
        "cached": False,
        "provider": provider.provider_name,
        "feed_type": "historical",
        "latest_trade_date": max(bar.trade_date for bar in bars),
        "mapping_verified": bool(instrument["mapping_verified"]),
        "bars_imported": len(bars),
    }


def get_instrument_market_data(instrument_id: str, *, limit: int = 500) -> dict[str, Any]:
    safe_limit = min(max(limit, 1), 2000)
    with db_session() as conn:
        instrument = conn.execute(
            """
            SELECT i.instrument_id, i.company_id, i.exchange, i.symbol, i.company_name,
                   i.isin, i.currency, i.mapping_source, i.mapping_verified,
                   c.sector
            FROM market_instruments i
            JOIN companies c ON c.company_id = i.company_id
            WHERE i.instrument_id = ?
            """,
            (instrument_id,),
        ).fetchone()
        if instrument is None:
            raise ValueError("Instrument not found.")
        bars = conn.execute(
            """
            SELECT trade_date, open_price, high_price, low_price, close_price,
                   adjusted_close, volume, provider_name, source_timestamp,
                   retrieved_at, feed_type, is_fixture
            FROM market_bars
            WHERE instrument_id = ? AND interval = '1d' AND is_fixture = 0
            ORDER BY trade_date DESC LIMIT ?
            """,
            (instrument_id, safe_limit),
        ).fetchall()
    return {
        "instrument": dict(instrument),
        "bars": [dict(row) for row in reversed(bars)],
        "latest_bar": dict(bars[0]) if bars else None,
        "feed_type": bars[0]["feed_type"] if bars else "unavailable",
        "source_timestamp": bars[0]["source_timestamp"] if bars else None,
        "retrieved_at": bars[0]["retrieved_at"] if bars else None,
        "indicators": compute_market_indicators([dict(row) for row in reversed(bars)]),
    }


def list_indian_instruments(search: str | None = None, *, limit: int = 50) -> list[dict[str, Any]]:
    safe_limit = min(max(limit, 1), 100)
    with db_session() as conn:
        if search and search.strip():
            like = f"%{search.strip()[:80]}%"
            rows = conn.execute(
                """
                SELECT i.instrument_id, i.company_id, i.exchange, i.symbol, i.company_name,
                       i.isin, i.currency, i.mapping_source, i.mapping_verified, i.is_primary,
                       c.sector,
                       (SELECT MAX(trade_date) FROM market_bars b
                        WHERE b.instrument_id = i.instrument_id AND b.is_fixture = 0) AS latest_trade_date
                FROM market_instruments i
                JOIN companies c ON c.company_id = i.company_id
                WHERE i.symbol LIKE ? OR i.company_name LIKE ? OR c.code LIKE ?
                ORDER BY i.is_primary DESC, i.company_name COLLATE NOCASE
                LIMIT ?
                """,
                (like, like, like, safe_limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT i.instrument_id, i.company_id, i.exchange, i.symbol, i.company_name,
                       i.isin, i.currency, i.mapping_source, i.mapping_verified, i.is_primary,
                       c.sector,
                       (SELECT MAX(trade_date) FROM market_bars b
                        WHERE b.instrument_id = i.instrument_id AND b.is_fixture = 0) AS latest_trade_date
                FROM market_instruments i
                JOIN companies c ON c.company_id = i.company_id
                ORDER BY i.is_primary DESC, i.company_name COLLATE NOCASE
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
    return [dict(row) for row in rows]


def market_overview() -> dict[str, Any]:
    checked_at = datetime.now(ZoneInfo("Asia/Kolkata"))
    with db_session() as conn:
        indices = conn.execute(
            """
            SELECT i.index_code, i.exchange, i.trade_date, i.close_value,
                   i.provider_name, i.source_timestamp, i.retrieved_at, i.feed_type
            FROM index_bars i
            JOIN (
                SELECT index_code, exchange, MAX(trade_date) AS latest_date
                FROM index_bars GROUP BY index_code, exchange
            ) latest
              ON latest.index_code = i.index_code
             AND latest.exchange = i.exchange
             AND latest.latest_date = i.trade_date
            ORDER BY i.exchange, i.index_code
            """
        ).fetchall()
        instruments_count = conn.execute(
            "SELECT COUNT(*) AS count FROM market_instruments"
        ).fetchone()["count"]
        latest_bar = conn.execute(
            """
            SELECT i.company_name, i.exchange, i.symbol, b.trade_date, b.close_price,
                   b.provider_name, b.source_timestamp, b.retrieved_at, b.feed_type
            FROM market_bars b JOIN market_instruments i ON i.instrument_id = b.instrument_id
            WHERE b.is_fixture = 0
            ORDER BY b.trade_date DESC, b.retrieved_at DESC LIMIT 1
            """
        ).fetchone()
        sector_rows = conn.execute(
            """
            WITH ranked_bars AS (
                SELECT c.sector, i.instrument_id, b.trade_date, b.close_price,
                       ROW_NUMBER() OVER (
                           PARTITION BY i.instrument_id
                           ORDER BY b.trade_date DESC, b.retrieved_at DESC
                       ) AS day_rank
                FROM market_bars b
                JOIN market_instruments i ON i.instrument_id = b.instrument_id
                JOIN companies c ON c.company_id = i.company_id
                WHERE b.is_fixture = 0
                  AND b.feed_type IN ('live', 'delayed', 'historical')
            )
            SELECT sector, instrument_id,
                   MAX(CASE WHEN day_rank = 1 THEN close_price END) AS latest_close,
                   MAX(CASE WHEN day_rank = 2 THEN close_price END) AS previous_close,
                   MAX(CASE WHEN day_rank = 1 THEN trade_date END) AS latest_trade_date
            FROM ranked_bars
            WHERE day_rank <= 2
            GROUP BY sector, instrument_id
            """
        ).fetchall()
        market_sessions = []
        for exchange in ("NSE", "BSE"):
            calendar = conn.execute(
                """
                SELECT source_url FROM exchange_calendar_imports
                WHERE exchange = ? AND calendar_year = ?
                """,
                (exchange, checked_at.year),
            ).fetchone()
            holiday = (
                conn.execute(
                    """
                    SELECT holiday_name, source_url FROM exchange_holidays
                    WHERE exchange = ? AND holiday_date = ?
                    """,
                    (exchange, checked_at.date().isoformat()),
                ).fetchone()
                if calendar
                else None
            )
            if checked_at.weekday() >= 5:
                session_status, is_open = "closed_weekend", False
            elif not calendar:
                session_status, is_open = "calendar_unverified", None
            elif holiday:
                session_status, is_open = "closed_holiday", False
            else:
                current_time = checked_at.time().replace(tzinfo=None)
                is_open = time(9, 15) <= current_time < time(15, 30)
                session_status = "open" if is_open else "closed_outside_session"
            market_sessions.append(
                {
                    "exchange": exchange,
                    "status": session_status,
                    "is_open": is_open,
                    "timezone": "Asia/Kolkata",
                    "checked_at": checked_at.isoformat(timespec="seconds"),
                    "calendar_verified": bool(calendar),
                    "calendar_year": checked_at.year if calendar else None,
                    "calendar_source": (
                        holiday["source_url"] if holiday else calendar["source_url"] if calendar else None
                    ),
                    "holiday_name": holiday["holiday_name"] if holiday else None,
                }
            )
    sector_totals: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"return_sum": 0.0, "instrument_count": 0, "latest_trade_date": None}
    )
    for row in sector_rows:
        if row["latest_close"] is None or row["previous_close"] in (None, 0):
            continue
        sector = sector_totals[row["sector"]]
        sector["return_sum"] += row["latest_close"] / row["previous_close"] - 1.0
        sector["instrument_count"] += 1
        if (
            sector["latest_trade_date"] is None
            or row["latest_trade_date"] > sector["latest_trade_date"]
        ):
            sector["latest_trade_date"] = row["latest_trade_date"]
    sector_performance = [
        {
            "sector": sector,
            "average_daily_return": round(values["return_sum"] / values["instrument_count"], 6),
            "instrument_count": values["instrument_count"],
            "latest_trade_date": values["latest_trade_date"],
        }
        for sector, values in sorted(sector_totals.items())
        if values["instrument_count"]
    ]
    return {
        "market": "India",
        "currency": "INR",
        "timezone": "Asia/Kolkata",
        "instruments_count": instruments_count,
        "indices": [dict(row) for row in indices],
        "latest_stock_bar": dict(latest_bar) if latest_bar else None,
        "sector_performance": sector_performance,
        "market_sessions": market_sessions,
        "feed_type": latest_bar["feed_type"] if latest_bar else "unavailable",
        "message": (
            "No market bars are stored yet."
            if latest_bar is None
            else "Displayed prices are historical/delayed according to their recorded source status."
        ),
    }


def make_instrument_id(exchange: str, symbol: str, isin: str | None) -> str:
    identity = isin or f"{exchange}:{symbol}"
    digest = hashlib.sha256(identity.upper().encode("utf-8")).hexdigest()[:20]
    return f"ins_{digest}"


def register_market_instrument(
    *,
    company_code: str,
    exchange: str,
    symbol: str,
    company_name: str,
    sector: str,
    isin: str | None,
    alpha_vantage_symbol: str | None,
    mapping_source: str,
    aliases: list[str],
    is_primary: bool,
) -> dict[str, Any]:
    """Store an operator-provided exchange mapping without claiming verification."""
    code = company_code.strip().upper()
    symbol = symbol.strip().upper()
    company_name = " ".join(company_name.split())
    instrument_id = make_instrument_id(exchange, symbol, isin)
    with db_session() as conn:
        company = None
        if isin:
            company = conn.execute(
                "SELECT c.company_id, c.code FROM market_instruments i JOIN companies c USING(company_id) WHERE i.isin = ? LIMIT 1",
                (isin.upper(),),
            ).fetchone()
        if company is None:
            company = conn.execute(
                "SELECT company_id, code FROM companies WHERE code = ?",
                (code,),
            ).fetchone()
        if company is None:
            company_id = code
            conn.execute(
                """
                INSERT INTO companies(
                    company_id, code, sector, description, data_source, is_fixture
                ) VALUES (?, ?, ?, ?, 'manual_exchange_mapping', 0)
                """,
                (company_id, code, sector, company_name),
            )
        else:
            company_id = company["company_id"]
            conn.execute(
                """
                UPDATE companies
                SET sector = ?, description = ?, data_source = 'manual_exchange_mapping'
                WHERE company_id = ? AND (description = '' OR description LIKE 'Anonymised entity %')
                """,
                (sector, company_name, company_id),
            )

        existing = conn.execute(
            "SELECT instrument_id FROM market_instruments WHERE exchange = ? AND symbol = ?",
            (exchange, symbol),
        ).fetchone()
        if existing:
            instrument_id = existing["instrument_id"]
            conn.execute(
                """
                UPDATE market_instruments
                SET company_id = ?, company_name = ?, isin = ?, alpha_vantage_symbol = ?,
                    currency = 'INR', mapping_source = ?, mapping_verified = 0,
                    is_primary = ?, updated_at = ?
                WHERE instrument_id = ?
                """,
                (
                    company_id,
                    company_name,
                    isin.upper() if isin else None,
                    alpha_vantage_symbol.strip() if alpha_vantage_symbol else None,
                    mapping_source,
                    1 if is_primary else 0,
                    utc_now(),
                    instrument_id,
                ),
            )
        else:
            conn.execute(
                """
                INSERT INTO market_instruments(
                    instrument_id, company_id, exchange, symbol, company_name, isin,
                    alpha_vantage_symbol, mapping_source, mapping_verified, is_primary
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    instrument_id,
                    company_id,
                    exchange,
                    symbol,
                    company_name,
                    isin.upper() if isin else None,
                    alpha_vantage_symbol.strip() if alpha_vantage_symbol else None,
                    mapping_source,
                    1 if is_primary else 0,
                ),
            )

        all_aliases = {company_name, code, symbol, *(alias.strip() for alias in aliases if alias.strip())}
        for alias in all_aliases:
            conn.execute(
                """
                INSERT OR IGNORE INTO company_aliases(
                    company_id, alias, alias_type, source_name, verified
                ) VALUES (?, ?, 'name', ?, 0)
                """,
                (company_id, alias[:160], mapping_source),
            )

    return {
        "instrument_id": instrument_id,
        "company_id": company_id,
        "exchange": exchange,
        "symbol": symbol,
        "company_name": company_name,
        "currency": "INR",
        "mapping_source": mapping_source,
        "mapping_verified": False,
        "alpha_vantage_symbol_configured": bool(alpha_vantage_symbol),
        "message": "Mapping is user-supplied and has not been independently verified by SIFT.",
    }
