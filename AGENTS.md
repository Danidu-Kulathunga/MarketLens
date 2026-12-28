# MarketLens — AI Agent Guidelines & Architecture Rules

This file (`AGENTS.md`) serves as the primary system and engineering instruction document for all AI agents working within the **MarketLens** codebase.

For exhaustive, multi-module project context, refer to [MARKETLENS_PROJECT_CONTEXT.md](./MARKETLENS_PROJECT_CONTEXT.md).

---

## 1. Project Technology Stack

The platform implements a polyglot microservice and containerized cloud architecture:

| Component / Layer               | Technology / Platform                                  | Description & Scope                                                                                               |
| :------------------------------ | :----------------------------------------------------- | :---------------------------------------------------------------------------------------------------------------- |
| **Frontend**                    | React                                                  | React 18, TypeScript, Vite, Tailwind CSS, Recharts for responsive analyst dashboards and operations UI            |
| **API / Access Layer**          | API Gateway / Load Balancer                            | Reverse proxy, routing, SSL termination, rate limiting, request validation, and service load balancing            |
| **User & Auth Service**         | Java + Spring Boot                                     | Enterprise authentication, RBAC (Analyst, Data Manager, Admin), session management, and audit logging             |
| **Data Ingestion Service**      | Python                                                 | Batch ingestion pipelines (CSV/JSON upload wizard), API schedulers, schema mapping, and data cleaning             |
| **Market Data Service**         | Python                                                 | Real-time quote streaming, historical OHLCV candles, and technical indicator computations (SMA, EMA, RSI, MACD)   |
| **AI & Prediction Service**     | Python                                                 | Predictive ML models (trends, volatility, price direction), analyst thesis grounding, and explanation telemetry   |
| **News & Intelligence Service** | Python                                                 | Financial news aggregation, NLP-based sentiment analysis, sector impact scoring, and entity ticker correlation    |
| **Relational Database**         | PostgreSQL                                             | Relational transactional data: user profiles, portfolios, transactions, watchlists, alerts, import metadata       |
| **Time-Series Database**        | TimescaleDB                                            | High-frequency financial ticks, historical OHLCV data, volume telemetry, and hypertable time-window aggregations  |
| **File Storage**                | Uploaded CSV/JSON files, processed data, reports, logs | Persistent storage for raw uploaded datasets, processed ingestion archives, exported reports, and system logs     |
| **Containerization**            | Docker                                                 | Containerized microservices ensuring environment consistency across dev, staging, and production                  |
| **Orchestration**               | Kubernetes                                             | Container orchestration, autoscaling, service discovery, health monitoring, and rolling zero-downtime deployments |
| **Cloud Infrastructure**        | Cloud platform (e.g., AWS / GCP)                       | Target cloud platform infrastructure (prototype deployment currently on Cloudflare Workers)                       |
| **Monitoring**                  | Prometheus + Grafana                                   | Service metrics scraping, system telemetry, health dashboards, alerting rules                                     |
| **Security**                    | SSL, Firewall, Access Control                          | End-to-end SSL/TLS encryption, WAF/Firewalls, network security policies, RBAC, and secret management              |
| **Market Data Sources**         | Market Data APIs (e.g., Twelve Data, CSE)              | External real-time and historical financial market data feeds and exchange interfaces                             |
| **News Sources**                | News APIs (e.g., NewsAPI)                              | External financial news and media feeds for market intelligence and sentiment analysis                            |

---

## 2. Core Architectural Principles

1. **Dual Ingestion, Single Canonical Model**:
   - MarketLens ingests data via **External APIs** (e.g., Twelve Data, CSE) and **Uploaded Files** (CSV/JSON).
   - Both streams must converge through validation, normalization, and quality control into a single canonical market data model stored in PostgreSQL / TimescaleDB.

2. **Polyglot Service Division**:
   - **Java + Spring Boot**: Manages enterprise security, user entities, authentication, and role-based access control (RBAC).
   - **Python Microservices**: Handle data pipelines, time-series calculations, NLP sentiment extraction, and machine learning prediction models.

3. **Frontend Protection**:
   - The React frontend is built on Tailwind CSS, Lucide icons, and Recharts. Maintain consistency with existing design tokens, components, and user flows.
   - Do not break existing UI components or mock contexts during backend integration.

4. **Security & Secrets**:
   - Never expose third-party API keys (Twelve Data, NewsAPI, CSE) or database credentials to the client/frontend.
   - All external provider communication must flow through internal backend services.

---

## 3. Agent Rules & Constraints

