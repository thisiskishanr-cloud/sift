"""Tests for permitted market/news adapter parsing and access boundaries."""

import httpx
import pytest

from app.providers.base import (
    ProviderCredentialsRequired,
    ProviderError,
    ProviderLicenseRequired,
)
from app.providers.market import AlphaVantageMarketProvider, LicensedExchangeProvider
from app.providers.news import GDELTNewsProvider, canonicalize_article_url


@pytest.mark.asyncio
async def test_alpha_vantage_parses_daily_bars_as_historical():
    def handle(request: httpx.Request) -> httpx.Response:
        assert request.url.params["function"] == "TIME_SERIES_DAILY"
        assert request.url.params["symbol"] == "RELIANCE.NSE"
        assert request.url.params["apikey"] == "test-key"
        return httpx.Response(
            200,
            json={
                "Meta Data": {"3. Last Refreshed": "2026-12-09"},
                "Time Series (Daily)": {
                    "2026-12-09": {
                        "1. open": "100.0",
                        "2. high": "110.0",
                        "3. low": "95.0",
                        "4. close": "105.0",
                        "5. volume": "1000",
                    },
                    "2026-12-08": {
                        "1. open": "99.0",
                        "2. high": "101.0",
                        "3. low": "98.0",
                        "4. close": "100.0",
                        "5. volume": "900",
                    },
                },
            },
        )

    provider = AlphaVantageMarketProvider(
        api_key="test-key",
        transport=httpx.MockTransport(handle),
    )
    bars = await provider.fetch_daily_bars("RELIANCE.NSE")

    assert [bar.trade_date for bar in bars] == ["2026-12-09", "2026-12-08"]
    assert bars[0].close_price == 105.0
    assert bars[0].feed_type == "historical"
    assert bars[0].source_timestamp == "2026-12-09"


@pytest.mark.asyncio
async def test_alpha_vantage_requires_key_and_does_not_assume_symbol_coverage():
    provider = AlphaVantageMarketProvider(api_key="")
    assert provider.health().status == "credentials_required"
    with pytest.raises(ProviderCredentialsRequired):
        await provider.fetch_daily_bars("RELIANCE.NSE")

    def no_coverage(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"Error Message": "symbol not covered"})

    provider = AlphaVantageMarketProvider(
        api_key="test-key",
        transport=httpx.MockTransport(no_coverage),
    )
    with pytest.raises(ProviderError, match="rate-limited|does not cover"):
        await provider.fetch_daily_bars("UNVERIFIED")


@pytest.mark.asyncio
async def test_gdelt_normalizes_metadata_without_fetching_article_content():
    def handle(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.gdeltproject.org"
        assert request.url.params["mode"] == "ArtList"
        return httpx.Response(
            200,
            json={
                "articles": [
                    {
                        "url": "https://example.com/story?utm_source=feed&id=1#section",
                        "title": "Reliance announces a new investment",
                        "domain": "example.com",
                        "seendate": "20261209T063000Z",
                        "language": "English",
                        "sourceCountry": "India",
                    }
                ]
            },
        )

    provider = GDELTNewsProvider(transport=httpx.MockTransport(handle))
    articles = await provider.search_company("Reliance Industries")

    assert len(articles) == 1
    assert articles[0].canonical_url == "https://example.com/story?id=1"
    assert articles[0].provider_seen_at == "2026-12-09T06:30:00Z"
    assert articles[0].publisher == "example.com"
    assert not hasattr(articles[0], "content")


@pytest.mark.asyncio
async def test_exchange_adapter_reports_license_requirement_without_scraping():
    provider = LicensedExchangeProvider("NSE")

    assert provider.health().status == "license_required"

    with pytest.raises(ProviderLicenseRequired):
        await provider.fetch_daily_bars("RELIANCE")


def test_article_url_normalization_rejects_non_web_and_credential_urls():
    assert canonicalize_article_url("javascript:alert(1)") is None
    assert canonicalize_article_url("https://user:pass@example.com/story") is None
    assert canonicalize_article_url("https://example.com/story?utm_medium=news&id=1") == (
        "https://example.com/story?id=1"
    )
