"""Tests for persisted provider synchronization, quota handling, and news hygiene."""

from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import get_settings
from app.database.connection import db_session, init_db
from app.providers.base import MarketBar
from app.providers.news import GDELTArticle
from app.services import market_data, news_ingestion


def _initialize_database(tmp_path, monkeypatch) -> None:
    database_path = tmp_path / "india_data.db"
    monkeypatch.setenv("SIFT_DATABASE_URL", f"sqlite:///{database_path.as_posix()}")
    get_settings.cache_clear()
    init_db(database_path)


@pytest.mark.asyncio
async def test_market_sync_persists_historical_bars_and_uses_cache(tmp_path, monkeypatch):
    _initialize_database(tmp_path, monkeypatch)
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO companies(company_id, code, sector, description)
            VALUES ('ril', 'RELIANCE', 'Energy', 'Reliance Industries Limited')
            """
        )
        conn.execute(
            """
            INSERT INTO market_instruments(
                instrument_id, company_id, exchange, symbol, company_name,
                alpha_vantage_symbol, mapping_source
            ) VALUES ('ril_nse', 'ril', 'NSE', 'RELIANCE', 'Reliance Industries Limited',
                      'RELIANCE.NSE', 'https://www.nseindia.com/example')
            """
        )

    calls = []

    class FakeMarketProvider:
        provider_name = "alpha_vantage"
        api_key = "configured-test-key"

        async def fetch_daily_bars(self, symbol):
            calls.append(symbol)
            return [
                MarketBar(
                    trade_date="2026-12-09",
                    open_price=100.0,
                    high_price=110.0,
                    low_price=95.0,
                    close_price=105.0,
                    adjusted_close=None,
                    volume=1000.0,
                    source_timestamp="2026-12-09",
                    feed_type="historical",
                )
            ]

    monkeypatch.setattr(market_data, "AlphaVantageMarketProvider", FakeMarketProvider)

    synced = await market_data.sync_market_instrument("ril_nse")
    cached = await market_data.sync_market_instrument("ril_nse")
    result = market_data.get_instrument_market_data("ril_nse")

    assert synced["bars_imported"] == 1
    assert synced["feed_type"] == "historical"
    assert cached["cached"] is True
    assert calls == ["RELIANCE.NSE"]
    assert result["latest_bar"]["close_price"] == 105.0
    assert result["latest_bar"]["feed_type"] == "historical"
    assert result["instrument"]["currency"] == "INR"
    with db_session() as conn:
        assert conn.execute(
            "SELECT COUNT(*) AS count FROM provider_request_events"
        ).fetchone()["count"] == 1
        assert conn.execute(
            "SELECT COUNT(*) AS count FROM market_records WHERE company_id = 'ril'"
        ).fetchone()["count"] == 1


@pytest.mark.asyncio
async def test_news_sync_stores_provenance_marks_duplicates_and_excludes_body(tmp_path, monkeypatch):
    _initialize_database(tmp_path, monkeypatch)
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO companies(company_id, code, sector, description)
            VALUES ('ril', 'RELIANCE', 'Energy', 'Reliance Industries Limited')
            """
        )
        conn.execute(
            """
            INSERT INTO market_instruments(
                instrument_id, company_id, exchange, symbol, company_name, mapping_source,
                mapping_verified, is_primary
            ) VALUES (
                'ril_nse', 'ril', 'NSE', 'RELIANCE', 'Reliance Industries Limited',
                'https://www.nseindia.com/market-data', 1, 1
            )
            """
        )

    seen_at = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    article1 = GDELTArticle(
        canonical_url="https://publisher.example/reliance-results",
        headline="Reliance Industries announces quarterly results",
        publisher="publisher.example",
        provider_seen_at=seen_at,
        language="English",
        source_country="India",
    )
    article2 = GDELTArticle(
        canonical_url="https://syndicator.example/reliance-results",
        headline="Reliance Industries announces quarterly results",
        publisher="syndicator.example",
        provider_seen_at=seen_at,
        language="English",
        source_country="India",
    )

    class FakeNewsProvider:
        provider_name = "gdelt"

        async def search_company(self, company_name):
            assert company_name == "Reliance Industries Limited"
            return [article1, article2]

    monkeypatch.setattr(news_ingestion, "GDELTNewsProvider", FakeNewsProvider)

    synced = await news_ingestion.sync_company_news("ril")
    items = news_ingestion.list_company_news("ril")

    assert synced["articles_imported"] == 2
    assert synced["duplicates_detected"] == 1
    assert items[0]["relevance_score"] > 0
    assert items[0]["publisher"] == "publisher.example"
    assert items[0]["published_at"] is None
    assert items[0]["provider_seen_at"] == seen_at
    assert items[0]["content_excerpt"] == ""
    assert items[0]["content_extraction_permitted"] == 0
    assert items[0]["verification_state"] == "unverified"
    assert any(item["duplicate_of"] for item in items)
    with db_session() as conn:
        agent_feeds = conn.execute(
            "SELECT feed_id, content, headline, document_reference, trust_status FROM feed_items"
        ).fetchall()
    assert len(agent_feeds) == 1
    assert agent_feeds[0]["feed_id"].startswith("gdelt_")
    assert agent_feeds[0]["content"] == ""
    assert agent_feeds[0]["headline"] == article1.headline
    assert agent_feeds[0]["document_reference"] == article1.canonical_url
    assert agent_feeds[0]["trust_status"] == "unverified"


