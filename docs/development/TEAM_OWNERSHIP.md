# MarketLens — Five-Member Team Ownership Matrix & Module Boundaries

This document defines the definitive module ownership, architectural boundaries, cross-module dependencies, and vertical integration responsibilities for the five-member engineering team.

---

## 1. Ownership Philosophy: Full-Stack Vertical Ownership

MarketLens does not divide work into "frontend developers" vs. "backend developers." Instead, **each team member vertically owns their functional domain**, encompassing:
1. Frontend React views, charts, and interactions.
2. Backend microservices, controllers, and domain logic.
3. API design, schemas, and contract documentation.
4. Database schemas, queries, and data validation.
5. Unit tests, integration tests, and Docker container verification.

---

## 2. Five-Member Responsibility Matrix

| Member | Functional Domain | Frontend Scope | Backend & Microservice Scope | Primary Technologies | Cross-Module Dependencies |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Member 1** | **Market Exploration, Financial Data, Data Management & Stock Analysis** | `/markets`, `/markets/:symbol`, Asset Comparison, interactive Recharts timelines, technical indicators (SMA, WMA, EMA, RSI, MACD, Bollinger Bands), Momentum Analysis; `/data-management`, `/data-import`, `/data-quality` (CSV/JSON upload wizard, anomaly triage) | `backend/market-data-service` & `data-pipeline`: Market summaries, quotes, OHLCV candles, technical indicators, momentum analysis, external provider sync (Twelve Data, CSE), ETL pipeline, CSV/JSON upload & validation, data quality checks, TimescaleDB/PostgreSQL canonical storage | React 18, TypeScript, Tailwind CSS, Recharts, Python 3.11, FastAPI, Pandas, NumPy, TimescaleDB | Feeds canonical market data & indicators to **Members 2, 3, 4, and 5** |
| **Member 2** | **Portfolio, Watchlist & Alert Management** | `/portfolio`, Portfolio Details, Holdings, Transaction Management (simulated BUY/SELL), `/watchlist`, Alert Management UI, sparkline charts | PostgreSQL transactional services: portfolios, holdings, transactions, cost basis, realized/unrealized P&L, allocation & risk metrics, watchlists, alert rules & evaluation engine | React 18, TypeScript, PostgreSQL 16, Java/Python service endpoints | Consumes live quotes from **Member 1**; emits alert-trigger events to **Member 4**; relies on Auth from **Member 5** |
| **Member 3** | **Financial News & Market Intelligence** | `/news`, article cards & details, Market Sentiment visualizations, sentiment-trend charts, trending companies/topics, news-to-market movement views | `backend/news-service`: External financial-news ingestion (NewsAPI), news ETL & deduplication, entity/ticker mapping, NLP sentiment classification, relevance scoring, trending topics | React 18, TypeScript, Python 3.11, FastAPI, NLTK / Transformers | Consumes price history from **Member 1**; provides news & sentiment to **Member 4** (Dashboard/AI Assistant) and **Member 5** (Predictive Analytics) |
| **Member 4** | **AI Financial Assistant, Decision Support, Personal Dashboard & Notification Integration** | `/ai-analyst` (AI chat/assistant UI, context-aware analysis, disclaimers), `/dashboard` (Personal Dashboard aggregating Modules 1–4 & AI Market Brief), Notification Center UI | `ai` (AI Assistant, Dashboard aggregation & Notification Management): LLM orchestration, context retrieval from Members 1–3, conversation/analysis history, Dashboard aggregation APIs, Notification CRUD & delivery | React 18, TypeScript, Python 3.11, FastAPI, LLM APIs, PostgreSQL | Consumes data from **Members 1–3**; consumes alert events from **Member 2**; coordinates with **Member 5** for prediction context |
| **Member 5** | **User Accounts, Administration, API Access & Predictive Analytics** | `/login`, `/register`, `/forgot-password`, `/reset-password`, `/session-expired`, User Profile, Frontend RBAC, `/admin/users`, `/admin/settings`, `/admin/audit`, `/api-access/**` (Developer Portal & Usage), Predictive Analytics UI (predictions, history, predicted-vs-actual, evaluation metrics) | `backend/user-auth-service` (Java/Spring Boot) & `ai` (Predictive Analytics subsystem): Auth, JWT/session, RBAC (`ROLE_ANALYST`, `ROLE_DATA_MANAGER`, `ROLE_ADMIN`), user/role admin, audit logs, API keys & usage tracking; ML prediction pipeline (training/inference, evaluation: MAE, RMSE, accuracy, precision, recall, F1) | React 18, TypeScript, Java 17, Spring Boot, Python 3.11, FastAPI, Scikit-learn, PyTorch/NumPy | Consumes historical/indicator data from **Member 1** and sentiment from **Member 3**; provides Auth/RBAC to all members and prediction results to **Member 4** |

