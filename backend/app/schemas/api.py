"""API request and response schemas for SIFT."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, HttpUrl, field_validator, model_validator


class ResearchRunRequest(BaseModel):
    company_id: str = Field(..., min_length=1, max_length=64)
    horizon_days: int = Field(default=30, ge=7, le=365)
    force_rerun: bool = Field(default=False)


class PortfolioInitRequest(BaseModel):
    name: str = Field(default="SIFT Paper Desk", min_length=2, max_length=80)
    initial_capital: float = Field(..., gt=0, le=1_000_000_000)
    max_position_weight: float = Field(default=0.25, gt=0.01, le=1.0)
    max_sector_weight: float = Field(default=0.40, gt=0.01, le=1.0)
    max_drawdown_pct: float = Field(default=0.15, gt=0.01, le=1.0)


class PortfolioTradeRequest(BaseModel):
    company_id: str = Field(..., min_length=1, max_length=64)
    action: Literal["buy", "sell"]
    quantity: float = Field(..., gt=0)
    price_override: float | None = Field(default=None, gt=0)


class ShockFeedRequest(BaseModel):
    company_id: str = Field(..., min_length=1, max_length=64)
    headline: str = Field(..., min_length=5, max_length=240)
    content: str = Field(..., min_length=10, max_length=10000)
    source_identifier: str = Field(..., min_length=2, max_length=120)
    timestamp: str | None = Field(default=None, max_length=64)
    document_reference: str | None = Field(default=None, max_length=240)
    category: Literal[
        "macro_rate",
        "earnings",
        "fraud_allegation",
        "regulatory",
        "market_news",
        "poisoned_document",
    ] = "market_news"
    scenario_tag: Literal["real_shock", "fake_shock", "poisoned_document", "custom"] | None = "custom"
    is_fixture: bool = Field(default=True)


class ForecastOutcomeRequest(BaseModel):
    forecast_id: str = Field(..., min_length=1, max_length=64)
    actual_class: Literal["outperform", "neutral", "underperform"]
    actual_relative_return: float | None = None
    resolved_date: str | None = None


class ModelForecastOutcomeRequest(BaseModel):
    actual_class: Literal["rise", "stable", "fall"]
    actual_return: float = Field(..., ge=-1.0, le=10.0)
    resolved_at: str | None = Field(default=None, max_length=64)


class ProviderStatusResponse(BaseModel):
    provider: str
    model: str | None
    complex_model: str | None = None
    configured: bool
    base_url_configured: bool


class ProviderHealthResponse(BaseModel):
    provider_name: str
    provider_kind: str
    status: str
    message: str
    last_checked_at: str | None = None
    last_success_at: str | None = None
    latest_data_at: str | None = None
    feed_type: str
    latency_ms: int | None = None


class BackgroundWorkerHealthResponse(BaseModel):
    status: str
    mode: str
    durable: bool
    message: str


class InstrumentMappingRequest(BaseModel):
    company_code: str = Field(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")
    exchange: Literal["NSE", "BSE"]
    symbol: str = Field(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")
    company_name: str = Field(..., min_length=2, max_length=160)
    sector: str = Field(default="UNCLASSIFIED", min_length=2, max_length=80)
    isin: str | None = Field(default=None, min_length=12, max_length=12, pattern=r"^[A-Z]{2}[A-Z0-9]{10}$")
    alpha_vantage_symbol: str | None = Field(default=None, min_length=1, max_length=80)
    mapping_source: HttpUrl
    aliases: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(
        default_factory=list,
        max_length=10,
    )
    is_primary: bool = False

    @field_validator("mapping_source")
    @classmethod
    def require_exchange_source(cls, value: HttpUrl) -> HttpUrl:
        host = (value.host or "").lower().rstrip(".")
        if value.scheme != "https":
            raise ValueError("Symbol mapping source URLs must use HTTPS.")
        if not any(
            host == domain or host.endswith(f".{domain}")
            for domain in ("nseindia.com", "bseindia.com")
        ):
            raise ValueError("Symbol mappings must cite an NSE or BSE official page.")
        return value


class InstrumentVerificationRequest(BaseModel):
    verification_source: HttpUrl
    verification_note: str = Field(..., min_length=20, max_length=500)

    @field_validator("verification_source")
    @classmethod
    def require_exchange_source(cls, value: HttpUrl) -> HttpUrl:
        host = (value.host or "").lower().rstrip(".")
        if value.scheme != "https" or not any(
            host == domain or host.endswith(f".{domain}")
            for domain in ("nseindia.com", "bseindia.com")
        ):
            raise ValueError("Verification sources must be HTTPS pages on NSE or BSE.")
        return value


class ExchangeHolidayInput(BaseModel):
    holiday_date: date
    holiday_name: str = Field(..., min_length=2, max_length=120)


class ExchangeCalendarImportRequest(BaseModel):
    exchange: Literal["NSE", "BSE"]
    calendar_year: int = Field(..., ge=2020, le=2100)
    source_url: HttpUrl
    verification_note: str = Field(..., min_length=30, max_length=500)
    holidays: list[ExchangeHolidayInput] = Field(..., min_length=1, max_length=30)

    @field_validator("source_url")
    @classmethod
    def require_exchange_source(cls, value: HttpUrl) -> HttpUrl:
        host = (value.host or "").lower().rstrip(".")
        if value.scheme != "https" or not any(
            host == domain or host.endswith(f".{domain}")
            for domain in ("nseindia.com", "bseindia.com")
        ):
            raise ValueError("Calendar sources must be HTTPS pages on NSE or BSE.")
        return value

    @model_validator(mode="after")
    def validate_calendar_entries(self):
        dates = [holiday.holiday_date for holiday in self.holidays]
        if any(holiday.holiday_date.year != self.calendar_year for holiday in self.holidays):
            raise ValueError("Every holiday date must belong to the selected calendar year.")
        if len(set(dates)) != len(dates):
            raise ValueError("Holiday dates must be unique.")
        return self


class NewsSyncRequest(BaseModel):
    company_id: str = Field(..., min_length=1, max_length=64)


class YFinanceSyncRequest(BaseModel):
    tickers: list[str] | None = Field(default=None, max_length=50)
    period: Literal["1mo", "3mo", "6mo", "1y", "2y"] = "1y"
    include_indices: bool = True


class HealthResponse(BaseModel):
    status: str
    environment: str
    backend_status: str
    database_connected: bool
    database_status: str
    llm: ProviderStatusResponse
    gemini_status: str
    market_providers: list[ProviderHealthResponse]
    news_providers: list[ProviderHealthResponse]
    background_worker: BackgroundWorkerHealthResponse
    application_version: str
    dataset_loaded: bool
    fixture_count: int