- **Learning Mode — No Direct Code Writing**: Do NOT write code directly into project files or create implementation files autonomously. The user is writing all code manually to learn the system hands-on. The AI agent must act strictly as an interactive mentor, architectural guide, reviewer, and pair programmer—explaining concepts, providing outlines, reviewing user-written code, and answering questions.
- **No Autonomous Git Commits or Pushes**: NEVER execute `git commit` or `git push` without explicit, real-time user permission, regardless of mode (including turbo or auto-execution modes). All commits and remote pushes are strictly reserved for manual user review or explicit user command.
- **Preserve Architecture**: Do not replace the chosen technology stack without explicit user instructions.
- **Reference Document**: Detailed module specifications, UML context, and team responsibilities reside in [MARKETLENS_PROJECT_CONTEXT.md](./MARKETLENS_PROJECT_CONTEXT.md).
- **Test Before Completing**: Verify all builds (`npm run build`) and linting before concluding any implementation task.

---

## 4. Five-Member Team Ownership & Module Boundaries

Each developer vertically owns their assigned module across UI, API, microservice, and database schemas:

1. **Member 1 (Market Exploration, Financial Data, Data Management & Stock Analysis)**:
   - Frontend: `frontend/src/features/market/`, `frontend/src/features/data-management/`, `frontend/src/features/data-import/`, `frontend/src/features/data-quality/`
   - Microservices: `backend/market-data-service/` (FastAPI :8001), `data-pipeline/` (FastAPI :8003)
   - Scope: Market exploration, quotes, OHLCV candles, technical indicators (SMA, WMA, EMA, RSI, MACD, Bollinger Bands), momentum analysis, external market-data providers (Twelve Data, CSE), ETL pipeline, CSV/JSON data import & validation, data quality management, canonical PostgreSQL/TimescaleDB storage.

2. **Member 2 (Portfolio, Watchlist & Alert Management)**:
   - Frontend: `frontend/src/features/portfolio/`, `frontend/src/features/watchlist/`
   - Database: `portfolios`, `portfolio_holdings`, `transactions`, `watchlists`, `watchlist_items`, `alert_rules`, `alert_trigger_events` tables in PostgreSQL.
   - Scope: Real-world portfolio tracking, simulated BUY/SELL transactions, cost basis, realized/unrealized P&L, allocation & risk metrics, watchlists, alert-rule evaluation engine (emits alert events to Member 4's Notification subsystem).

3. **Member 3 (Financial News & Market Intelligence)**:
   - Frontend: `frontend/src/features/news/`
   - Microservice: `backend/news-service/` (FastAPI :8002)
   - Scope: External financial-news ingestion (NewsAPI), news ETL & deduplication, entity/ticker mapping, NLP sentiment classification, relevance scoring, trending companies/topics, and news-to-market movement analysis.

4. **Member 4 (AI Financial Assistant, Decision Support, Personal Dashboard & Notification Integration)**:
   - Frontend: `frontend/src/features/ai/` (AI Analyst chat/assistant), `frontend/src/features/dashboard/` (Personal Dashboard), Notification Center UI.
   - Microservice: `ai/` (FastAPI :8004 — AI Assistant, Dashboard aggregation, Notification Management subsystem).
   - Scope: Context-aware AI Financial Assistant (LLM orchestration, context retrieval from Members 1–3, conversation/analysis history), Personal Dashboard aggregation backend, and Notification Management subsystem (consumes alert-trigger events from Member 2).

5. **Member 5 (User Accounts, Administration, API Access & Predictive Analytics)**:
   - Frontend: Authentication pages (`/login`, `/register`, `/forgot-password`, `/reset-password`, `/session-expired`), User Profile, Frontend RBAC, Admin pages (`/admin/users`, `/admin/settings`, `/admin/audit`), Developer Portal (`/api-access/**`), and Predictive Analytics UI (prediction results, history, predicted-vs-actual charts, model evaluation metrics).
   - Microservices: `backend/user-auth-service/` (Java + Spring Boot :8080) and `ai/` (FastAPI :8004 — Predictive Analytics subsystem).
   - Scope: Authentication, JWT/session handling, RBAC (`ROLE_ANALYST`, `ROLE_DATA_MANAGER`, `ROLE_ADMIN`), user & role administration, system settings, audit logging, API-key management & usage tracking, and ML prediction models/pipeline (consuming Member 1 historical/indicator data and Member 3 sentiment).

---

## 5. Git Flow & CI/CD Governance

- **Strict User Authorization**: The AI agent must never automatically stage, commit, or push code. Only run `git commit` or `git push` if explicitly requested by the user for that specific step.
- **Protected Branches**: `main` (production) and `develop` (team integration). Direct pushes are strictly prohibited.
- **Feature Branches**: Must branch from `develop` using `feature/member<X>-<task-name>`.
- **Pull Requests**: Must target `develop`, link a GitHub Issue, use `.github/pull_request_template.md`, and pass automated GitHub Actions CI.
- **Docker Verification**: Every PR affecting backend, frontend, or infrastructure must be verified with `docker compose up -d --build`.
- **Full Guide**: Consult [CONTRIBUTING.md](./CONTRIBUTING.md) and [docs/development/GIT_WORKFLOW.md](./docs/development/GIT_WORKFLOW.md).

