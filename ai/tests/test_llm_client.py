import httpx
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import AppError
from app.db.base import Base
from app.llm import (
    DECISION_SUPPORT_SYSTEM_PROMPT,
    LlmClient,
    LlmRequest,
    LlmResponse,
    OpenAICompatibleLlmClient,
    TrackedLlmService,
    build_financial_prompt,
)
from app.models import AIRequestHistory, User
from app.repositories import AIRepository


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", future=True)

    @event.listens_for(engine, "connect")
    def enable_fks(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def _create_user(db: Session) -> User:
    user = User(
        email="alex.silva@marketlens.io",
        password_hash="mock",
        full_name="Alex Silva",
        role="ROLE_ANALYST",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _sample_request() -> LlmRequest:
    return build_financial_prompt(
        user_question="Analyze recent AAPL price movement.",
        actual_data={"symbol": "AAPL", "current_price": 225.0, "previous_close": 220.0},
        calculated_values={"percentage_change": 2.27},
        context_sources=[{"service": "market-service", "type": "stock_quote", "symbol": "AAPL"}],
    )


def test_prompt_builder_labels_sections_and_enforces_guardrails():
    req = _sample_request()

    # Section labels present in exact order
    idx_actual = req.user_prompt.index("=== ACTUAL MARKETLENS DATA ===")
    idx_calc = req.user_prompt.index("=== CALCULATED VALUES ===")
    idx_sources = req.user_prompt.index("=== CONTEXT SOURCES ===")
    idx_question = req.user_prompt.index("=== USER QUESTION ===")
    idx_instruction = req.user_prompt.index("=== INTERPRETATION INSTRUCTION ===")
    assert idx_actual < idx_calc < idx_sources < idx_question < idx_instruction
    assert '"current_price": 225.0' in req.user_prompt
    assert '"percentage_change": 2.27' in req.user_prompt

    # System prompt enforces decision-support guardrails
    sys_lower = req.system_prompt.lower()
    assert req.system_prompt == DECISION_SUPPORT_SYSTEM_PROMPT
    assert "decision-support" in sys_lower
    assert "never promise guaranteed outcomes" in sys_lower
    assert "unsupported metrics" in sys_lower

    with pytest.raises(ValueError):
        build_financial_prompt(user_question="   ", actual_data={"symbol": "AAPL"})


def test_llm_client_requires_api_key_from_env_only(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    called = False

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={})

    client = OpenAICompatibleLlmClient(transport=httpx.MockTransport(handler))
    with pytest.raises(AppError) as exc_info:
        client.generate(_sample_request())

    assert exc_info.value.code == "AI_PROVIDER_ERROR"
    assert exc_info.value.status_code == 502
    assert called is False

    # Placeholder value from .env.example is also rejected
    monkeypatch.setenv("LLM_API_KEY", "your_llm_api_key_here")
    with pytest.raises(AppError) as exc_info_placeholder:
        client.generate(_sample_request())
    assert exc_info_placeholder.value.code == "AI_PROVIDER_ERROR"


def test_llm_client_success_parses_content_and_usage(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-test-secret-key")
    captured_headers = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_headers.update(dict(request.headers))
        return httpx.Response(
            200,
            json={
                "model": "llama-3.1-8b-instant",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "AAPL moved up 2.27% from its prior close. Further indicators are needed.",
                        }
                    }
                ],
                "usage": {"prompt_tokens": 120, "completion_tokens": 45},
            },
        )

    client = OpenAICompatibleLlmClient(
        provider="groq",
        base_url="https://mock.llm/v1",
        model="llama-3.1-8b-instant",
        transport=httpx.MockTransport(handler),
    )
    res = client.generate(_sample_request())

    assert captured_headers["authorization"] == "Bearer sk-test-secret-key"
    assert "AAPL moved up 2.27%" in res.content
    assert res.provider == "groq"
    assert res.model == "llama-3.1-8b-instant"
    assert res.prompt_tokens == 120
    assert res.completion_tokens == 45
    assert res.latency_ms >= 0


def test_llm_client_retries_with_exponential_backoff_and_recovers(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-test-secret-key")
    attempts = 0
    delays: list[float] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, json={"error": "overloaded"})
        if attempts == 2:
            return httpx.Response(429, json={"error": "rate_limit"})
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "Recovered interpretation."}}],
                "usage": {"prompt_tokens": 80, "completion_tokens": 20},
            },
        )

    client = OpenAICompatibleLlmClient(
        max_retries=2,
        backoff_base_seconds=0.5,
        transport=httpx.MockTransport(handler),
        sleep_fn=delays.append,
    )
    res = client.generate(_sample_request())

    assert attempts == 3
    assert delays == [0.5, 1.0]
    assert res.content == "Recovered interpretation."