@pytest.mark.asyncio
async def test_news_search_uses_exchange_company_name_not_freeform_description(tmp_path, monkeypatch):
    _initialize_database(tmp_path, monkeypatch)
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO companies(company_id, code, sector, description)
            VALUES ('rel', 'RELIANCE', 'Energy', 'A long arbitrary narrative, not the company name.')
            """
        )
        conn.execute(
            """
            INSERT INTO market_instruments(
                instrument_id, company_id, exchange, symbol, company_name, mapping_source
            ) VALUES ('rel_nse', 'rel', 'NSE', 'RELIANCE', 'Reliance Industries Limited',
                      'https://www.nseindia.com/market-data')
            """
        )

    class FakeNewsProvider:
        provider_name = "gdelt"

        async def search_company(self, company_name):
            assert company_name == "Reliance Industries Limited"
            return []

    monkeypatch.setattr(news_ingestion, "GDELTNewsProvider", FakeNewsProvider)

    result = await news_ingestion.sync_company_news("rel")

    assert result["articles_imported"] == 0


def test_provider_health_does_not_keep_stale_success_as_available(client):
    stale_checked_at = (
        datetime.now(UTC) - timedelta(days=2)
    ).isoformat(timespec="seconds").replace("+00:00", "Z")
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO provider_health(
                provider_name, provider_kind, status, message, last_checked_at,
                last_success_at, feed_type, updated_at
            ) VALUES (
                'alpha_vantage', 'supplementary_market_data', 'available',
                'Previous sync succeeded.', ?, ?, 'historical', ?
            )
            """,
            (stale_checked_at, stale_checked_at, stale_checked_at),
        )

    response = client.get("/api/providers/health")

    alpha = next(
        item for item in response.json()["providers"]
        if item["provider_name"] == "alpha_vantage"
    )
    assert alpha["status"] == "not_tested"
    assert "older than 24 hours" in alpha["message"]


@pytest.mark.asyncio
async def test_news_sync_marks_old_provider_items_stale(tmp_path, monkeypatch):
    _initialize_database(tmp_path, monkeypatch)
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO companies(company_id, code, sector, description)
            VALUES ('ril', 'RELIANCE', 'Energy', 'Reliance Industries Limited')
            """
        )
    old_seen_at = (datetime.now(UTC) - timedelta(days=4)).replace(microsecond=0)
    article = GDELTArticle(
        canonical_url="https://publisher.example/old-story",
        headline="Older Reliance Industries story",
        publisher="publisher.example",
        provider_seen_at=old_seen_at.isoformat().replace("+00:00", "Z"),
        language="English",
        source_country="India",
    )

    class FakeNewsProvider:
        provider_name = "gdelt"

        async def search_company(self, _company_name):
            return [article]

    monkeypatch.setattr(news_ingestion, "GDELTNewsProvider", FakeNewsProvider)

    await news_ingestion.sync_company_news("ril")

    assert news_ingestion.list_company_news("ril")[0]["is_stale"] == 1
    with db_session() as conn:
        assert conn.execute("SELECT COUNT(*) AS count FROM feed_items").fetchone()["count"] == 0


@pytest.mark.asyncio
async def test_news_sync_excludes_commentary_from_agent_feed(tmp_path, monkeypatch):
    _initialize_database(tmp_path, monkeypatch)
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO companies(company_id, code, sector, description)
            VALUES ('ril', 'RELIANCE', 'Energy', 'Reliance Industries Limited')
            """
        )
    article = GDELTArticle(
        canonical_url="https://publisher.example/reliance-opinion",
        headline="Opinion: Reliance Industries is poised for a surge",
        publisher="publisher.example",
        provider_seen_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        language="English",
        source_country="India",
    )

    class FakeNewsProvider:
        provider_name = "gdelt"

        async def search_company(self, _company_name):
            return [article]

    monkeypatch.setattr(news_ingestion, "GDELTNewsProvider", FakeNewsProvider)

    await news_ingestion.sync_company_news("ril")

    assert news_ingestion.list_company_news("ril")[0]["article_type"] == "opinion"
    with db_session() as conn:
        assert conn.execute("SELECT COUNT(*) AS count FROM feed_items").fetchone()["count"] == 0
