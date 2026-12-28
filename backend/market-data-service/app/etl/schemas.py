from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class RawPriceRecord(BaseModel):
    """
    Unvalidated raw market record produced by ANY Extractor (API or CSV/XLS/XLSX file).
    Fields accept Any so messy values (e.g. '10,261', '2-Jan-23', None) can be
    cleanly inspected, transformed, or rejected with a clear reason.
    """

    model_config = ConfigDict(frozen=True)

    raw_symbol: Any = None
    main_type: Any = None        # CSE archive column: e.g. "N" (voting) or "X" (non-voting)
    sub_type: Any = None         # CSE archive column: e.g. "0" -> "0000"
    exchange_hint: str | None = None
    timestamp: Any = None
    interval: str = "1d"
    source: str = "cse"          # Canonical storage source: "cse" | "global"
    provider_code: str = "csv_upload"  # Operational provenance: "cse_primary" | "cse_backup" | "twelvedata" | "csv_upload"
    open: Any = None
    high: Any = None
    low: Any = None
    close: Any = None
    volume: Any = None
    turnover: Any = None
    origin_file: str | None = None     # Helpful for debugging which archive file a row came from
    row_number: int | None = None


class NormalizedPriceRecord(BaseModel):
    """Cleaned and normalized OHLCV candle ready for the Validate and Load stages."""

    model_config = ConfigDict(frozen=True)

    symbol: str                  # Canonical symbol, e.g. "COMB.N0000" or "AAPL"
    ticker: str                  # Base ticker, e.g. "COMB" or "AAPL"
    exchange: str                # "CSE" or global exchange
    timestamp: datetime          # Always timezone-aware UTC
    interval: str = "1d"
    source: str                  # "cse" | "global"
    provider_code: str           # Actual upstream or "csv_upload"
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    turnover: Decimal | None = None


class RejectedRecord(BaseModel):
    """Audit entry for any row rejected during Transform or Validate."""

    model_config = ConfigDict(frozen=True)

    stage: Literal["transform", "validate"]
    rule: str                    # Short machine-readable code, e.g. "OHLC_INVALID", "MISSING_PRICE"
    reason: str                  # Human-readable explanation
    raw_symbol: str | None = None
    timestamp: str | None = None
    origin_file: str | None = None
    row_number: int | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)


class SyncSummary(BaseModel):
    """Final scorecard of an ETL run (mirrors market_sync_records table)."""

    model_config = ConfigDict(frozen=True)

    source_code: str
    status: Literal["SUCCESS", "PARTIAL", "FAILOVER", "FAILED"]
    records_fetched: int = 0
    records_loaded: int = 0
    records_rejected: int = 0
    error_message: str | None = None
