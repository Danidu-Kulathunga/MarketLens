# MarketLens — AI, Notifications & Dashboard Service (`ai-service`)

FastAPI microservice (`:8004`) powering Sprint 1 **Grounded AI Financial Assistant**, **User Notifications**, and **Dashboard Aggregation** (plus Sprint 2 ML prediction endpoints).

For detailed request/response schemas and database design, see:
- [Sprint 1 API Contracts](../docs/api/MEMBER4_SPRINT_API_CONTRACTS.md)
- [Database ER Diagram](../docs/architecture/MEMBER4_ER_DIAGRAM.md)
- [Auth Contract (Member 5)](../docs/api/AUTH_CONTRACT.md)
- [Sprint 1 Demo Script & Integration Notes](../docs/development/MEMBER4_SPRINT1_DEMO_AND_RETRO.md)

---

## 1. Architecture & Directory Structure

```text
ai/
├── alembic/                      # Database migrations (scoped to M4 tables)
│   ├── env.py
│   └── versions/
│       └── 0001_m4_ai_and_notifications.py
├── app/
│   ├── auth.py                   # M5 JWT verification (HS256) + RBAC dependencies
│   ├── main.py                   # FastAPI app, exception handlers, router registration
│   ├── core/
│   │   ├── errors.py             # AppError + standardized { status, error, meta } handlers
│   │   └── responses.py          # Standard success/error response envelope helpers
│   ├── db/
│   │   ├── base.py               # SQLAlchemy Base + portable JSONB/JSON type
│   │   └── session.py            # DB engine and FastAPI session dependency
│   ├── llm/                      # M4-04 Provider-agnostic LLM integration
│   │   ├── interface.py          # LlmClient ABC, LlmRequest, LlmResponse
│   │   ├── prompts.py            # Decision-support system prompt + sectioned prompt builder
│   │   ├── client.py             # OpenAI-compatible HTTP client (timeout, retry/backoff, error mapping)
│   │   └── service.py            # TrackedLlmService (logs telemetry to ai_request_history)
│   ├── models/                   # SQLAlchemy ORM models (FK -> users.id)
│   │   ├── user.py
│   │   ├── ai_models.py          # ai_conversations, ai_messages, ai_analyses, ai_request_history
│   │   └── notification.py       # notifications + composite index (user_id, read_at)
│   ├── repositories/             # Owner-scoped persistence layer
│   │   ├── ai_repository.py
│   │   └── notification_repository.py
│   ├── routers/
│   │   ├── ai_chat.py            # M4-05 POST /api/v1/ai/chat & /conversations CRUD
│   │   ├── dashboard.py          # M4-06 GET /api/v1/dashboard widget aggregation
│   │   └── notifications.py      # M4-03 /api/v1/notifications + internal event ingestion
│   ├── schemas/                  # Pydantic v2 request/response contracts
│   └── services/
│       ├── market_context.py     # M1 context retrieval (quote, indicators, history, deterministic math)
│       ├── ai_chat_service.py    # Grounded chat orchestration & persistence
│       ├── dashboard_service.py  # Per-widget timeout & partial-failure isolation
│       └── notification_service.py
├── tests/                        # Pytest suite (40 tests: unit, API, security, repositories)
├── alembic.ini
├── Dockerfile
├── pytest.ini
└── requirements.txt
```

---

## 2. Environment Variables & LLM Configuration

All secrets are supplied strictly via environment variables (`.env` locally, secret manager in deployment). **Never commit `.env` or real API keys to Git.** Copy [`.env.example`](../.env.example) to `.env` before running Docker Compose.

### LLM Provider Settings (`M4-04`)

`ai-service` uses a provider-agnostic `LlmClient` interface with an OpenAI-compatible implementation (`OpenAICompatibleLlmClient`). You can point it at **Groq**, **OpenAI**, **OpenRouter**, or local **Ollama** purely through environment variables — with zero code changes:

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `LLM_PROVIDER` | No | `openai-compatible` | Provider identifier logged in telemetry (`ai_request_history`). |
| `LLM_BASE_URL` | No | `https://api.groq.com/openai/v1` | OpenAI-compatible base URL (e.g., `https://api.openai.com/v1` or `http://host.docker.internal:11434/v1` for Ollama). |
| `LLM_MODEL` | No | `llama-3.1-8b-instant` | Model ID requested from the provider. |
| `LLM_API_KEY` | **Yes** *(for live AI chat)* | *(empty)* | Secret API key read strictly from environment. Never logged, returned in errors, or committed. |
| `LLM_TIMEOUT_SECONDS` | No | `15` | Per-attempt HTTP timeout before retry/failure mapping (`504 AI_TIMEOUT`). |
| `LLM_MAX_RETRIES` | No | `2` | Bounded retries with exponential backoff on timeouts, `429`, and `5xx`. |

