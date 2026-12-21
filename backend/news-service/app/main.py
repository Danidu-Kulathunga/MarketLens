"""
MarketLens - Financial News & Market Intelligence Microservice
Owner: Member 3 (Financial News & Market Intelligence)
"""
from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
import psycopg
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime

from app.db import get_db
from app.repository import get_company_sentiment_stats
from app.routes import error_response, news_router

app = FastAPI(
    title="MarketLens News & Intelligence Service",
    description="Financial news aggregation, NLP-based sentiment analysis, and entity correlation",
    version="1.0.0"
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
        "timestamp": datetime.utcnow().isoformat()
    }

@app.get("/api/v1/news/articles", response_model=List[NewsArticle])
def get_articles(ticker: Optional[str] = None, limit: int = 10):
    return [
        {
            "id": "art-001",
            "title": "Tech Sector Rallies as Semiconductor Demand Accelerates Ahead of Earnings",
            "source": "Financial Times",
            "published_at": datetime.utcnow().isoformat(),
            "sentiment": "Bullish",
            "sentiment_score": 0.82,
            "tickers": ["AAPL", "NVDA", "MSFT"],
            "summary": "Analyst sentiment turns positive ahead of major tech product cycles and enterprise AI infrastructure spending."
        },
        {
            "id": "art-002",
            "title": "Federal Reserve Signals Data-Dependent Stance on Rate Cuts",
            "source": "Bloomberg",
            "published_at": datetime.utcnow().isoformat(),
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
