"""Deterministic FastAPI TestClient tests for News Service API v1 routes (no DB required)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from app import main as main_module
from app import routes as routes_module
from app.db import get_db
from app.main import app
from app.schemas import (
    Article,
    CompanyContextProfile,
    NewsContextItem,
    StockNewsContext,
)


class _DummyConn:
    """Stub DB connection injected via FastAPI dependency override."""


@pytest.fixture()
def client():
    def _override_get_db():
        yield _DummyConn()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


def _sample_article(*, article_id=None, symbol: str = "COMB.N0000") -> Article:
    return Article(
        id=article_id or uuid4(),
        title="Commercial Bank net profit rises 25 pct in Q3",
        source="EconomyNext",
        published_at=datetime(2026, 12, 20, 9, 30, 0, tzinfo=timezone.utc),
        url="https://economynext.com/commercial-bank-q3-profit",
        summary="Strong net interest income drove earnings growth.",
        company_symbols=[symbol],
        category="Banking",
    )


def _sample_context(symbol: str = "COMB.N0000", days: int = 14) -> StockNewsContext:
    now = datetime(2026, 12, 21, 10, 0, 0, tzinfo=timezone.utc)
    return StockNewsContext(
        company_profile=CompanyContextProfile(
            symbol=symbol,
            name="COMMERCIAL BANK OF CEYLON PLC",
            base_symbol=symbol.split(".", 1)[0],
            gics_sector_code="4010",
            gics_sector_name="Banks",
            secondary_sectors=[],
            operating_segments=["Commercial Banking"],
            macro_sensitivities=["Sri Lanka interest rates & CBSL monetary policy"],
        ),
        window_days=days,
        generated_at=now,
        tier_counts={"stock": 1, "sector": 0, "sri_lanka": 0, "global": 0},
        dropped_noise_counts={"stock": 0, "sector": 0, "sri_lanka": 0, "global": 0},
        deduped_story_count=0,
        context_hash_sha256="a" * 64,
        items=[
            NewsContextItem(
                ref_id=1,
                tier="stock",
                article_id=uuid4(),
                source="EconomyNext",
                published_at=datetime(2026, 12, 20, 9, 30, 0, tzinfo=timezone.utc),
                title="Commercial Bank net profit rises 25 pct in Q3",
                summary="Strong net interest income drove earnings growth.",
                url="https://economynext.com/commercial-bank-q3-profit",
                sector_codes=["4010"],
                event_types=["earnings"],
                polarity_score=0.61,
                uncertainty_risk_score=0.05,
                relevance_score=11.4,
                selection_reason="Direct COMB mention in headline via company_alias ('Commercial Bank', conf 0.95)",
            )
        ],
    )


# ---------------------------------------------------------------------------
# 1. GET /api/v1/news/latest
# ---------------------------------------------------------------------------

def test_latest_news_returns_camel_case_envelope(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    article = _sample_article()
    captured: dict[str, Any] = {}

    def _fake_list_articles(conn, **kwargs):
        captured.update(kwargs)
        return [article], 25

    monkeypatch.setattr(routes_module, "list_articles", _fake_list_articles)

    resp = client.get("/api/v1/news/latest?page=2&pageSize=10&source=EconomyNext")
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["error"] is None

    pagination = body["data"]["pagination"]
    assert pagination == {
        "page": 2,
        "pageSize": 10,
        "totalItems": 25,
        "totalPages": 3,
    }
    item = body["data"]["items"][0]
    assert item["publishedAt"].endswith("Z")
    assert item["companySymbols"] == ["COMB.N0000"]
    assert captured["source"] == "EconomyNext"
    assert captured["page"] == 2
    assert captured["page_size"] == 10


def test_latest_news_validation_errors(client: TestClient):
    resp_extra = client.get("/api/v1/news/latest?foo=bar")
    assert resp_extra.status_code == 400
    assert resp_extra.json()["error"]["code"] == "VALIDATION_ERROR"

    resp_page_zero = client.get("/api/v1/news/latest?page=0")
    assert resp_page_zero.status_code == 400
    assert resp_page_zero.json()["error"]["code"] == "VALIDATION_ERROR"

    resp_page_size = client.get("/api/v1/news/latest?pageSize=101")
    assert resp_page_size.status_code == 400
    assert resp_page_size.json()["error"]["code"] == "VALIDATION_ERROR"


# ---------------------------------------------------------------------------
# 2. GET /api/v1/news/search
# ---------------------------------------------------------------------------

def test_search_news_filters_symbol_and_utc_range(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    article = _sample_article()
    captured: dict[str, Any] = {}

    def _fake_list_articles(conn, **kwargs):
        captured.update(kwargs)
        return [article], 1

    monkeypatch.setattr(routes_module, "list_articles", _fake_list_articles)

    resp = client.get(
        "/api/v1/news/search"
        "?keyword=profit"
        "&symbol=comb.n0000"
        "&from=2026-12-01T05:30:00%2B05:30"
        "&to=2026-12-20T18:00:00Z"
        "&sortBy=title"
        "&sortOrder=asc"
    )
    assert resp.status_code == 200
    assert resp.json()["success"] is True
    assert captured["keyword"] == "profit"
    assert captured["symbol"] == "COMB.N0000"
    assert captured["published_from"] == datetime(2026, 12, 1, 0, 0, 0, tzinfo=timezone.utc)
    assert captured["published_to"] == datetime(2026, 12, 20, 18, 0, 0, tzinfo=timezone.utc)
    assert captured["sort_by"] == "title"
    assert captured["sort_order"] == "asc"


def test_search_news_validation_and_invalid_symbol(client: TestClient):
    resp_sym = client.get("/api/v1/news/search?symbol=BAD")
    assert resp_sym.status_code == 400
    assert resp_sym.json()["error"]["code"] == "INVALID_SYMBOL"

    resp_range = client.get(
        "/api/v1/news/search?from=2026-12-21T00:00:00Z&to=2026-12-01T00:00:00Z"
    )
    assert resp_range.status_code == 400
    assert resp_range.json()["error"]["code"] == "VALIDATION_ERROR"

    resp_sort = client.get("/api/v1/news/search?sortBy=invalidField")
    assert resp_sort.status_code == 400
    assert resp_sort.json()["error"]["code"] == "VALIDATION_ERROR"


# ---------------------------------------------------------------------------
# 3. GET /api/v1/news/companies/{symbol}
# ---------------------------------------------------------------------------

def test_company_news_normalizes_symbol_and_validates(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    captured: dict[str, Any] = {}

    def _fake_list_articles(conn, **kwargs):
        captured.update(kwargs)
        return [_sample_article()], 1

    monkeypatch.setattr(routes_module, "list_articles", _fake_list_articles)

    resp = client.get("/api/v1/news/companies/comb.n0000")
    assert resp.status_code == 200
    assert resp.json()["success"] is True
    assert captured["symbol"] == "COMB.N0000"

    resp_bad = client.get("/api/v1/news/companies/BAD")
    assert resp_bad.status_code == 400
    assert resp_bad.json()["error"]["code"] == "INVALID_SYMBOL"

    resp_extra = client.get("/api/v1/news/companies/COMB.N0000?unexpected=1")
    assert resp_extra.status_code == 400
    assert resp_extra.json()["error"]["code"] == "VALIDATION_ERROR"


# ---------------------------------------------------------------------------
# 4. GET /api/v1/news/companies/{symbol}/context
# ---------------------------------------------------------------------------

def test_company_news_context_success_not_found_and_validation(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    captured: dict[str, Any] = {}

    def _fake_context(conn, symbol: str, *, days: int = 14):
        captured["symbol"] = symbol
        captured["days"] = days
        return _sample_context(symbol=symbol, days=days)

    monkeypatch.setattr(routes_module, "get_stock_news_context", _fake_context)

    resp = client.get("/api/v1/news/companies/comb.n0000/context?days=10")
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["error"] is None
    data = body["data"]
    assert data["companyProfile"]["symbol"] == "COMB.N0000"
    assert data["companyProfile"]["baseSymbol"] == "COMB"
    assert data["windowDays"] == 10
    assert data["tierCounts"] == {"stock": 1, "sector": 0, "sri_lanka": 0, "global": 0}
    assert data["contextHashSha256"] == "a" * 64
    assert data["generatedAt"].endswith("Z")
    assert len(data["items"]) == 1
    assert data["items"][0]["refId"] == 1
    assert data["items"][0]["publishedAt"].endswith("Z")
    assert captured == {"symbol": "COMB.N0000", "days": 10}

    resp_bad = client.get("/api/v1/news/companies/BAD/context")
    assert resp_bad.status_code == 400
    assert resp_bad.json()["error"]["code"] == "INVALID_SYMBOL"

    resp_days = client.get("/api/v1/news/companies/COMB.N0000/context?days=31")
    assert resp_days.status_code == 400
    assert resp_days.json()["error"]["code"] == "VALIDATION_ERROR"

    resp_extra = client.get("/api/v1/news/companies/COMB.N0000/context?foo=bar")
    assert resp_extra.status_code == 400
    assert resp_extra.json()["error"]["code"] == "VALIDATION_ERROR"

    monkeypatch.setattr(routes_module, "get_stock_news_context", lambda conn, symbol, *, days=14: None)
    resp_missing = client.get("/api/v1/news/companies/ZZZZ.N0000/context")
    assert resp_missing.status_code == 404
    assert resp_missing.json()["error"]["code"] == "NOT_FOUND"


# ---------------------------------------------------------------------------
# 5. GET /api/v1/news/{article_id}
# ---------------------------------------------------------------------------

def test_get_article_by_id_success_not_found_and_validation(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    article_id = uuid4()
    article = _sample_article(article_id=article_id)

    monkeypatch.setattr(
        routes_module,
        "get_article_by_id",
        lambda conn, aid: article if aid == article_id else None,
    )

    resp = client.get(f"/api/v1/news/{article_id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["id"] == str(article_id)

    resp_missing = client.get(f"/api/v1/news/{uuid4()}")
    assert resp_missing.status_code == 404
    assert resp_missing.json()["error"]["code"] == "NOT_FOUND"

    resp_bad_uuid = client.get("/api/v1/news/not-a-valid-uuid")
    assert resp_bad_uuid.status_code == 400
    assert resp_bad_uuid.json()["error"]["code"] == "VALIDATION_ERROR"

    resp_extra = client.get(f"/api/v1/news/{article_id}?foo=bar")
    assert resp_extra.status_code == 400
    assert resp_extra.json()["error"]["code"] == "VALIDATION_ERROR"


# ---------------------------------------------------------------------------
# 6. GET /api/v1/news/sentiment/{symbol}
# ---------------------------------------------------------------------------

def test_get_sentiment_returns_live_aggregated_stats_and_forwards_days(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    captured: dict[str, Any] = {}

    def _fake_sentiment_stats(conn, symbol: str, *, days: int = 30) -> dict[str, Any]:
        captured["symbol"] = symbol
        captured["days"] = days
        return {
            "symbol": "COMB.N0000",
            "window_days": days,
            "article_count": 8,
            "bullish_count": 6,
            "bearish_count": 1,
            "neutral_count": 1,
            "bullish_pct": 75.0,
            "bearish_pct": 12.5,
            "neutral_pct": 12.5,
            "overall_score": 0.425,
            "avg_uncertainty_risk": 0.1125,
            "sentiment_label": "bullish",
        }

    monkeypatch.setattr(main_module, "get_company_sentiment_stats", _fake_sentiment_stats)

    resp = client.get("/api/v1/news/sentiment/COMB.N0000?days=14")
    assert resp.status_code == 200
    assert resp.json() == {
        "symbol": "COMB.N0000",
        "overall_sentiment": "bullish",
        "average_score": 0.425,
        "article_count": 8,
        "bullish_pct": 75.0,
        "bearish_pct": 12.5,
        "neutral_pct": 12.5,
        "avg_uncertainty_risk": 0.1125,
        "window_days": 14,
    }
    assert captured == {"symbol": "COMB.N0000", "days": 14}
