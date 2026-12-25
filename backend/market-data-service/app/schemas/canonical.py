from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _ensure_utc(value: datetime) -> datetime:
    """Normalize any datetime to timezone-aware UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class CanonicalInstrument(BaseModel):
    """Provider-agnostic instrument metadata (maps to instruments table)."""

    model_config = ConfigDict(frozen=True)

    symbol: str = Field(..., min_length=1, max_length=32)       # e.g. "COMB.N0000" or "AAPL"
    ticker: str = Field(..., min_length=1, max_length=20)       # e.g. "COMB" or "AAPL"
    name: str = Field(..., min_length=1, max_length=255)
    asset_class: str = Field(default="EQUITY", max_length=20)   # EQUITY, INDEX, ETF, FX, CRYPTO
    exchange: str = Field(default="CSE", max_length=20)
    currency: str = Field(default="LKR", max_length=10)
    sector: str | None = Field(default=None, max_length=100)
    is_active: bool = True


class CanonicalQuote(BaseModel):
    """Provider-agnostic latest quote snapshot."""

    model_config = ConfigDict(frozen=True)

    symbol: str = Field(..., min_length=1, max_length=32)
    price: Decimal
    open: Decimal | None = None
    high: Decimal | None = None
    low: Decimal | None = None
    previous_close: Decimal | None = None
    change: Decimal | None = None
    change_percent: Decimal | None = None
    volume: int = Field(default=0, ge=0)
    turnover: Decimal | None = None
    currency: str = Field(default="LKR", max_length=10)
    exchange: str = Field(default="CSE", max_length=20)
    source: str = Field(..., min_length=1, max_length=50)       # canonical storage source: "cse" | "global"
    provider_code: str = Field(..., min_length=1, max_length=50) # actual upstream: "cse_primary" | "cse_backup" | "twelvedata"
    timestamp: datetime

    @field_validator("timestamp")
    @classmethod
    def normalize_timestamp_utc(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class CanonicalPriceBar(BaseModel):
    """Provider-agnostic OHLCV candle (maps to historical_prices hypertable)."""

    model_config = ConfigDict(frozen=True)

    symbol: str = Field(..., min_length=1, max_length=32)
    timestamp: datetime
    interval: Literal["1m", "5m", "15m", "1h", "1d", "1w", "1mo"] = "1d"
    source: str = Field(..., min_length=1, max_length=50)       # "cse" | "global"
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int = Field(default=0, ge=0)
    turnover: Decimal | None = None

    @field_validator("timestamp")
    @classmethod
    def normalize_timestamp_utc(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class ProviderHealthSnapshot(BaseModel):
    """Live health & failover telemetry returned to Admin API Health endpoints."""

    model_config = ConfigDict(frozen=True)

    provider_code: str                                          # "cse_primary" | "cse_backup" | "twelvedata"
    role: Literal["Universal", "Silent Primary", "Backup"]
    status: Literal["Healthy", "Degraded", "Standby", "Failover Active", "Unconfigured", "Down"]
    latency_ms: float | None = Field(default=None, ge=0)
    consecutive_failures: int = Field(default=0, ge=0)
    has_alert: bool = False
    message: str | None = None
    checked_at: datetime

    @field_validator("checked_at")
    @classmethod
    def normalize_checked_at_utc(cls, value: datetime) -> datetime:
        return _ensure_utc(value)