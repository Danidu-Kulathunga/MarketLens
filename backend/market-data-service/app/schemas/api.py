from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Generic, TypeVar
from uuid import uuid4

from pydantic import BaseModel, Field

T = TypeVar("T")


# --- Standard MarketLens API Envelopes (from API_INTEGRATION.md) ---


class ApiMeta(BaseModel):
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    version: str = "v1"
    requestId: str = Field(default_factory=lambda: f"req-{uuid4().hex[:12]}")


class ApiResponse(BaseModel, Generic[T]):
    status: str = "success"
    data: T
    meta: ApiMeta = Field(default_factory=ApiMeta)


class ErrorDetail(BaseModel):
    field: str
    issue: str


class ApiErrorBody(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)


class ApiErrorResponse(BaseModel):
    status: str = "error"
    error: ApiErrorBody
    meta: ApiMeta = Field(default_factory=ApiMeta)


# --- Market Endpoint DTOs ---


class InstrumentSummary(BaseModel):
    symbol: str
    ticker: str
    name: str
    asset_class: str
    exchange: str
    currency: str
    sector: str | None = None


class QuoteData(BaseModel):
    symbol: str
    price: Decimal
    open: Decimal | None = None
    high: Decimal | None = None
    low: Decimal | None = None
    previous_close: Decimal | None = None
    change: Decimal | None = None
    change_percent: Decimal | None = None
    volume: int
    turnover: Decimal | None = None
    currency: str = "LKR"
    exchange: str = "CSE"
    source: str
    timestamp: datetime


class StockDetailData(BaseModel):
    instrument: InstrumentSummary
    quote: QuoteData | None = None


class MarketIndexSnapshot(BaseModel):
    symbol: str
    name: str
    value: Decimal
    change: Decimal | None = None
    change_percent: Decimal | None = None
    timestamp: datetime


class MarketOverviewData(BaseModel):
    market: str = "CSE"
    total_active_instruments: int
    indices: list[MarketIndexSnapshot] = Field(default_factory=list)
    top_movers: list[QuoteData] = Field(default_factory=list)
    last_updated: datetime | None = None


class SearchResultsData(BaseModel):
    query: str
    total: int
    limit: int
    offset: int
    items: list[InstrumentSummary] = Field(default_factory=list)

class HistoryBar(BaseModel):
    timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    turnover: Decimal | None = None


class HistoricalPricesData(BaseModel):
    symbol: str
    interval: str
    from_date: datetime
    to_date: datetime
    count: int
    bars: list[HistoryBar] = Field(default_factory=list)