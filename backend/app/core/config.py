"""Centralised environment-based configuration for SIFT."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="SIFT_",
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    env: str = Field(default="development")
    database_url: str = Field(default=f"sqlite:///{(ROOT_DIR / 'data' / 'sift.db').as_posix()}")
    cors_origins: str = Field(default="http://localhost:3000,http://127.0.0.1:3000")
    max_upload_mb: int = Field(default=25, ge=1, le=100)
    rate_limit_per_minute: int = Field(default=120, ge=10, le=5000)
    admin_api_key: str = Field(default="", validation_alias="SIFT_ADMIN_API_KEY")

    # AI Provider Configuration
    llm_provider: str = Field(default="gemini")
    llm_model: str = Field(default="")
    llm_api_key: str = Field(default="")
    llm_base_url: str = Field(default="")
    llm_timeout_seconds: int = Field(default=45, ge=5, le=300)
    llm_max_tokens: int = Field(default=2048, ge=256, le=16384)
    llm_temperature: float = Field(default=0.2, ge=0.0, le=1.0)
    llm_max_retries: int = Field(default=2, ge=0, le=5)
    gemini_api_key: str = Field(default="", validation_alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3.8-flash", validation_alias="GEMINI_MODEL")
    gemini_complex_model: str = Field(
        default="gemini-4-carbon",
        validation_alias="GEMINI_COMPLEX_MODEL",
    )
    alpha_vantage_api_key: str = Field(
        default="",
        validation_alias="ALPHA_VANTAGE_API_KEY",
    )
    alpha_vantage_daily_limit: int = Field(default=25, ge=1, le=10000)
    provider_timeout_seconds: int = Field(default=15, ge=3, le=120)
    enable_dev_yfinance: bool = Field(default=False)
    strict_dataset_only: bool = Field(default=False)

    # Portfolio Defaults
    default_capital: float = Field(default=1_000_000.0, gt=0)
    max_position_weight: float = Field(default=0.25, gt=0, le=1.0)
    max_sector_weight: float = Field(default=0.40, gt=0, le=1.0)
    max_drawdown_pct: float = Field(default=0.15, gt=0, le=1.0)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def sqlite_path(self) -> Path:
        prefix = "sqlite:///"
        raw = self.database_url
        if raw.startswith(prefix):
            p = Path(raw[len(prefix) :])
            if not p.is_absolute():
                p = ROOT_DIR / p
            return p
        return ROOT_DIR / "data" / "sift.db"

    @property
    def is_llm_configured(self) -> bool:
        provider = self.llm_provider.strip().lower()
        if provider in ("", "none"):
            return False
        if provider == "gemini":
            return bool(
                (self.gemini_api_key or self.llm_api_key).strip()
                and (self.gemini_model or self.llm_model).strip()
            )
        if provider == "ollama":
            return bool(self.llm_model.strip())
        if provider == "openai_compatible":
            return bool(self.llm_base_url.strip() and self.llm_model.strip())
        return bool(self.llm_api_key.strip() and self.llm_model.strip())

    @property
    def selected_llm_model(self) -> str:
        if self.llm_provider.strip().lower() == "gemini":
            return self.gemini_model.strip() or self.llm_model.strip()
        return self.llm_model.strip()

    def public_provider_status(self) -> dict:
        """Return safe provider status without exposing credentials."""
        is_gemini = self.llm_provider.strip().lower() == "gemini"
        return {
            "provider": self.llm_provider.strip().lower() or "none",
            "model": self.selected_llm_model or None,
            "complex_model": (
                self.gemini_complex_model.strip() or None
                if is_gemini
                else None
            ),
            "configured": self.is_llm_configured,
            "base_url_configured": bool(self.llm_base_url.strip()),
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
