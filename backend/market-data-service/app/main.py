"""
MarketLens - Market Data & Stock Analysis Microservice
Owner: Member 1 (Market Exploration & Stock Analysis)
"""
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import List, Literal, Optional
from datetime import date, datetime, timezone

from app.db import get_db
from app.etl.pipeline import MarketDataPipeline
from app.etl.schemas import SyncSummary
from app.repositories.instrument_repo import InstrumentRepository
from app.repositories.price_repo import HistoricalPriceRepository
from app.repositories.sync_repo import SyncRepository

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from app.api.market_router import router as market_router
from app.exceptions import InvalidSymbolError, ProviderError
from app.schemas.api import ApiErrorBody, ApiErrorResponse, ErrorDetail
from app.exceptions import InvalidDateRangeError, InvalidSymbolError, ProviderError

app = FastAPI(
    title="MarketLens Market Data Service",
    description="Real-time quotes, historical OHLCV data, and technical indicator computations",
    version="1.0.0"
)

@app.exception_handler(InvalidSymbolError)
def handle_invalid_symbol(_request: Request, exc: InvalidSymbolError) -> JSONResponse:
    body = ApiErrorResponse(
        error=ApiErrorBody(
            code=exc.code,
            message=exc.message,
            details=[ErrorDetail(field="symbol", issue="Unknown ticker or invalid format")],
        )
    )
    return JSONResponse(status_code=404, content=body.model_dump(mode="json"))

@app.exception_handler(InvalidDateRangeError)
def handle_invalid_date_range(_request: Request, exc: InvalidDateRangeError) -> JSONResponse:
    body = ApiErrorResponse(
        error=ApiErrorBody(
            code=exc.code,
            message=exc.message,
            details=[ErrorDetail(field=exc.field, issue=exc.message)],
        )
    )
    return JSONResponse(status_code=400, content=body.model_dump(mode="json"))

@app.exception_handler(RequestValidationError)
def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    details = [
        ErrorDetail(
            field=".".join(str(loc) for loc in err.get("loc", ())),
            issue=str(err.get("msg", "Invalid parameter")),
        )
        for err in exc.errors()
    ]
    body = ApiErrorResponse(
        error=ApiErrorBody(
            code="VALIDATION_ERROR",
            message="Request parameter validation failed.",
            details=details,
        )
    )
    return JSONResponse(status_code=400, content=body.model_dump(mode="json"))


@app.exception_handler(ProviderError)
def handle_provider_error(_request: Request, exc: ProviderError) -> JSONResponse:
    body = ApiErrorResponse(
        error=ApiErrorBody(
            code=exc.code,
            message=str(exc),
        )
    )
    return JSONResponse(status_code=502, content=body.model_dump(mode="json"))


app.include_router(market_router)
class HealthResponse(BaseModel):
    status: str
    service: str
    timestamp: str

class QuoteResponse(BaseModel):
    symbol: str
    price: float
    change: float
    change_percent: float
    high_24h: float
    low_24h: float
    volume: int
    timestamp: str

class Candle(BaseModel):
    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: int

class IndicatorResponse(BaseModel):
    symbol: str
    sma_50: float
    sma_200: float
    rsi_14: float
    macd: float
    signal: float

@app.get("/health", response_model=HealthResponse)
def health_check():
    return {
        "status": "healthy",
        "service": "market-data-service",
        "timestamp": datetime.utcnow().isoformat()
    }

@app.get("/api/v1/market/quote/{symbol}", response_model=QuoteResponse)
def get_quote(symbol: str):
    sym = symbol.upper()
    # Stub response matching MarketLens canonical format
    return {
        "symbol": sym,
        "price": 224.23 if sym == "AAPL" else 150.00,
        "change": 1.85,
        "change_percent": 0.83,
        "high_24h": 225.50,
        "low_24h": 222.10,
        "volume": 48291000,
        "timestamp": datetime.utcnow().isoformat()
    }

class SyncTriggerRequest(BaseModel):
    symbols: Optional[List[str]] = None
    mode: Literal["quotes", "history"] = "quotes"
    start: Optional[date] = None
    end: Optional[date] = None
    interval: str = "1d"


@app.post("/api/v1/market/sync", response_model=SyncSummary)
def trigger_manual_sync(
    payload: SyncTriggerRequest,
    db: Session = Depends(get_db),
):
    """Manual trigger to run the MarketLens ETL pipeline for a symbol list."""
    pipeline = MarketDataPipeline(
        instrument_repo=InstrumentRepository(db),
        price_repo=HistoricalPriceRepository(db),
        sync_repo=SyncRepository(db),
        router=MarketDataRouter(),
    )
    try:
        summary, _rejected = pipeline.run_api_sync(
            symbols=payload.symbols,
            mode=payload.mode,
            start=payload.start,
            end=payload.end,
            interval=payload.interval,
        )
        return summary
    except ProviderError as exc:
        raise HTTPException(
            status_code=502,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/v1/market/indicators/{symbol}", response_model=IndicatorResponse)
def get_indicators(symbol: str):
    sym = symbol.upper()
    return {
        "symbol": sym,
        "sma_50": 218.40,
        "sma_200": 195.12,
        "rsi_14": 58.4,
        "macd": 2.15,
        "signal": 1.80
    }
