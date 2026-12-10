"""Indian market-data adapters with explicit license and coverage boundaries."""

import math
from datetime import datetime

import httpx

from app.core.config import get_settings
from app.providers.base import (
    MarketBar,
    ProviderCredentialsRequired,
    ProviderError,
    ProviderHealth,
    ProviderLicenseRequired,
)

ALPHA_VANTAGE_ENDPOINT = "https://www.alphavantage.co/query"


class LicensedExchangeProvider:
    """Placeholder contract for exchange-authorized feeds; never scrapes exchange sites."""

    def __init__(self, exchange: str) -> None:
        if exchange not in {"NSE", "BSE"}:
            raise ValueError("Exchange must be NSE or BSE.")
        self.exchange = exchange
        self.provider_name = f"{exchange.lower()}_official"

    def health(self) -> ProviderHealth:
        return ProviderHealth(
            provider_name=self.provider_name,
            provider_kind="official_market_data",
            status="license_required",
            message=(
                f"{self.exchange} official feed is not enabled: no documented, "
                "authorized API credentials or data license are configured."
            ),
        )

    async def fetch_daily_bars(self, symbol: str) -> list[MarketBar]:
        del symbol
        raise ProviderLicenseRequired(self.provider_name)


class AlphaVantageMarketProvider:
    """Historical daily OHLCV adapter; only uses explicitly mapped provider symbols."""

    provider_name = "alpha_vantage"

    def __init__(
        self,
        api_key: str | None = None,
        timeout_seconds: int | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        settings = get_settings()
        self.api_key = api_key if api_key is not None else settings.alpha_vantage_api_key
        self.timeout_seconds = timeout_seconds or settings.provider_timeout_seconds
        self.transport = transport

    def health(self) -> ProviderHealth:
        if not self.api_key.strip():
            return ProviderHealth(
                provider_name=self.provider_name,
                provider_kind="supplementary_market_data",
                status="credentials_required",
                message="An Alpha Vantage API key is required; Indian symbol coverage must be validated per mapping.",
            )
        return ProviderHealth(
            provider_name=self.provider_name,
            provider_kind="supplementary_market_data",
            status="not_tested",
            message=(
                "Credentials are configured, but the provider's Indian symbol coverage "
                "has not been verified for any instrument."
            ),
        )

    async def fetch_daily_bars(self, symbol: str) -> list[MarketBar]:
        if not self.api_key.strip():
            raise ProviderCredentialsRequired(self.provider_name)
        if not symbol.strip() or len(symbol) > 80:
            raise ProviderError("invalid_symbol", "A validated provider symbol is required.")

        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(self.timeout_seconds),
                transport=self.transport,
            ) as client:
                response = await client.get(
                    ALPHA_VANTAGE_ENDPOINT,
                    params={
                        "function": "TIME_SERIES_DAILY",
                        "symbol": symbol.strip(),
                        "outputsize": "compact",
                        "apikey": self.api_key,
                    },
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.TimeoutException as exc:
            raise ProviderError("timeout", "Alpha Vantage request timed out.", retryable=True) from exc
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                "http_error",
                f"Alpha Vantage returned HTTP {exc.response.status_code}.",
                retryable=exc.response.status_code >= 500,
            ) from None
        except httpx.HTTPError as exc:
            raise ProviderError("network_error", "Alpha Vantage could not be reached.", retryable=True) from exc
        except ValueError as exc:
            raise ProviderError("invalid_response", "Alpha Vantage returned invalid JSON.") from exc

        if not isinstance(payload, dict):
            raise ProviderError("invalid_response", "Alpha Vantage returned an unexpected response.")
        daily = payload.get("Time Series (Daily)")
        metadata = payload.get("Meta Data", {})
        if not isinstance(daily, dict) or not daily:
            if any(key in payload for key in ("Note", "Information", "Error Message")):
                raise ProviderError(
                    "provider_rejected",
                    "Alpha Vantage rejected the request, rate-limited it, or does not cover this symbol.",
                    retryable=True,
                )
            raise ProviderError("no_market_data", "Alpha Vantage returned no daily prices for this symbol.")

        source_timestamp = metadata.get("3. Last Refreshed") if isinstance(metadata, dict) else None
        bars: list[MarketBar] = []
        for date_text, values in sorted(daily.items(), reverse=True):
            try:
                trade_date = datetime.strptime(date_text, "%Y-%m-%d").date().isoformat()
                open_price = self._number(values, "1. open")
                high_price = self._number(values, "2. high")
                low_price = self._number(values, "3. low")
                close_price = self._number(values, "4. close")
                volume = self._number(values, "5. volume")
                if close_price <= 0 or volume is not None and volume < 0:
                    raise ValueError("Non-positive close or negative volume.")
                if high_price is not None and low_price is not None and high_price < low_price:
                    raise ValueError("High price is below low price.")
                bars.append(
                    MarketBar(
                        trade_date=trade_date,
                        open_price=open_price,
                        high_price=high_price,
                        low_price=low_price,
                        close_price=close_price,
                        adjusted_close=None,
                        volume=volume,
                        source_timestamp=str(source_timestamp) if source_timestamp else trade_date,
                        feed_type="historical",
                    )
                )
            except (KeyError, TypeError, ValueError) as exc:
                raise ProviderError(
                    "invalid_market_data",
                    "Alpha Vantage returned malformed daily OHLCV data.",
                ) from exc
        return bars

    @staticmethod
    def _number(values: dict, key: str) -> float | None:
        raw = values.get(key)
        if raw is None:
            return None
        number = float(raw)
        if not math.isfinite(number):
            raise ValueError("Market values must be finite.")
        return number


def official_market_providers() -> tuple[LicensedExchangeProvider, ...]:
    """Return NSE/BSE interfaces that remain explicitly disabled without licensing."""
    return (LicensedExchangeProvider("NSE"), LicensedExchangeProvider("BSE"))