---

## 3. Detailed Member Profiles & Module Boundaries

### Member 1 — Market Exploration, Financial Data, Data Management & Stock Analysis
- **Codebase Locations**:
  - Frontend: `frontend/src/features/market/`, `frontend/src/features/data-management/`, `frontend/src/features/data-import/`, `frontend/src/features/data-quality/`
  - Backend: `backend/market-data-service/`, `data-pipeline/`
- **Key Responsibilities**:
  - Markets overview, single stock diagnostics, and multi-asset comparison views.
  - High-performance technical indicators: SMA, WMA, EMA, RSI, MACD, Bollinger Bands, plus Momentum Analysis (3+ months historical).
  - Dual Market-Data Ingestion Engine: External APIs (Twelve Data, CSE) + User-uploaded files (CSV, JSON) with validation, preview, and import history.
  - Data Quality & Anomaly Triage: duplicate detection, missing/invalid values, timestamp/symbol error checks, and resolution workflows.
  - Canonical Data Persistence: Normalizing all market-data inputs into TimescaleDB `market_ticks` and PostgreSQL tables.
- **Contract Boundary**: Exposes `/api/v1/market/**` (quotes, history, indicators, momentum) and `/api/v1/pipeline/**` (sources, imports, data quality, canonical market data).

### Member 2 — Portfolio, Watchlist & Alert Management
- **Codebase Locations**:
  - Frontend: `frontend/src/features/portfolio/`, `frontend/src/features/watchlist/`
  - Database: `portfolios`, `portfolio_holdings`, `transactions`, `watchlists`, `watchlist_items`, `alert_rules`, `alert_trigger_events` tables in PostgreSQL
- **Key Responsibilities**:
  - Real-world portfolio entry, holdings tracking, simulated BUY/SELL transactions, cost basis, realized/unrealized gain/loss, percentage return, allocation, diversification, and basic risk metrics (volatility, drawdown).
  - Watchlist CRUD with current market values and quick navigation to stock analysis.
  - Alert rule configuration (price above/below, percentage change, portfolio/watchlist alerts) and alert-rule evaluation engine emitting trigger events to Member 4's Notification subsystem.
- **Contract Boundary**: Exposes `/api/v1/portfolio/**`, `/api/v1/watchlist/**`, and `/api/v1/alerts/**`.

### Member 3 — Financial News & Market Intelligence
- **Codebase Locations**:
  - Frontend: `frontend/src/features/news/`
  - Backend: `backend/news-service/`
- **Key Responsibilities**:
  - External financial news aggregation (NewsAPI, RSS feeds) and scheduled news ETL pipeline (Extract, Clean, Normalize, Deduplicate, Map company/entity, Categorize, Analyse sentiment, Store).
  - Exact/near-duplicate detection, company/entity recognition mapped to MarketLens stock symbols, and news-data quality rules.
  - NLP sentiment classification (Positive, Neutral, Negative + confidence score), article relevance scoring, historical sentiment trends, trending companies/topics, and basic news-to-market movement analysis using Member 1 price history.
