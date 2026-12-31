# MarketLens — Member 4 Sprint 1 Demo Script, Integration Check & Retro Notes

| | |
| :--- | :--- |
| **Card** | `M4-09` (Quality, Integration & Documentation) |
| **Owner** | Member 4 (AI Financial Assistant, Notifications & Dashboard Aggregation) |
| **Scope** | `M4-01` through `M4-09` (`ai-service` + `frontend`) |

---

## 1. Cross-Team Integration Check Matrix

| Module / Owner | Integration Boundary | Verification Performed | Status |
| :--- | :--- | :--- | :---: |
| **Member 1** (`market-service:8001`) | `GET /api/v1/market/quote/{symbol}`, `GET /api/v1/market/indicators/{symbol}`, optional `GET /api/v1/market/history/{symbol}` | Verified live container-to-container call from `ai-service` to `market-service` over `marketlens-network` (`AAPL` quote `224.23` + 6 deterministic metrics computed). Unwrapper supports both M1's current flat JSON and canonical `{ status, data }` envelope; missing `/history` degrades gracefully. | **Verified** |
| **Member 2** (`portfolio-service:8005` / `PORTFOLIO_CONTRACT.md` §5.2) | `AlertTriggerEvent` → `POST /api/v1/notifications/internal/events` | Verified 1-to-1 field match between M2's contract payload (`user_id`, `type`, `title`, `message`, `link`, `timestamp`) and `NotificationEventIn`. Validated relative `link` guard, `X-Internal-Service-Key` auth, and Nginx `403` public block on `/api/v1/notifications/internal/`. | **Verified** |
| **Member 5** (`user-auth-service:8080` / `AUTH_CONTRACT.md` + `docs/auth-for-services.md`) | HS256 JWT validation, claims (`sub`, `role`, `iss="marketlens-auth"`, `exp`), RBAC, `401/403` error envelope | Aligned `ai-service` fallback `JWT_SECRET` in `docker-compose.yml` to match `user-auth-service` (`dev-only-secret-change-me-0123456789abcdef`). Verified `ROLE_ANALYST` enforcement on `/api/v1/ai/**`, 3-role access on `/api/v1/notifications/**` and `/api/v1/dashboard`, and `403 FORBIDDEN` on cross-user access. | **Verified & Fixed** |

---

## 2. Reproducible Sprint 1 Demo Script

This demo exercises the full Member 4 Sprint 1 vertical slice end-to-end:
> **Ask about a symbol → History persisted → Notification received → Dashboard with one widget failing**

### Prerequisites
1. Copy `.env.example` to `.env` and configure `LLM_API_KEY` (e.g., a free Groq key with `LLM_BASE_URL=https://api.groq.com/openai/v1` and `LLM_MODEL=llama-3.1-8b-instant`, or local Ollama). Never commit `.env`.
2. Start the backend containers and run migrations:
   ```powershell
   docker compose up -d postgres market-service pipeline-service ai-service
   docker compose exec ai-service alembic upgrade head
   ```
