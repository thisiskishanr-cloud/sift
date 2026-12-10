"""Shared types and errors for external data providers."""

from dataclasses import dataclass
from typing import Protocol


class ProviderError(Exception):
    """A safe, non-secret-bearing provider failure."""

    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class ProviderCredentialsRequired(ProviderError):
    def __init__(self, provider_name: str) -> None:
        super().__init__(
            "credentials_required",
            f"{provider_name} credentials are not configured.",
        )


class ProviderLicenseRequired(ProviderError):
    def __init__(self, provider_name: str) -> None:
        super().__init__(
            "license_required",
            f"{provider_name} requires a documented data license and authorized access.",
        )


@dataclass(frozen=True)
class MarketBar:
    trade_date: str
    open_price: float | None
    high_price: float | None
    low_price: float | None
    close_price: float
    adjusted_close: float | None
    volume: float | None
    source_timestamp: str | None
    feed_type: str


@dataclass(frozen=True)
class ProviderHealth:
    provider_name: str
    provider_kind: str
    status: str
    message: str
    feed_type: str = "unavailable"
    latest_data_at: str | None = None


class DailyMarketProvider(Protocol):
    provider_name: str

    async def fetch_daily_bars(self, symbol: str) -> list[MarketBar]: ...
