from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for market-data-service providers and resilience."""

    # --- Universal Provider (Global Markets: Twelve Data) ---
    twelve_data_api_key: str | None = None
    twelve_data_base_url: str = "https://api.twelvedata.com"

    # --- Silent Primary & Backup Provider (Colombo Stock Exchange) ---
    cse_base_url: str = "https://www.cse.lk/api"
    cse_backup_enabled: bool = True
    cse_failover_threshold: int = Field(default=3, ge=1)
    cse_recovery_cooldown_seconds: int = Field(default=300, ge=1)

    # --- Shared HTTP & Retry/Backoff Policy ---
    provider_timeout_seconds: float = Field(default=10.0, gt=0)
    provider_max_retries: int = Field(default=3, ge=0)
    provider_backoff_base_seconds: float = Field(default=0.5, gt=0)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (call .cache_clear() in tests if env changes)."""
    return Settings()