def test_llm_client_timeout_retries_and_maps_to_504(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-test-secret-key")
    attempts = 0
    delays: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("provider timed out", request=request)

    client = OpenAICompatibleLlmClient(
        max_retries=2,
        backoff_base_seconds=0.5,
        transport=httpx.MockTransport(handler),
        sleep_fn=delays.append,
    )
    with pytest.raises(AppError) as exc_info:
        client.generate(_sample_request())

    assert attempts == 3
    assert delays == [0.5, 1.0]
    assert exc_info.value.code == "AI_TIMEOUT"
    assert exc_info.value.status_code == 504


def test_llm_client_rate_limit_maps_to_429(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-test-secret-key")
    attempts = 0
    delays: list[float] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(429, json={"error": "too many requests"})

    client = OpenAICompatibleLlmClient(
        max_retries=2,
        backoff_base_seconds=0.25,
        transport=httpx.MockTransport(handler),
        sleep_fn=delays.append,
    )
    with pytest.raises(AppError) as exc_info:
        client.generate(_sample_request())

    assert attempts == 3
    assert delays == [0.25, 0.5]
    assert exc_info.value.code == "AI_RATE_LIMITED"
    assert exc_info.value.status_code == 429


def test_llm_client_non_retryable_401_fails_fast_without_leaking_key(monkeypatch):
    secret = "sk-super-secret-do-not-leak"
    monkeypatch.setenv("LLM_API_KEY", secret)
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(401, json={"error": f"bad key {secret}"})

    client = OpenAICompatibleLlmClient(
        max_retries=2,
        transport=httpx.MockTransport(handler),
        sleep_fn=lambda _: None,
    )
    with pytest.raises(AppError) as exc_info:
        client.generate(_sample_request())

    assert attempts == 1
    assert exc_info.value.code == "AI_PROVIDER_ERROR"
    assert exc_info.value.status_code == 502
    assert secret not in exc_info.value.message


def test_llm_client_malformed_response_maps_to_502(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-test-secret-key")

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": []})

    client = OpenAICompatibleLlmClient(
        max_retries=2,
        transport=httpx.MockTransport(handler),
        sleep_fn=lambda _: None,
    )
    with pytest.raises(AppError) as exc_info:
        client.generate(_sample_request())

    assert exc_info.value.code == "AI_PROVIDER_ERROR"
    assert exc_info.value.status_code == 502


def test_tracked_llm_service_logs_success_and_failures_without_secrets_or_pii(db_session: Session):
    user = _create_user(db_session)
    repo = AIRepository(db_session)
    conv = repo.create_conversation(user_id=user.id, title="AAPL Research")

    class FakeLlmClient(LlmClient):
        def __init__(self, outcome):
            self._outcome = outcome

        @property
        def provider_name(self) -> str:
            return "mock-provider"

        @property
        def model_name(self) -> str:
            return "mock-model-v1"

        def generate(self, request: LlmRequest) -> LlmResponse:
            if isinstance(self._outcome, Exception):
                raise self._outcome
            return self._outcome

    # 1. Success call logged with token counts & latency
    ok_service = TrackedLlmService(
        db_session,
        client=FakeLlmClient(
            LlmResponse(
                content="Decision-support summary.",
                provider="mock-provider",
                model="mock-model-v1",
                latency_ms=215,
                prompt_tokens=110,
                completion_tokens=40,
            )
        ),
    )
    ok_res = ok_service.generate_for_user(
        user_id=user.id,
        conversation_id=conv.id,
        request=_sample_request(),
    )
    assert ok_res.content == "Decision-support summary."

    # 2. Timeout failure logged as status="timeout", error_code="AI_TIMEOUT"
    timeout_service = TrackedLlmService(
        db_session,
        client=FakeLlmClient(AppError("AI_TIMEOUT", "Timed out.", status_code=504)),
    )
    with pytest.raises(AppError):
        timeout_service.generate_for_user(user_id=user.id, conversation_id=conv.id, request=_sample_request())

    # 3. Rate-limit failure logged as status="rate_limited", error_code="AI_RATE_LIMITED"
    rate_service = TrackedLlmService(
        db_session,
        client=FakeLlmClient(AppError("AI_RATE_LIMITED", "Rate limited.", status_code=429)),
    )
    with pytest.raises(AppError):
        rate_service.generate_for_user(user_id=user.id, conversation_id=conv.id, request=_sample_request())

    logs = repo.list_request_history(user.id)
    assert len(logs) == 3
    statuses = {(entry.status, entry.error_code) for entry in logs}
    assert statuses == {
        ("success", None),
        ("timeout", "AI_TIMEOUT"),
        ("rate_limited", "AI_RATE_LIMITED"),
    }

    # Verify schema contains only metadata + user_id (no secrets, no email/prompt PII columns)
    column_names = {col.name for col in AIRequestHistory.__table__.columns}
    assert "api_key" not in column_names
    assert "prompt" not in column_names
    assert "email" not in column_names
    assert "user_id" in column_names