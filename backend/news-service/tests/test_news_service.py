import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "news-service"

def test_get_articles():
    response = client.get("/api/v1/news/articles")
    assert response.status_code == 200
    articles = response.json()
    assert isinstance(articles, list)
    assert len(articles) > 0
    assert "sentiment" in articles[0]

def test_get_sentiment(monkeypatch):
    from app import main as main_module
    from app.db import get_db

    def _override_get_db():
        yield object()

    app.dependency_overrides[get_db] = _override_get_db
    monkeypatch.setattr(
        main_module,
        "get_company_sentiment_stats",
        lambda conn, symbol, *, days=30: {
            "symbol": symbol,
            "window_days": days,
            "article_count": 1,
            "bullish_count": 1,
            "bearish_count": 0,
            "neutral_count": 0,
            "bullish_pct": 100.0,
            "bearish_pct": 0.0,
            "neutral_pct": 0.0,
            "overall_score": 0.5,
            "avg_uncertainty_risk": 0.1,
            "sentiment_label": "bullish",
        },
    )
    try:
        response = client.get("/api/v1/news/sentiment/AAPL")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    sentiment = response.json()
    assert sentiment["symbol"] == "AAPL"
    assert "average_score" in sentiment
