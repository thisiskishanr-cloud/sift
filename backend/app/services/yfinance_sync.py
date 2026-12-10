"""Live Indian NSE market data ingestion via yfinance (Yahoo Finance)."""

import hashlib
import json
import math
import sqlite3
import uuid
from datetime import UTC, datetime
from typing import Any

import yfinance as yf

from app.core.config import get_settings
from app.core.logging import logger
from app.database.connection import db_session
from app.ingestion.parser import chunk_text_into_passages
from app.providers.base import ProviderError, ProviderHealth
from app.security.audit import record_audit_event
from app.security.sanitizer import inspect_and_sanitize_text
from app.services.market_data import make_instrument_id
from app.services.provider_status import record_provider_health, utc_now

DEFAULT_NSE_TICKERS: tuple[str, ...] = (
    "RELIANCE.NS",
    "TCS.NS",
    "HDFCBANK.NS",
    "INFY.NS",
    "ICICIBANK.NS",
    "BHARTIARTL.NS",
    "SBIN.NS",
    "ITC.NS",
    "LT.NS",
    "SUNPHARMA.NS",
)

INDIAN_INDEX_SYMBOLS: tuple[tuple[str, str, str], ...] = (
    ("^NSEI", "NIFTY 50", "NSE"),
    ("^BSESN", "SENSEX", "BSE"),
    ("^NSEBANK", "BANK NIFTY", "NSE"),
    ("NIFTY_MIDCAP_100.NS", "NIFTY MIDCAP 100", "NSE"),
)


def _clean_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        num = float(value)
        return None if math.isnan(num) or math.isinf(num) else num
    except (TypeError, ValueError):
        return None


def _market_cap_bucket(market_cap: float | None) -> str:
    if market_cap is None:
        return "UNKNOWN"
    # Indian INR thresholds (~20,000 Cr = 2e11, ~5,000 Cr = 5e10)
    if market_cap >= 2e11:
        return "LARGE_CAP"
    if market_cap >= 5e10:
        return "MID_CAP"
    return "SMALL_CAP"


def _upsert_company_and_instrument(
    conn: sqlite3.Connection,
    *,
    symbol_base: str,
    company_name: str,
    sector: str,
    cap_bucket: str,
    description: str,
) -> str:
    instrument_id = make_instrument_id("NSE", symbol_base, None)
    existing = conn.execute(
        "SELECT company_id FROM companies WHERE company_id = ? OR code = ?",
        (symbol_base, symbol_base),
    ).fetchone()
    if existing:
        company_id = existing["company_id"]
        conn.execute(
            """
            UPDATE companies
            SET sector = ?, market_cap_bucket = ?, description = ?, data_source = 'yfinance', is_fixture = 0
            WHERE company_id = ?
            """,
            (sector, cap_bucket, description, company_id),
        )
    else:
        company_id = symbol_base
        conn.execute(
            """
            INSERT INTO companies (company_id, code, sector, market_cap_bucket, description, data_source, is_fixture)
            VALUES (?, ?, ?, ?, ?, 'yfinance', 0)
            """,
            (company_id, symbol_base, sector, cap_bucket, description),
        )

    conn.execute(
        """
        INSERT INTO market_instruments (
            instrument_id, company_id, exchange, symbol, company_name,
            alpha_vantage_symbol, currency, mapping_source, mapping_verified, is_primary
        ) VALUES (?, ?, 'NSE', ?, ?, ?, 'INR', 'https://www.nseindia.com', 1, 1)
        ON CONFLICT(exchange, symbol) DO UPDATE SET
            company_name = excluded.company_name,
            mapping_source = excluded.mapping_source,
            mapping_verified = 1,
            updated_at = datetime('now')
        """,
        (instrument_id, company_id, symbol_base, company_name, f"{symbol_base}.NS"),
    )
    return instrument_id