3. Obtain a valid `ROLE_ANALYST` JWT token (either from Member 5's `POST /api/v1/auth/login` or, for isolated local demo, mint a short-lived dev JWT matching `JWT_SECRET` for a seeded user in `users`):
   ```powershell
   # Generate a 15-minute demo JWT and seed a demo analyst user if not present
   $DEMO_USER_ID = "11111111-1111-4111-8111-111111111111"
   docker compose exec postgres psql -U marketlens_admin -d marketlens -c "INSERT INTO users (id, email, password_hash, full_name, role) VALUES ('$DEMO_USER_ID', 'demo-analyst@marketlens.io', 'demo_hash', 'Demo Analyst', 'ROLE_ANALYST') ON CONFLICT (id) DO NOTHING;"
   $TOKEN = docker compose exec ai-service python -c "import os, time, jwt; print(jwt.encode({'sub':'$DEMO_USER_ID','email':'demo-analyst@marketlens.io','role':'ROLE_ANALYST','iss':'marketlens-auth','exp':int(time.time())+900}, os.environ['JWT_SECRET'], algorithm='HS256'))"
   ```

---

### Scene 1 — Ask About a Symbol (Grounded AI Chat + M1 Context)
**API Check:**
```powershell
$chatBody = @{ message = "Analyze AAPL momentum and key moving averages" } | ConvertTo-Json
$chatRes = Invoke-RestMethod -Method Post -Uri "http://localhost:8004/api/v1/ai/chat" `
  -Headers @{ Authorization = "Bearer $TOKEN"; "Content-Type" = "application/json" } `
  -Body $chatBody
$chatRes.data | ConvertTo-Json -Depth 6
```

**What to point out during the demo:**
- `actual_data` contains live `AAPL` quote (`price: 224.23`) and technical indicators (`sma_50`, `sma_200`, `rsi_14`, `macd`) fetched from Member 1's `market-service`.
- `calculated_values` contains deterministic server-side math (`previous_close`, `percentage_change`, `price_vs_sma_50_pct`, `price_vs_sma_200_pct`).
- `interpretation` contains cautious decision-support wording with a `disclaimer` (no guaranteed outcomes).
- In the frontend (`/ai-analyst`), all three sections render as distinct visual cards under the persistent decision-support banner.

---

### Scene 2 — History Persisted (Reload & Inspect Conversation)
**API Check:**
```powershell
# List saved conversations
$convList = Invoke-RestMethod -Method Get -Uri "http://localhost:8004/api/v1/ai/conversations" `
  -Headers @{ Authorization = "Bearer $TOKEN" }
$convId = $convList.data.items[0].id

# Fetch full conversation detail with user + assistant messages
Invoke-RestMethod -Method Get -Uri "http://localhost:8004/api/v1/ai/conversations/$convId" `
  -Headers @{ Authorization = "Bearer $TOKEN" } | ConvertTo-Json -Depth 6
```

**What to point out during the demo:**
- Both the user prompt and grounded assistant response survived in PostgreSQL (`ai_conversations`, `ai_messages`, `ai_analyses`, `ai_request_history`).
- Refreshing `/ai-analyst` in the browser reloads the conversation in the left sidebar; selecting it restores the structured message card.
- Request telemetry (latency, provider, model, token usage, status) is logged in `ai_request_history` with zero API keys or PII beyond `user_id`.

---

### Scene 3 — Notification Received (M2 Alert Event → Unread Badge → Mark Read)
**API Check:**
```powershell
# 1. Emit Member 2's AlertTriggerEvent payload to the internal notification endpoint
$eventBody = @{
  user_id   = $DEMO_USER_ID
  type      = "PRICE_ALERT"
  title     = "AAPL Price Alert"
  message   = "AAPL crossed above target price $220.00 (current: $224.23)."
  link      = "/markets/AAPL"
  timestamp = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
} | ConvertTo-Json

Invoke-RestMethod -Method Post -Uri "http://localhost:8004/api/v1/notifications/internal/events" `
  -Headers @{ "X-Internal-Service-Key" = "marketlens-internal-dev-key"; "Content-Type" = "application/json" } `
  -Body $eventBody | ConvertTo-Json -Depth 4

# 2. Verify unread count increments and list shows the new alert
Invoke-RestMethod -Method Get -Uri "http://localhost:8004/api/v1/notifications/unread-count" `
  -Headers @{ Authorization = "Bearer $TOKEN" } | ConvertTo-Json

$notifList = Invoke-RestMethod -Method Get -Uri "http://localhost:8004/api/v1/notifications" `
  -Headers @{ Authorization = "Bearer $TOKEN" }
$notifId = $notifList.data.items[0].id

# 3. Mark notification read
Invoke-RestMethod -Method Patch -Uri "http://localhost:8004/api/v1/notifications/$notifId/read" `
  -Headers @{ Authorization = "Bearer $TOKEN" } | ConvertTo-Json -Depth 4
```

**What to point out during the demo:**
- Public calls to `/api/v1/notifications/internal/events` through Nginx (`http://localhost/api/v1/notifications/internal/events`) return `403 FORBIDDEN`.
- In the frontend, the header bell badge increments immediately, `/notifications` shows the `Price Alert` type badge, timestamp, and non-color-only `Unread` badge + icon, and clicking **Mark read** / **Mark all read** / **Archive** / **Delete** updates counts immediately.

---

### Scene 4 — Dashboard With One Widget Failing (Partial-Failure Isolation)
**API Check:**
```powershell
# 1. Healthy baseline: market_overview=success AND notifications_summary=success
Invoke-RestMethod -Method Get -Uri "http://localhost:8004/api/v1/dashboard" `
  -Headers @{ Authorization = "Bearer $TOKEN" } | ConvertTo-Json -Depth 6

# 2. Simulate Member 1's market-service outage
docker compose stop market-service

# 3. Call /api/v1/dashboard again -> HTTP 200 with ONLY market_overview in error state!
Invoke-RestMethod -Method Get -Uri "http://localhost:8004/api/v1/dashboard" `
  -Headers @{ Authorization = "Bearer $TOKEN" } | ConvertTo-Json -Depth 6

# 4. Restore market-service after demo
docker compose start market-service
```

**What to point out during the demo:**
- Even while `market-service` is down, `GET /api/v1/dashboard` still returns **`HTTP 200`**:
  - `market_overview`: `{ "status": "error", "data": null, "error": { "code": "SERVICE_UNAVAILABLE", ... } }`
  - `notifications_summary`: `{ "status": "success", "data": { "unread_count": ..., "recent": [...] }, "error": null }`
  - Sprint 2 widgets (`portfolio_summary`, `watchlist_summary`, `news_sentiment`, `ai_insights`): `{ "status": "unavailable", ... }`
- The Dashboard UI remains usable, displays notifications cleanly, and provides a per-widget **Retry** button on failure.

---

## 3. Quality Verification Commands

```powershell
# Backend tests (40 passed) + syntax check (GitHub Actions ci-backend.yml also runs flake8)
docker compose exec ai-service pytest -v
docker compose exec ai-service python -m compileall -q app tests

# Frontend tests (10 passed) + TypeScript & Vite build (0 errors)
cd frontend
npm test
npm run build
```

---

## 4. Sprint 1 Retrospective Notes (Ready for Trello Goal Card)

> Copy-paste the block below onto your Sprint 1 Goal card:

```markdown
### Member 4 — Sprint 1 Retrospective Notes (AI, Notifications & Dashboard)

**What Went Well**
- Delivered all 9 Sprint 1 cards (`M4-01`–`M4-09`) end-to-end across contracts, Alembic migrations, FastAPI services, and React/TypeScript UI.
- Built a provider-agnostic `LlmClient` with timeout, exponential-backoff retries, error mapping, and decision-support prompt guardrails — verified with 40 backend `pytest` tests and 10 frontend Vitest/RTL tests.
- Confirmed live Docker integration with Member 1 (`market-service`), 1-to-1 alert-event contract alignment with Member 2 (`PORTFOLIO_CONTRACT.md`), and JWT/RBAC parity with Member 5 (`AUTH_CONTRACT.md`).

**Challenges & Fixes**
- Resolved local PostgreSQL port `5432` conflict by parameterizing `POSTGRES_PORT` in `docker-compose.yml` without affecting teammates.
- Caught and fixed a fallback `JWT_SECRET` mismatch between `user-auth-service` and `ai-service` in `docker-compose.yml` during M5 integration testing.
- Fixed frontend test tooling compatibility (`@testing-library/jest-dom/vitest`, `--workspaces=false` lockfile sync with `ci-frontend.yml`, and `Badge` prop forwarding for test IDs).

**Action Items / Sprint 2 Follow-Ups**
- Wire `portfolio_summary` (M2), `watchlist_summary` (M2), `news_sentiment` (M3), and live ML predictions (`ai_insights`) into `GET /api/v1/dashboard` once Sprint 2 services are live.
- Connect Member 2's Sprint 2 alert evaluation engine directly to `POST /api/v1/notifications/internal/events`.
- Recommend `@repository-maintainer` add `npm test` to `.github/workflows/ci-frontend.yml` and set `fail-fast: false` in `.github/workflows/ci-backend.yml` so one service's CI error does not cancel passing services.
```
