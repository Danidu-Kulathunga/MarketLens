import time
import uuid

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import JWT_ALGORITHM, JWT_ISSUER
from app.core.errors import AppError
from app.db.base import Base
from app.db.session import get_db
from app.llm import LlmClient, LlmRequest, LlmResponse
from app.main import app
from app.models import User
from app.repositories import AIRepository
from app.routers.ai_chat import get_llm_client, get_market_context_client
from app.services.market_context import MarketContextClient, extract_symbol

TEST_JWT_SECRET = "test_secret_key_at_least_32_characters_long_1234"


class StubLlmClient(LlmClient):
    def __init__(self, outcome=None) -> None:
        self.outcome = outcome or LlmResponse(
            content="AAPL rose 0.83% on strong volume. Additional macro context is recommended.",
            provider="mock-llm",
            model="mock-v1",
            latency_ms=140,
            prompt_tokens=180,
            completion_tokens=32,
        )
        self.calls: list[LlmRequest] = []

    @property
    def provider_name(self) -> str:
        return "mock-llm"

    @property
    def model_name(self) -> str:
        return "mock-v1"

    def generate(self, request: LlmRequest) -> LlmResponse:
        self.calls.append(request)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def _make_token(user: User) -> str:
    now = int(time.time())
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
        "iss": JWT_ISSUER,
        "iat": now - 60,
        "exp": now + 900,
    }
    return jwt.encode(payload, TEST_JWT_SECRET, algorithm=JWT_ALGORITHM)