def _store_fundamental_snapshot(
    conn: sqlite3.Connection,
    *,
    company_id: str,
    ticker_symbol: str,
    company_name: str,
    sector: str,
    info: dict[str, Any],
    latest_date: str,
    latest_close: float,
) -> int:
    lines: list[str] = [
        f"{company_name} ({ticker_symbol}) — NSE Fundamental & Market Snapshot as of {latest_date}.",
        f"Sector: {sector}. Latest NSE close price: INR {latest_close:.2f}.",
    ]
    metric_parts: list[str] = []
    for key, label, fmt in (
        ("marketCap", "Market Cap (INR)", lambda v: f"{v:,.0f}"),
        ("trailingPE", "Trailing P/E", lambda v: f"{v:.2f}"),
        ("forwardPE", "Forward P/E", lambda v: f"{v:.2f}"),
        ("priceToBook", "Price/Book", lambda v: f"{v:.2f}"),
        ("returnOnEquity", "ROE", lambda v: f"{v:.1%}"),
        ("profitMargins", "Profit Margin", lambda v: f"{v:.1%}"),
        ("revenueGrowth", "Revenue Growth", lambda v: f"{v:.1%}"),
        ("debtToEquity", "Debt/Equity", lambda v: f"{v:.2f}"),
        ("fiftyTwoWeekHigh", "52W High (INR)", lambda v: f"{v:.2f}"),
        ("fiftyTwoWeekLow", "52W Low (INR)", lambda v: f"{v:.2f}"),
    ):
        val = _clean_float(info.get(key))
        if val is not None:
            metric_parts.append(f"{label}: {fmt(val)}")
    if metric_parts:
        lines.append("Key reported metrics from Yahoo Finance (yfinance): " + "; ".join(metric_parts) + ".")

    summary = (info.get("longBusinessSummary") or "").strip()
    if summary:
        lines.append(f"Business Overview: {summary[:1400]}")

    full_text = "\n\n".join(lines)
    doc_hash = hashlib.sha256(full_text.encode("utf-8")).hexdigest()
    doc_id = f"doc_{doc_hash[:12]}"
    existing = conn.execute("SELECT document_id FROM source_documents WHERE document_id = ?", (doc_id,)).fetchone()
    if existing:
        return 0

    conn.execute(
        """
        INSERT INTO source_documents
        (document_id, company_id, title, doc_type, source_name, published_at, file_hash, is_fixture, metadata_json)
        VALUES (?, ?, ?, 'fundamental_snapshot', 'yfinance', ?, ?, 0, ?)
        """,
        (
            doc_id,
            company_id,
            f"{company_id} NSE Fundamental Snapshot ({latest_date})",
            latest_date,
            doc_hash,
            json.dumps({"ticker": ticker_symbol, "provider": "yfinance"}),
        ),
    )
    passages = chunk_text_into_passages(full_text)
    for p in passages:
        conn.execute(
            """
            INSERT OR IGNORE INTO document_passages
            (passage_id, document_id, company_id, page_number, section_label, passage_index, content, content_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"{doc_id}::p{p.passage_index}",
                doc_id,
                company_id,
                p.page_number,
                p.section_label,
                p.passage_index,
                p.content,
                p.content_hash,
            ),
        )
    return len(passages)


def _store_yfinance_news(
    conn: sqlite3.Connection,
    *,
    company_id: str,
    news_items: list[dict[str, Any]],
) -> int:
    stored = 0
    for item in news_items[:6]:
        content_obj = item.get("content") if isinstance(item.get("content"), dict) else item
        title = (content_obj.get("title") or item.get("title") or "").strip()
        summary = (content_obj.get("summary") or content_obj.get("description") or title).strip()
        if not title:
            continue
        provider_obj = content_obj.get("provider") if isinstance(content_obj.get("provider"), dict) else {}
        publisher = str(provider_obj.get("displayName") or item.get("publisher") or "Yahoo Finance News")
        pub_ts = (
            content_obj.get("pubDate")
            or item.get("providerPublishTime")
            or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        )
        if isinstance(pub_ts, (int, float)):
            pub_ts = datetime.fromtimestamp(float(pub_ts), tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        link_obj = content_obj.get("canonicalUrl") if isinstance(content_obj.get("canonicalUrl"), dict) else {}
        doc_ref = str(link_obj.get("url") or item.get("link") or "")

        existing = conn.execute(
            "SELECT 1 FROM feed_items WHERE company_id = ? AND headline = ?",
            (company_id, title),
        ).fetchone()
        if existing:
            continue

        san = inspect_and_sanitize_text(f"{title}\n{summary}")
        feed_id = f"feed_{uuid.uuid4().hex[:12]}"
        trust_status = "flagged" if san.is_suspicious else "unverified"
        conn.execute(
            """
            INSERT INTO feed_items
            (feed_id, company_id, headline, content, source_identifier, timestamp, document_reference,
             category, trust_status, scenario_tag, is_fixture, injection_detected, sanitized_content)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'market_news', ?, 'yfinance_news', 0, ?, ?)
            """,
            (
                feed_id,
                company_id,
                title[:240],
                summary[:4000],
                publisher[:120],
                str(pub_ts),
                doc_ref[:240] if doc_ref else None,
                trust_status,
                1 if san.is_suspicious else 0,
                san.sanitized_text,
            ),
        )
        stored += 1
    return stored


def sync_yfinance_nse(
    tickers: list[str] | None = None,
    *,
    period: str = "1y",
    include_indices: bool = True,
) -> dict[str, Any]:
    """Pull live/historical Indian NSE market data & fundamentals via yfinance into SQLite."""
    settings = get_settings()
    if not settings.enable_dev_yfinance:
        raise ProviderError(
            "provider_disabled",
            "yfinance ingestion is disabled. Set SIFT_ENABLE_DEV_YFINANCE=true to enable.",
        )

    target_tickers = [t.strip().upper() for t in (tickers or list(DEFAULT_NSE_TICKERS)) if t.strip()]
    normalized_tickers = [t if t.endswith((".NS", ".BO")) else f"{t}.NS" for t in target_tickers]
    retrieved_at = utc_now()

    # Fetch benchmark (^NSEI) first so market_records has benchmark_close
    benchmark_by_date: dict[str, float] = {}
    indices_synced: list[str] = []
    if include_indices:
        with db_session() as conn:
            for yf_sym, index_code, exchange in INDIAN_INDEX_SYMBOLS:
                try:
                    hist = yf.Ticker(yf_sym).history(period=period, interval="1d", auto_adjust=False)
                    if hist is None or hist.empty:
                        hist = yf.Ticker(yf_sym).history(period="5d", interval="1d", auto_adjust=False)
                except (OSError, ValueError, KeyError, RuntimeError, TypeError) as exc:
                    logger.warning("Failed to fetch index %s via yfinance: %s", yf_sym, type(exc).__name__)
                    continue
                if hist is None or hist.empty:
                    continue
                for ts, row in hist.iterrows():
                    close_val = _clean_float(row.get("Close"))
                    if close_val is None or close_val <= 0:
                        continue
                    trade_date = ts.strftime("%Y-%m-%d")
                    if yf_sym == "^NSEI":
                        benchmark_by_date[trade_date] = round(close_val, 4)
                    conn.execute(
                        """
                        INSERT INTO index_bars (
                            index_code, exchange, trade_date, open_value, high_value,
                            low_value, close_value, volume, provider_name, source_timestamp,
                            retrieved_at, feed_type
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'yfinance', ?, ?, 'delayed')
                        ON CONFLICT(index_code, exchange, trade_date, provider_name) DO UPDATE SET
                            open_value = excluded.open_value,
                            high_value = excluded.high_value,
                            low_value = excluded.low_value,
                            close_value = excluded.close_value,
                            volume = excluded.volume,
                            retrieved_at = excluded.retrieved_at,
                            feed_type = 'delayed'
                        """,
                        (
                            index_code,
                            exchange,
                            trade_date,
                            _clean_float(row.get("Open")),
                            _clean_float(row.get("High")),
                            _clean_float(row.get("Low")),
                            round(close_val, 4),
                            _clean_float(row.get("Volume")),
                            f"{trade_date}T15:30:00+05:30",
                            retrieved_at,
                        ),
                    )
                indices_synced.append(index_code)

    synced_companies: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    latest_data_at: str | None = None

    with db_session() as conn:
        for yf_sym in normalized_tickers:
            symbol_base = yf_sym.rsplit(".", 1)[0]
            try:
                ticker = yf.Ticker(yf_sym)
                hist = ticker.history(period=period, interval="1d", auto_adjust=False)
                if hist is None or hist.empty:
                    errors.append({"ticker": yf_sym, "error": "No historical bars returned."})
                    continue
                try:
                    info = ticker.info or {}
                except (OSError, ValueError, KeyError, RuntimeError, TypeError) as exc:
                    logger.warning("yfinance info unavailable for %s: %s", yf_sym, type(exc).__name__)
                    info = {}
                try:
                    news_items = ticker.news or []
                except (OSError, ValueError, KeyError, RuntimeError, TypeError) as exc:
                    logger.warning("yfinance news unavailable for %s: %s", yf_sym, type(exc).__name__)
                    news_items = []
            except (OSError, ValueError, KeyError, RuntimeError, TypeError) as exc:
                errors.append({"ticker": yf_sym, "error": f"{type(exc).__name__}: {str(exc)[:120]}"})
                continue

            company_name = str(info.get("longName") or info.get("shortName") or f"{symbol_base} (NSE)")
            sector = str(info.get("sector") or "UNCLASSIFIED").upper().replace(" ", "_")
            cap_bucket = _market_cap_bucket(_clean_float(info.get("marketCap")))
            description = str(info.get("longBusinessSummary") or f"NSE listed equity {company_name} ({yf_sym})")[:800]

            instrument_id = _upsert_company_and_instrument(
                conn,
                symbol_base=symbol_base,
                company_name=company_name,
                sector=sector,
                cap_bucket=cap_bucket,
                description=description,
            )

            bars_written = 0
            last_trade_date = ""
            last_close = 0.0
            for ts, row in hist.iterrows():
                close_val = _clean_float(row.get("Close"))
                if close_val is None or close_val <= 0:
                    continue
                trade_date = ts.strftime("%Y-%m-%d")
                open_val = _clean_float(row.get("Open"))
                high_val = _clean_float(row.get("High"))
                low_val = _clean_float(row.get("Low"))
                vol_val = _clean_float(row.get("Volume"))
                adj_val = _clean_float(row.get("Adj Close"))
                src_ts = f"{trade_date}T15:30:00+05:30"

                conn.execute(
                    """
                    INSERT INTO market_bars (
                        instrument_id, interval, trade_date, open_price, high_price, low_price,
                        close_price, adjusted_close, volume, provider_name, source_timestamp,
                        retrieved_at, feed_type, is_fixture
                    ) VALUES (?, '1d', ?, ?, ?, ?, ?, ?, ?, 'yfinance', ?, ?, 'delayed', 0)
                    ON CONFLICT(instrument_id, interval, trade_date, provider_name) DO UPDATE SET
                        open_price = excluded.open_price,
                        high_price = excluded.high_price,
                        low_price = excluded.low_price,
                        close_price = excluded.close_price,
                        adjusted_close = excluded.adjusted_close,
                        volume = excluded.volume,
                        source_timestamp = excluded.source_timestamp,
                        retrieved_at = excluded.retrieved_at,
                        feed_type = 'delayed',
                        is_fixture = 0
                    """,
                    (
                        instrument_id,
                        trade_date,
                        open_val,
                        high_val,
                        low_val,
                        round(close_val, 4),
                        adj_val,
                        vol_val,
                        src_ts,
                        retrieved_at,
                    ),
                )
                conn.execute(
                    """
                    INSERT OR REPLACE INTO market_records (
                        company_id, trade_date, open_price, high_price, low_price,
                        close_price, volume, benchmark_close, is_fixture
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)
                    """,
                    (
                        symbol_base,
                        trade_date,
                        open_val,
                        high_val,
                        low_val,
                        round(close_val, 4),
                        vol_val,
                        benchmark_by_date.get(trade_date),
                    ),
                )
                bars_written += 1
                last_trade_date = trade_date
                last_close = round(close_val, 4)

            if last_trade_date:
                passages_written = _store_fundamental_snapshot(
                    conn,
                    company_id=symbol_base,
                    ticker_symbol=yf_sym,
                    company_name=company_name,
                    sector=sector,
                    info=info,
                    latest_date=last_trade_date,
                    latest_close=last_close,
                )
                news_written = _store_yfinance_news(conn, company_id=symbol_base, news_items=news_items)
                if latest_data_at is None or last_trade_date > latest_data_at:
                    latest_data_at = last_trade_date
                synced_companies.append(
                    {
                        "company_id": symbol_base,
                        "ticker": yf_sym,
                        "instrument_id": instrument_id,
                        "bars": bars_written,
                        "latest_trade_date": last_trade_date,
                        "latest_close": last_close,
                        "passages": passages_written,
                        "news_items": news_written,
                    }
                )

        record_provider_health(
            conn,
            ProviderHealth(
                provider_name="yfinance",
                provider_kind="supplementary_market_data",
                status="available" if synced_companies else "degraded",
                message=(
                    f"Synced {len(synced_companies)} NSE ticker(s) via Yahoo Finance (yfinance)."
                    if synced_companies
                    else "yfinance sync completed with no tickers imported."
                ),
                feed_type="delayed",
                latest_data_at=latest_data_at,
            ),
            latest_data_at=latest_data_at,
        )
        record_audit_event(
            conn,
            event_type="yfinance_nse_synced",
            resource_type="market_data",
            resource_id="yfinance",
            details={"tickers": [c["ticker"] for c in synced_companies], "indices": indices_synced},
        )

    return {
        "provider": "yfinance",
        "indices_synced": indices_synced,
        "companies_synced": synced_companies,
        "errors": errors,
    }