- **Contract Boundary**: Exposes `/api/v1/news/**` (articles, details, company-specific news, search, sentiment, trending topics, sources/categories).

### Member 4 — AI Financial Assistant, Decision Support, Personal Dashboard & Notification Integration
- **Codebase Locations**:
  - Frontend: `frontend/src/features/ai/` (AI Analyst chat/assistant), `frontend/src/features/dashboard/` (Personal Dashboard), Notification Center UI
  - Backend: `ai/` (AI Assistant, Dashboard aggregation, and Notification Management subsystem)
- **Key Responsibilities**:
  - AI Financial Assistant: context-aware chat & analysis across markets, stocks, portfolios, news, and sentiment; external LLM integration with timeout/retry handling; prompt construction separating actual MarketLens data, calculated values, and AI-generated interpretation; conversation/analysis history persistence.
  - Personal Dashboard: unified frontend & aggregation backend combining market overview, indices, trends, movers, watchlist, portfolio summary, active alerts, market sentiment, latest news, and AI Market Brief with graceful partial-failure handling.
  - Notification Management subsystem: receives alert-trigger events from Member 2; handles creation, retrieval, read/unread status, unread count, mark-as-read, mark-all-as-read, archive/delete, and per-user authorization.
- **Contract Boundary**: Exposes `/api/v1/ai/**` (chat, analysis, history — excluding predictions), `/api/v1/dashboard/**`, and `/api/v1/notifications/**`.

### Member 5 — User Accounts, Administration, API Access & Predictive Analytics
- **Codebase Locations**:
  - Frontend: Authentication pages, User Profile, Frontend RBAC/protected routes, Admin pages (`/admin/**`), Developer Portal (`/api-access/**`), and Predictive Analytics views
  - Backend: `backend/user-auth-service/` (Java + Spring Boot) and `ai/` (Predictive Analytics subsystem)
- **Key Responsibilities**:
  - User Accounts & Security: registration, login, logout, password hashing, JWT/session management, user/profile CRUD, backend-enforced RBAC (`ROLE_ANALYST`, `ROLE_DATA_MANAGER`, `ROLE_ADMIN`), administrator user management, system settings, and security audit logging.
  - API Access / Developer Portal: API-key generation, secure storage, validation, revocation, permission checking, API request authentication, usage tracking/summaries, and rate-limiting/quota management.
  - Predictive Analytics: ML prediction pipeline (historical data & technical indicators from Member 1, sentiment from Member 3), feature engineering with future-data leakage prevention, training/inference separation, prediction storage & history, predicted-vs-actual comparisons, and model evaluation metrics (MAE, RMSE, accuracy, precision, recall, F1, confusion matrix); coordinates with Member 4 to surface predictions inside AI-assisted analysis.
- **Contract Boundary**: Exposes `/api/v1/auth/**`, `/api/v1/admin/**`, `/api/v1/api-keys/**`, and `/api/v1/ai/predict/**` / `/api/v1/ai/predictions/**`.

---

## 4. Shared Infrastructure & Maintainer Governance

To prevent conflicting edits to shared files, a **Repository Maintainer** (rotating or designated lead) oversees shared resources:
- **Shared Code Areas**:
  - `frontend/src/components/layout/` (`AppLayout.tsx`, `Sidebar.tsx`, `TopHeader.tsx`)
  - `frontend/src/components/ui/` (`Button.tsx`, `Input.tsx`, `Modal.tsx`, `Badge.tsx`)
  - `frontend/src/context/AuthContext.tsx`
  - `docker-compose.yml`, `docker-compose.prod.yml`
  - `infrastructure/nginx/nginx.conf`
  - `.github/workflows/`
- **Governance Rule**: No member may modify shared infrastructure or components without consulting the affected members and tagging the Maintainer on the PR.
