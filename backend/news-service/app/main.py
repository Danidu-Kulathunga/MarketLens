"""
MarketLens - Financial News & Market Intelligence Microservice
Owner: Member 3 (Financial News & Market Intelligence)
"""
from contextlib import asynccontextmanager
import logging
import os
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import psycopg
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.db import ensure_news_schema, get_db
from app.repository import get_company_sentiment_stats
from app.routes import error_response, news_router

logger = logging.getLogger(__name__)

DEFAULT_CORS_ORIGINS = "http://localhost:5173,http://localhost:3000"
_cors_origins = [
    origin.strip()
    for origin in (os.getenv("CORS_ORIGINS") or DEFAULT_CORS_ORIGINS).split(",")
    if origin.strip()
]

_HTTP_STATUS_ERROR_CODES: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    502: "PROVIDER_ERROR",
    503: "SERVICE_UNAVAILABLE",
}


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    if not os.getenv("PYTEST_CURRENT_TEST"):
        try:
            ensure_news_schema()
        except Exception:
            logger.exception("Failed to apply news-service SQL migrations on startup.")
    yield


app = FastAPI(
    title="MarketLens News & Intelligence Service",
    description="Financial news aggregation, NLP-based sentiment analysis, and entity correlation",
    version="1.0.0",
    lifespan=_lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials="*" not in _cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    details: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(part) for part in err.get("loc", ()))
        msg = err.get("msg", "Invalid value")
        details.append(f"{loc}: {msg}" if loc else msg)
    summary = "; ".join(details) if details else "Invalid request parameters."
    return error_response(400, "VALIDATION_ERROR", summary)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    code = _HTTP_STATUS_ERROR_CODES.get(exc.status_code, "HTTP_ERROR")
    message = str(exc.detail) if exc.detail else "Request failed."
    if exc.status_code >= 500:
        logger.exception(
            "HTTP %s error on %s %s",
            exc.status_code,
            request.method,
            request.url.path,
        )
    return error_response(exc.status_code, code, message)


@app.exception_handler(Exception)
async def unhandled_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    logger.exception(
        "Unhandled exception on %s %s",
        request.method,
        request.url.path,
    )
    return error_response(
        500,
        "INTERNAL_SERVER_ERROR",
        "An internal server error occurred.",
    )

class HealthResponse(BaseModel):
    status: str
    service: str
    timestamp: str

class NewsArticle(BaseModel):
    id: str
    title: str
    source: str
    published_at: str
    sentiment: str  # Bullish, Bearish, Neutral
    sentiment_score: float  # -1.0 to +1.0
    tickers: List[str]
    summary: str

class SentimentOverview(BaseModel):
    symbol: str
    overall_sentiment: str
    average_score: float
    article_count: int
    bullish_pct: float
    bearish_pct: float
    neutral_pct: float
    avg_uncertainty_risk: float
    window_days: int

@app.get("/health", response_model=HealthResponse)
def health_check():
    return {
        "status": "healthy",
        "service": "news-service",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

@app.get("/api/v1/news/articles", response_model=List[NewsArticle])
def get_articles(ticker: Optional[str] = None, limit: int = 10):
    now_iso = datetime.now(timezone.utc).isoformat()
    return [
        {
            "id": "art-001",
            "title": "Tech Sector Rallies as Semiconductor Demand Accelerates Ahead of Earnings",
            "source": "Financial Times",
            "published_at": now_iso,
            "sentiment": "Bullish",
            "sentiment_score": 0.82,
            "tickers": ["AAPL", "NVDA", "MSFT"],
            "summary": "Analyst sentiment turns positive ahead of major tech product cycles and enterprise AI infrastructure spending."
        },
        {
            "id": "art-002",
            "title": "Federal Reserve Signals Data-Dependent Stance on Rate Cuts",
            "source": "Bloomberg",
            "published_at": now_iso,
            "sentiment": "Neutral",
            "sentiment_score": 0.05,
            "tickers": ["SPY", "QQQ"],
            "summary": "Central bank policymakers emphasize inflation trajectory and labor market metrics before adjusting policy."
        }
    ]

@app.get("/api/v1/news/sentiment/{symbol}", response_model=SentimentOverview)
def get_sentiment(
    symbol: str,
    days: int = Query(default=30, ge=1, le=365),
    conn: psycopg.Connection = Depends(get_db),
):
    stats = get_company_sentiment_stats(conn, symbol, days=days)
    return {
        "symbol": stats["symbol"],
        "overall_sentiment": stats["sentiment_label"],
        "average_score": stats["overall_score"],
        "article_count": stats["article_count"],
        "bullish_pct": stats["bullish_pct"],
        "bearish_pct": stats["bearish_pct"],
        "neutral_pct": stats["neutral_pct"],
        "avg_uncertainty_risk": stats["avg_uncertainty_risk"],
        "window_days": stats["window_days"],
    }


app.include_router(news_router)