### Service, Auth & Database Settings

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `DATABASE_URL` | Yes | `postgresql+psycopg2://...` | SQLAlchemy connection string for PostgreSQL / TimescaleDB. |
| `JWT_SECRET` | Yes | `dev-only-secret-change-me-0123456789abcdef` | Shared HS256 signing key matching `user-auth-service` (`M5`). |
| `AUTH_STUB_ENABLED` | No | `false` | Local dev override (`X-Debug-User-Id` / `X-Debug-Role`). Must stay `false` in staging/production. |
| `INTERNAL_API_KEY` | Yes | `marketlens-internal-dev-key` | Shared internal service header (`X-Internal-Service-Key`) for `POST /api/v1/notifications/internal/events`. |
| `MARKET_SERVICE_URL` | No | `http://market-service:8001` | Internal Docker URL for Member 1's Market Data Service. |
| `PIPELINE_SERVICE_URL` | No | `http://pipeline-service:8003` | Internal Docker URL for Data Pipeline Service. |

---

## 3. API Endpoints Summary

All public routes return the canonical `{ status, data | error, meta }` envelope and validate Member 5 JWTs (`Authorization: Bearer <token>`).

### Grounded AI Chat (`M4-05` — `ROLE_ANALYST`)
- `POST /api/v1/ai/chat` — Detects ticker symbol, retrieves M1 market data, computes deterministic metrics, calls the LLM with decision-support guardrails, persists `ai_conversations` / `ai_messages` / `ai_analyses` / `ai_request_history`, and returns separated `actual_data`, `calculated_values`, and `interpretation`.
- `GET /api/v1/ai/conversations` — Paginated list of the authenticated user's conversations.
- `GET /api/v1/ai/conversations/{conversation_id}` — Conversation detail with ordered message history (owner-only; `403 FORBIDDEN` on cross-user access).
- `DELETE /api/v1/ai/conversations/{conversation_id}` — Deletes conversation and messages while retaining audit history (`ai_analyses`, `ai_request_history`).

### Notifications (`M4-03` — `ROLE_ANALYST`, `ROLE_DATA_MANAGER`, `ROLE_ADMIN`)
- `GET /api/v1/notifications` — Paginated user notifications (`limit`, `offset`, `include_archived`).
- `GET /api/v1/notifications/{notification_id}` — Get a single notification owned by the current user.
- `GET /api/v1/notifications/unread-count` — Active unread count for header/dashboard badges.
- `PATCH /api/v1/notifications/{notification_id}/read` — Mark single notification read.
- `PATCH /api/v1/notifications/read-all` — Mark all unread notifications read.
- `PATCH /api/v1/notifications/{notification_id}/archive` — Archive notification.
- `DELETE /api/v1/notifications/{notification_id}` — Delete notification.
- `POST /api/v1/notifications/internal/events` — **Internal only** (blocked `403` at Nginx; requires `X-Internal-Service-Key`). Accepts Member 2's `AlertTriggerEvent` payload (`PRICE_ALERT` / `SYSTEM_ALERT`).

### Dashboard Aggregation (`M4-06` — `ROLE_ANALYST`, `ROLE_DATA_MANAGER`, `ROLE_ADMIN`)
- `GET /api/v1/dashboard` — Returns independent widgets (`market_overview`, `notifications_summary`, `portfolio_summary`, `watchlist_summary`, `news_sentiment`, `ai_insights`) with per-widget `{ status, data, error }`, hard wall-clock timeouts, and partial-failure isolation.

Interactive Swagger docs are available at `http://localhost:8004/docs` when running locally.

---

## 4. Database Migrations (Alembic)

Migrations are scoped exclusively to Member 4's 5 tables (`ai_conversations`, `ai_messages`, `ai_analyses`, `ai_request_history`, `notifications`) so they never collide with Member 5 (`users`) or Member 2 (`portfolios`):

```powershell
# Apply migrations
docker compose exec ai-service alembic upgrade head

# Verify rollback & re-apply cleanly
docker compose exec ai-service alembic downgrade base
docker compose exec ai-service alembic upgrade head
```

---

## 5. Running & Testing Locally (Docker)

```powershell
# Start required services from repo root
docker compose up -d postgres market-service pipeline-service ai-service

# Run full pytest suite (40 tests: AI chat, context retrieval, LLM failures, dashboard, notifications, repositories)
docker compose exec ai-service pytest -v

# Run Python bytecode syntax check (built-in)
docker compose exec ai-service python -m compileall -q app tests
# (GitHub Actions ci-backend.yml also installs and runs flake8 on app/ and tests/)
```
