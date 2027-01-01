# MarketLens — M5-08 Security Review, Auth Audit, Demo Script & Sprint 1 Retro

| Field | Value |
| --- | --- |
| **Card** | M5-08 (Quality / Security / Documentation • P1 • 2 SP) |
| **Owner** | Member 5 |
| **Depends on** | M5-01 … M5-07 |
| **Audit Date** | 2027-01-01 |

---

## 1. CI Test Coverage Matrix

| Suite | Workflow | Command | Covers | Status |
| --- | --- | --- | --- | --- |
| Java Auth Service | `ci-backend.yml` | `mvn clean test` *(upgraded from `test-compile` in M5-08)* | `AuthServiceTest`, `JwtServiceTest`, `AuthControllerTest`, `SecurityRbacTest` | Enabled in M5-08 |
| Java Portfolio Service | `ci-backend.yml` | `mvn clean test` | Ownership & web-layer auth tests | Passing |
| Python AI & Prediction | `ci-backend.yml` | `flake8` + `python -m pytest -v` | `test_prediction_pipeline.py` (M5-07), `test_ai_chat_api.py`, `test_dashboard_api.py`, `test_notifications_api.py` | Passing |
| Frontend (React + TS) | `ci-frontend.yml` | `npm run typecheck` + `npm test` + `npm run build` | `AuthFlows.test.tsx` (M5-05) + team feature tests | Passing |

---

## 2. Security Checklist Review

| Item | Status | Evidence |
| --- | :---: | --- |
| Adaptive password hashing | Pass | `BCryptPasswordEncoder` in `backend/user-auth-service/src/main/java/io/marketlens/auth/identity/config/PasswordConfig.java` |
| JWT secret read from environment | Pass | `application.yml` reads `${JWT_SECRET}` with no hardcoded fallback |
| Short access TTL & refresh rotation | Pass | `JWT_ACCESS_TTL_SECONDS=900` (15m), `JWT_REFRESH_TTL_SECONDS=604800` (7d), hashed refresh tokens revoked on logout |
| No secrets committed in repo | Pass | `.env.example` contains placeholders only; `SEED_*_PASSWORD=` values are empty |
| `.env.example` updated | Pass | Includes `JWT_*`, `AUTH_STUB_ENABLED=false`, `SEED_*`, `VITE_API_URL`, `MARKET_SERVICE_URL` |
| No sensitive data in logs | Pass | Verified zero `log.*` / `print()` references to passwords, tokens, or secrets in `backend/user-auth-service/` and `ai/app/` |
| Role elevation blocked on registration | Pass | `POST /api/v1/auth/register` always assigns `ROLE_ANALYST` |
| Token storage trade-offs documented | Pass | `docs/auth-token-storage.md` (recommends `HttpOnly` cookie + in-memory access token for production) |
| Deactivated users blocked | Pass | Checked on `/login` and `/refresh` per `AUTH_CONTRACT.md` §2 |
| Local dev stub disabled by default | Pass | `AUTH_STUB_ENABLED=false` in `.env.example`, `portfolio-service/application.yml`, and tests |

---

## 3. Members 1–4 Real Auth Adoption Audit

| Member | Service / Scope | Real Auth Wired | Notes |
| --- | --- | :---: | --- |
| **Member 1** | `backend/market-data-service/`, `data-pipeline/` | Pending | Routes currently lack `Depends(require_roles(...))` / JWT dependency in `main.py`; confirm timeline with Member 1 before Sprint 2 |
| **Member 2** | `backend/portfolio-service/` | Yes | `@AuthenticatedUser AuthUser user` wired across Portfolio, Holding, Watchlist & AlertRule controllers; `stub-enabled: ${AUTH_STUB_ENABLED:false}` |
| **Member 3** | `backend/news-service/` | Yes | `get_current_user_id` wired on bookmark & research-note endpoints in `app/routes.py` |
| **Member 4** | `ai/` (`ai_chat`, `dashboard`, `notifications`) | Yes | `require_roles("ROLE_ANALYST")` on `ai_chat.py`; `get_current_user` on `dashboard.py` and `notifications.py`; tests run with `AUTH_STUB_ENABLED=false` |

---

## 4. Updated Documentation Index