def _auth_header(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {_make_token(user)}"}


def _mock_market_transport(captured_auth: list[str] | None = None) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if captured_auth is not None and "authorization" in request.headers:
            captured_auth.append(request.headers["authorization"])
        path = request.url.path
        if path == "/api/v1/market/quote/AAPL":
            return httpx.Response(
                200,
                json={
                    "symbol": "AAPL",
                    "price": 224.23,
                    "change": 1.85,
                    "change_percent": 0.83,
                    "high_24h": 225.50,
                    "low_24h": 222.10,
                    "volume": 48291000,
                    "timestamp": "2026-12-22T00:00:00Z",
                },
            )
        if path == "/api/v1/market/indicators/AAPL":
            return httpx.Response(
                200,
                json={
                    "symbol": "AAPL",
                    "sma_50": 218.40,
                    "sma_200": 195.12,
                    "rsi_14": 58.4,
                    "macd": 2.15,
                    "signal": 1.80,
                },
            )
        if path == "/api/v1/market/history/AAPL":
            return httpx.Response(
                200,
                json=[
                    {"timestamp": "2026-12-15T00:00:00Z", "open": 215.0, "high": 217.0, "low": 214.0, "close": 216.0, "volume": 40000000},
                    {"timestamp": "2026-12-22T00:00:00Z", "open": 222.5, "high": 225.5, "low": 222.1, "close": 224.23, "volume": 48291000},
                ],
            )
        return httpx.Response(404, json={"detail": "Symbol not found"})

    return httpx.MockTransport(handler)


@pytest.fixture()
def chat_ctx(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", TEST_JWT_SECRET)
    monkeypatch.setenv("AUTH_STUB_ENABLED", "false")

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def enable_fks(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    stub_llm = StubLlmClient()
    captured_auth: list[str] = []
    market_client = MarketContextClient(
        base_url="http://market-service:8001",
        transport=_mock_market_transport(captured_auth),
    )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_llm_client] = lambda: stub_llm
    app.dependency_overrides[get_market_context_client] = lambda: market_client

    db: Session = TestingSessionLocal()
    analyst_a = User(email="alex@marketlens.io", password_hash="x", full_name="Alex", role="ROLE_ANALYST")
    analyst_b = User(email="maya@marketlens.io", password_hash="x", full_name="Maya", role="ROLE_ANALYST")
    data_mgr = User(email="nimal@marketlens.io", password_hash="x", full_name="Nimal", role="ROLE_DATA_MANAGER")
    db.add_all([analyst_a, analyst_b, data_mgr])
    db.commit()
    for user in (analyst_a, analyst_b, data_mgr):
        db.refresh(user)

    client = TestClient(app)
    try:
        yield {
            "client": client,
            "db": db,
            "analyst_a": analyst_a,
            "analyst_b": analyst_b,
            "data_mgr": data_mgr,
            "stub_llm": stub_llm,
            "captured_auth": captured_auth,
        }
    finally:
        db.close()
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_symbol_detection_handles_cashtags_tickers_and_ignores_stopwords():
    assert extract_symbol("Analyze $AAPL performance this week") == "AAPL"
    assert extract_symbol("How is MSFT trending?") == "MSFT"
    assert extract_symbol("tell me about nvda") == "NVDA"
    assert extract_symbol("What is the RSI and USD market trend today?") is None


def test_market_context_client_fetches_quote_indicators_history_and_forwards_auth():
    captured: list[str] = []
    client = MarketContextClient(
        base_url="http://market-service:8001",
        transport=_mock_market_transport(captured),
    )
    bundle = client.retrieve_context("Analyze AAPL", authorization_header="Bearer tok-123")

    assert bundle.symbol == "AAPL"
    assert captured and captured[0] == "Bearer tok-123"
    assert bundle.actual_data["quote"]["price"] == 224.23
    assert bundle.actual_data["indicators"]["rsi_14"] == 58.4
    assert bundle.actual_data["history_summary"]["candle_count"] == 2
    assert bundle.calculated_values["percentage_change"] == 0.83
    assert bundle.calculated_values["price_vs_sma_50_pct"] > 0
    assert bundle.calculated_values["history_period_return_pct"] > 0
    assert len(bundle.context_sources) == 3


def test_chat_happy_path_persists_history_and_separates_sections(chat_ctx):
    client = chat_ctx["client"]
    analyst_a = chat_ctx["analyst_a"]
    headers = _auth_header(analyst_a)

    res1 = client.post(
        "/api/v1/ai/chat",
        json={"conversation_id": None, "message": "Analyze recent AAPL performance."},
        headers=headers,
    )
    assert res1.status_code == 200
    body1 = res1.json()
    assert body1["status"] == "success"
    data1 = body1["data"]
    conv_id = data1["conversation_id"]
    assert data1["symbol"] == "AAPL"
    assert data1["actual_data"]["quote"]["price"] == 224.23
    assert "percentage_change" in data1["calculated_values"]
    assert "decision-support" in data1["ai_interpretation"]["disclaimer"].lower()
    assert len(data1["context_sources"]) == 3
    assert len(chat_ctx["captured_auth"]) >= 1

    # Follow-up turn inside same conversation
    res2 = client.post(
        "/api/v1/ai/chat",
        json={"conversation_id": conv_id, "message": "How does AAPL compare to its 50-day average?"},
        headers=headers,
    )
    assert res2.status_code == 200
    assert res2.json()["data"]["conversation_id"] == conv_id

    # List conversations -> 1 conversation
    listed = client.get("/api/v1/ai/conversations", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["data"]["pagination"]["total"] == 1

    # Get conversation detail -> 4 messages (2 user + 2 assistant)
    detail = client.get(f"/api/v1/ai/conversations/{conv_id}", headers=headers)
    assert detail.status_code == 200
    msgs = detail.json()["data"]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"]

    # Delete conversation -> subsequent GET returns 404
    deleted = client.delete(f"/api/v1/ai/conversations/{conv_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["data"]["deleted"] is True

    missing = client.get(f"/api/v1/ai/conversations/{conv_id}", headers=headers)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "CONVERSATION_NOT_FOUND"


def test_chat_missing_symbol_and_unavailable_m1_return_422_missing_context(chat_ctx):
    client = chat_ctx["client"]
    headers = _auth_header(chat_ctx["analyst_a"])

    # No symbol detected -> 422 AI_MISSING_CONTEXT
    res_no_sym = client.post("/api/v1/ai/chat", json={"message": "Hello, how are you today?"}, headers=headers)
    assert res_no_sym.status_code == 422
    assert res_no_sym.json()["error"]["code"] == "AI_MISSING_CONTEXT"
    assert "Traceback" not in res_no_sym.text

    # Symbol exists in question but M1 returns 404 -> 422 AI_MISSING_CONTEXT
    res_unknown = client.post("/api/v1/ai/chat", json={"message": "Analyze ZZZZ performance"}, headers=headers)
    assert res_unknown.status_code == 422
    assert res_unknown.json()["error"]["code"] == "AI_MISSING_CONTEXT"
    assert "Traceback" not in res_unknown.text

    # No orphan conversations created
    listed = client.get("/api/v1/ai/conversations", headers=headers)
    assert listed.json()["data"]["pagination"]["total"] == 0


def test_chat_llm_failures_return_clear_error_codes_without_stack_traces(chat_ctx):
    client = chat_ctx["client"]
    analyst_a = chat_ctx["analyst_a"]
    headers = _auth_header(analyst_a)

    failure_cases = [
        (AppError("AI_TIMEOUT", "The AI provider did not respond in time.", status_code=504), 504, "AI_TIMEOUT"),
        (AppError("AI_RATE_LIMITED", "Rate limited.", status_code=429), 429, "AI_RATE_LIMITED"),
        (AppError("AI_PROVIDER_ERROR", "Provider failed.", status_code=502), 502, "AI_PROVIDER_ERROR"),
        (RuntimeError("unexpected internal crash"), 502, "AI_PROVIDER_ERROR"),
    ]

    for exc, expected_status, expected_code in failure_cases:
        chat_ctx["stub_llm"].outcome = exc
        res = client.post("/api/v1/ai/chat", json={"message": "Analyze AAPL"}, headers=headers)
        assert res.status_code == expected_status
        body = res.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == expected_code
        assert "Traceback" not in res.text
        assert "unexpected internal crash" not in res.text

    # All 4 failed calls logged to ai_request_history
    logs = AIRepository(chat_ctx["db"]).list_request_history(analyst_a.id)
    assert len(logs) == 4


def test_chat_request_validation_enforces_length_limits(chat_ctx):
    client = chat_ctx["client"]
    headers = _auth_header(chat_ctx["analyst_a"])

    res_empty = client.post("/api/v1/ai/chat", json={"message": "   "}, headers=headers)
    assert res_empty.status_code == 422
    assert res_empty.json()["error"]["code"] == "VALIDATION_ERROR"

    res_too_long = client.post("/api/v1/ai/chat", json={"message": "A" * 1001}, headers=headers)
    assert res_too_long.status_code == 422
    assert res_too_long.json()["error"]["code"] == "VALIDATION_ERROR"


def test_chat_rbac_and_cross_user_isolation(chat_ctx):
    client = chat_ctx["client"]
    headers_a = _auth_header(chat_ctx["analyst_a"])
    headers_b = _auth_header(chat_ctx["analyst_b"])
    headers_dm = _auth_header(chat_ctx["data_mgr"])

    # Unauthenticated -> 401
    assert client.post("/api/v1/ai/chat", json={"message": "Analyze AAPL"}).status_code == 401

    # Non-analyst role (ROLE_DATA_MANAGER) -> 403 FORBIDDEN
    res_dm = client.post("/api/v1/ai/chat", json={"message": "Analyze AAPL"}, headers=headers_dm)
    assert res_dm.status_code == 403
    assert res_dm.json()["error"]["code"] == "FORBIDDEN"

    # Analyst A creates a conversation
    created = client.post("/api/v1/ai/chat", json={"message": "Analyze AAPL"}, headers=headers_a)
    assert created.status_code == 200
    conv_id = created.json()["data"]["conversation_id"]

    # Analyst B sees 0 conversations and gets 403 FORBIDDEN on every direct attempt
    assert client.get("/api/v1/ai/conversations", headers=headers_b).json()["data"]["pagination"]["total"] == 0
    assert client.get(f"/api/v1/ai/conversations/{conv_id}", headers=headers_b).status_code == 403
    assert client.delete(f"/api/v1/ai/conversations/{conv_id}", headers=headers_b).status_code == 403
    hijack = client.post(
        "/api/v1/ai/chat",
        json={"conversation_id": conv_id, "message": "Hijack AAPL"},
        headers=headers_b,
    )
    assert hijack.status_code == 403
    assert hijack.json()["error"]["code"] == "FORBIDDEN"

    # Analyst A's conversation is still intact
    assert client.get(f"/api/v1/ai/conversations/{conv_id}", headers=headers_a).status_code == 200