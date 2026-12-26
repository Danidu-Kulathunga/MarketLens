# Member 2 — Portfolio, Watchlist & Alert Management Module (Sprint 1)

**Owner:** Member 2  
**Backend Microservice:** `backend/portfolio-service/` (Java 17, Spring Boot 3.2.3, Flyway, PostgreSQL 16, port `8005`)  
**Frontend Module:** `frontend/src/features/portfolio/`, `frontend/src/features/watchlist/`, `frontend/src/services/portfolioService.ts`  
**Related Specs:**
- API & Domain Contract: [docs/api/PORTFOLIO_CONTRACT.md](../api/PORTFOLIO_CONTRACT.md)
- Database ER Diagram: [docs/architecture/MEMBER2_ER_DIAGRAM.md](../architecture/MEMBER2_ER_DIAGRAM.md)
- Auth Contract: [docs/api/AUTH_CONTRACT.md](../api/AUTH_CONTRACT.md)

---

## 1. Module Architecture

```text
React Frontend (/portfolio, /watchlist)
  └── portfolioService.ts -> apiClient.ts (/api/v1/...)
        │
        ▼
Nginx API Gateway (:80)
  ├── /api/v1/portfolios  ──▶ portfolio-service:8005
  ├── /api/v1/watchlists  ──▶ portfolio-service:8005
  └── /api/v1/alerts      ──▶ portfolio-service:8005
                                │
                                ├── Local HS256 JWT verification (JWT_SECRET, iss = marketlens-auth)
                                ├── PostgreSQL 16 (Flyway table: portfolio_schema_history)
                                └── Internal HTTP client -> http://market-service:8001/api/v1/market/quote/{symbol}
```

### Layering (`Controller → Service → Repository`)
- `common/` — Canonical `ApiResponse` envelope, `RequestIdFilter`, `GlobalExceptionHandler`, `OpenApiConfig`, `JwtTokenVerifier`, `@AuthenticatedUser`, `@RequiresRole`.
- `client/` — `MarketPriceClient` interface, `HttpMarketPriceClient` (supports canonical envelope + flat M1 quote), and `StubMarketPriceClient` resilience fallback.
- `portfolio/` — `Portfolio`, `PortfolioHolding`, `Transaction` (Sprint 2 table), `HoldingValuationCalculator`, `PortfolioService`, `HoldingService`, `PortfolioController`, `HoldingController`.
- `watchlist/` — `Watchlist`, `WatchlistItem`, `WatchlistService`, `WatchlistController`.
- `alert/` — `AlertRule`, `AlertTriggerEvent` (Sprint 2), `AlertRuleService`, `AlertRuleController`.

---

## 2. Environment & Configuration

| Variable | Default (Dev) | Purpose |
|---|---|---|
| `PORT` / `PORTFOLIO_SERVICE_PORT` | `8005` | HTTP port exposed by `portfolio-service` |
| `DB_HOST`, `DB_PORT`, `DB_NAME` | `postgres`, `5432`, `marketlens` | PostgreSQL connection |
| `DB_USER`, `DB_PASSWORD` | `marketlens_admin`, `marketlens_secret` | PostgreSQL credentials (override via `.env`) |
| `JWT_SECRET` | *(must match `user-auth-service`)* | HS256 signing key (≥ 32 bytes) |
| `JWT_ISSUER` | `marketlens-auth` | Expected JWT `iss` claim |
| `AUTH_STUB_ENABLED` | `false` | Dev-only header stub; **must be `false` in prod** |
| `MARKET_SERVICE_URL` | `http://market-service:8001` | Internal M1 Market Data Service base URL |
| `MARKET_STUB_ENABLED` | `false` | Forces seed price catalog (used in automated tests) |
| `MARKET_FALLBACK_TO_STUB` | `true` (dev) / `false` (prod) | Falls back to stale seed quotes if M1 is unreachable |

---

## 3. Verified Valuation Formulas (`HoldingValuationCalculator`)

All calculations execute in backend domain logic using `BigDecimal` (`RoundingMode.HALF_UP`):
- `totalCost = quantity * avgPurchasePrice` (scale 4)
- `marketValue = quantity * currentPrice` (scale 4)
- `gainLoss = marketValue - totalCost` (scale 4)
- `returnPercent = totalCost == 0 ? 0.00 : (gainLoss * 100) / totalCost` (scale 2)
- Portfolio summary aggregates raw sums before rounding to scale 2 and sets `priceStale = true` if any holding used a fallback price.

---

## 4. Test & Build Verification Commands

```bash
# 1. Backend unit, Flyway migration, JPA, and full-stack JWT/RBAC/ownership tests (45 tests)
cd backend/portfolio-service && mvn test

# 2. Frontend component tests + TypeScript production bundle
cd frontend && npm test && npm run build

# 3. Docker Compose configuration validation & container build
docker compose -f docker-compose.yml config
docker compose -f docker-compose.prod.yml config
docker compose up -d --build postgres user-auth-service market-service portfolio-service api-gateway frontend
```

---

## 5. Sprint 1 Demo Script (End-to-End Walkthrough)

1. **Authenticate (`M5`):** Obtain an analyst JWT via `POST /api/v1/auth/login` (or log in via `/login` in the UI).
2. **Create Portfolio (`M2-03` / `M2-07`):**
   - Open `/portfolio` → click **New Portfolio** → create `"Core Equity"` (`USD`).
   - Verify empty holdings state, then test **Rename** and observe confirmation dialog on **Delete**.
3. **Add Existing Holding (`M2-04` / `M2-07` / `M2-08`):**
   - Click **Add Holding** → enter `AAPL`, quantity `100`, avg purchase price `185.00`, purchase date `2026-06-15`, notes `"Core lot"`.
   - Demonstrate client validation (quantity `0`) and backend validation (unknown ticker `INVALID` → `INVALID_SYMBOL`).
   - Observe summary cards (`Current Value`, `Total Investment`, `Unrealized Gain / Loss`, `Total Return %`), holdings table with non-color-only gain/loss icons (`↑`/`↓`), and data-freshness pill.
4. **Watchlist Flow (`M2-05` / `M2-08`):**
   - Open `/watchlist` → create `"CSE Blue Chips"` → add `JKH.N0000` and `COMB.N0000`.
   - Demonstrate duplicate prevention (`409 DUPLICATE_WATCHLIST_ITEM`), live price + `% change`, and clicking a ticker to navigate directly to `/markets/JKH.N0000`.
5. **Alert Rule CRUD (`M2-06`, via Swagger UI `/swagger-ui.html` or `curl`):**
   - `POST /api/v1/alerts` (`targetType: "SYMBOL"`, `symbol: "AAPL"`, `ruleType: "PRICE_ABOVE"`, `thresholdValue: 230.00`).
   - Toggle off via `PATCH /api/v1/alerts/{id}/status` (`{ "enabled": false }`).
   - Verify cross-user ownership protection: calling `GET /api/v1/portfolios/{id}` with a second analyst's JWT returns `403 FORBIDDEN`.

---

## 6. Deferred to Sprint 2
- Simulated `BUY`/`SELL` transaction ledger UI & P&L realization (table `transactions` already migrated)
- Allocation & performance trajectory charts on real historical data
- Scheduled alert evaluation engine emitting `PRICE_ALERT` events to Member 4's notification service + Alerts UI