- **Auth Contract & Integration:** `docs/api/AUTH_CONTRACT.md`, `docs/auth-for-services.md`, `docs/auth-token-invalidation.md`, `docs/er-diagram.md`
- **Frontend Auth & Token Storage:** `docs/auth-token-storage.md`, `frontend/src/features/auth/__tests__/AuthFlows.test.tsx`
- **Prediction Design & Pipeline:** `docs/architecture/PREDICTION_MODEL_DESIGN.md` *(move from duplicate nested path if not yet moved)*, `ai/app/prediction/config/feature_config.v1.json`, `ai/app/prediction/run_pipeline.py`

---

## 5. Sprint 1 Live Demo Script (~5 minutes)

### Part A — Register (creates `ROLE_ANALYST`)
1. Open `/register`.
2. Submit invalid email + weak password (`weakpass`) + mismatched confirmation → show inline accessible validation messages.
3. Register with valid credentials (e.g., `demo.analyst@marketlens.io`, `StrongPass1`).
4. Confirm redirect to `/dashboard` with `ROLE_ANALYST` sidebar items (`Dashboard`, `Markets`, `Portfolio`, `News Intelligence`, `AI Analyst`, `Watchlist & Alerts`, `API Access`).

### Part B — Logout & Login
1. Open the sidebar profile menu → click **Sign out** → confirm session & tokens are cleared and user lands on `/login`.
2. Submit wrong password → show generic error **`Invalid email or password.`** (no user enumeration).
3. Sign in with valid credentials → confirm redirect to role's default page (`/dashboard`, `/data-management`, or `/admin/users`).

### Part C — Role-Based Navigation & Forbidden Access
1. Confirm **Analyst** sees Market/Developer nav; **Data Manager** sees Data Management/Import/Quality nav; **Admin** sees User Management/Settings/Audit nav.
2. While signed in as `ROLE_ANALYST`, navigate directly to `/admin/users` → confirm **403 Access Forbidden** page appears.
3. Confirm backend enforcement directly (API call with Analyst JWT to `/api/v1/admin/**` returns `403 FORBIDDEN`; missing token returns `401 UNAUTHENTICATED`; expired token returns `401 TOKEN_EXPIRED`).

### Part D — Feature Engineering Pipeline (M5-07)
Run one reproducible command inside `ai/`:
```bash
cd ai
python -m app.prediction.run_pipeline --source fixture
```
Show:
- Versioned config (`config_version: "1.0.0"`, `seed: 42`)
- Validation summary (`rejected_count`, `zero_volume_count`, `dropped_warmup_or_missing`)
- Chronological `train / val / test` splits (no shuffle, non-overlapping dates)
- `inference_ready: true` with no `target_*` columns in inference output
- Passing CI test suite (`pytest -v`, including `test_no_future_data_leakage`)

---

## 6. Sprint 1 Retrospective Notes (copy to Trello Goal Card)

### What went well
- Auth contract (M5-01), DB schema & migrations (M5-02), backend auth (M5-03), RBAC filter (M5-04), prediction design (M5-06), feature pipeline (M5-07), and frontend auth UI + tests (M5-05) all landed cleanly with automated CI checks.
- Members 2, 3, and 4 integrated real auth (`@AuthenticatedUser`, `get_current_user`, `require_roles`).
- Zero-leakage tests and deterministic fixtures allowed M5-07 to pass CI without waiting for live CSE data.

### Challenges / lessons learned
- Caught duplicated web-UI upload paths (`ai/app/prediction/ai/app/prediction/` and `docs/architecture/docs/architecture/`). Always start from repo root or use relative paths.
- Caught `ci-backend.yml` running `mvn clean test-compile` instead of `mvn clean test` for `user-auth-service` (fixed in M5-08).
- Caught `ApiErrorDetail.issue` compatibility break with `PortfolioPage.tsx` immediately via Frontend CI `typecheck`.
- `Workers Builds: marketlens` (Cloudflare preview) needs separate team-level review.

### Action items for Sprint 2
1. Confirm Member 1 wires real JWT / `require_roles` checks on `market-data-service` and `data-pipeline`.
2. Reconcile `CONTRACT_MARKET_DATA_V1.md` vs `CONTRACT_MEMBER4_MEMBER5.md` history response envelope with Member 1 & Member 4.
3. Build Sprint 2 ML model training, baseline comparison, prediction storage, and `/api/v1/ai/predict/**` endpoints on top of M5-07.
4. Plan upgrade from `localStorage` tokens to `HttpOnly; Secure; SameSite` refresh cookie + in-memory access token before production deployment.
5. Remove duplicate nested path for `PREDICTION_MODEL_DESIGN.md` if still present, and align team on branching (`develop` vs `main`).
