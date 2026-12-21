# MarketLens — Portfolio, Watchlist & Alert Domain & API Contract v1

| | |
|---|---|
| **Card** | M2-01 |
| **Owner** | Member 2 (Portfolio, Watchlist & Alert Management) |
| **Service** | `portfolio-service` (Java 17 / Spring Boot, port `8005`) |
| **Status** | Draft v1.0 (Sprint 1 — pending M1, M4, M5 acknowledgement) |
| **Applies to** | `portfolio-service`, `market-data-service` (M1), `ai` notifications (M4), `user-auth-service` (M5), `frontend` |

This document defines Member 2's canonical domain model, REST API contract, error codes, internal price-lookup interface, ownership rules, and alert-trigger event payload for Sprint 1.

---

## 1. Cross-Team Alignment Decisions

1. **Gateway Prefix (`/api/v1/...`)**:
   - Consistent with [API_INTEGRATION.md](../development/API_INTEGRATION.md) and `frontend/src/services/apiClient.ts`, all public routes are served under `/api/v1`:
     - `/api/v1/portfolios/**`
     - `/api/v1/watchlists/**`
     - `/api/v1/alerts/**`
   - *Action item for Nginx / `AUTH_CONTRACT.md`:* route these three prefixes in `infrastructure/nginx/nginx.conf` to `portfolio-service:8005` (replacing the generic `/api/portfolios` shorthand in Sprint 1 cards).
2. **Response & Error Envelope**:
   - Uses the canonical `{ status, data | error, meta }` envelope defined in [API_INTEGRATION.md](../development/API_INTEGRATION.md) and `AUTH_CONTRACT.md`.
   - All timestamps are **ISO 8601 UTC** strings (`2026-11-18T10:30:00Z`).
3. **Instrument Key (`symbol` + optional `instrumentId`)**:
   - Until Member 1's `instruments` table (`M1-02`) is merged into `develop`, Member 2 stores the canonical uppercase ticker `symbol` (e.g. `AAPL`, `COMB.N0000`) plus an optional nullable `instrument_id` UUID column so foreign keys can be attached cleanly without breaking existing tables.
   - Symbol existence is validated against Member 1's Market Data Service (`MarketPriceClient`).
4. **Portfolio Deletion Policy (`M2-03`)**:
   - Deleting a portfolio **cascades** deletion to its `portfolio_holdings` (`ON DELETE CASCADE`) after ownership validation. The frontend enforces a confirmation dialog (`M2-07`).

---

## 2. Canonical Domain Models

### 2.1 Portfolio
| Field | Type | Required | Constraints / Notes |
|---|---|---|---|
| `id` | UUID | Yes | Server-generated primary key |
| `userId` | UUID | Yes | Derived strictly from authenticated user (`sub`) |
| `name` | String | Yes | Trimmed, 1–100 chars, unique per `userId` (case-insensitive) |
| `description` | String | No | Max 500 chars |
| `currency` | String | Yes | ISO 4217 code (default `"USD"`, e.g. `"USD"`, `"LKR"`) |
| `createdAt` | ISO 8601 UTC | Yes | Server-managed |
| `updatedAt` | ISO 8601 UTC | Yes | Server-managed |

### 2.2 Holding (`portfolio_holdings`)
| Field | Type | Required | Constraints / Notes |
|---|---|---|---|
| `id` | UUID | Yes | Server-generated primary key |
| `portfolioId` | UUID | Yes | Owning portfolio FK (`ON DELETE CASCADE`) |
| `symbol` | String | Yes | Canonical uppercase ticker validated via M1 |
| `quantity` | Decimal(18,6) | Yes | Strictly `> 0` |
| `avgPurchasePrice` | Decimal(18,4) | Yes | Strictly `>= 0` |
| `purchaseDate` | Date (`YYYY-MM-DD`) | Yes | Must not be in the future |
| `notes` | String | No | Acquisition notes, max 500 chars |
| `currentPrice` | Decimal(18,4) | Calculated | Latest price from M1 (`MarketPriceClient`) |
| `marketValue` | Decimal(18,4) | Calculated | `quantity * currentPrice` |
| `totalCost` | Decimal(18,4) | Calculated | `quantity * avgPurchasePrice` |
| `gainLoss` | Decimal(18,4) | Calculated | `marketValue - totalCost` |
| `returnPercent` | Decimal(8,2) | Calculated | `((marketValue - totalCost) / totalCost) * 100` (`0.00` if `totalCost == 0`) |
| `priceStale` | Boolean | Calculated | `true` if live lookup fell back or failed |

### 2.3 Watchlist & WatchlistItem
**Watchlist:**
| Field | Type | Required | Constraints / Notes |
|---|---|---|---|
| `id` | UUID | Yes | Server-generated primary key |
| `userId` | UUID | Yes | Derived strictly from authenticated user |
| `name` | String | Yes | Trimmed, 1–100 chars, unique per `userId` (case-insensitive) |
| `createdAt` | ISO 8601 UTC | Yes | Server-managed |
| `updatedAt` | ISO 8601 UTC | Yes | Server-managed |

**WatchlistItem:**
| Field | Type | Required | Constraints / Notes |
|---|---|---|---|
| `id` | UUID | Yes | Server-generated primary key |
| `watchlistId` | UUID | Yes | Owning watchlist FK (`ON DELETE CASCADE`) |
| `symbol` | String | Yes | Unique `(watchlistId, symbol)` |
| `addedAt` | ISO 8601 UTC | Yes | Server-managed |
| `currentPrice` | Decimal(18,4) | Enriched | Latest price from M1 |
| `change` | Decimal(18,4) | Enriched | Daily price change from M1 |
| `changePercent` | Decimal(8,2) | Enriched | Daily % change from M1 |

### 2.4 AlertRule *(CRUD in Sprint 1; evaluation engine in Sprint 2)*
| Field | Type | Required | Constraints / Notes |
|---|---|---|---|
| `id` | UUID | Yes | Server-generated primary key |
| `userId` | UUID | Yes | Derived strictly from authenticated user |
| `targetType` | Enum | Yes | `SYMBOL`, `WATCHLIST`, `PORTFOLIO` |
| `symbol` | String | Conditional | Required when `targetType == SYMBOL`; validated via M1 |
| `targetId` | UUID | Conditional | Required when `targetType` is `WATCHLIST` or `PORTFOLIO` (must belong to `userId`) |
| `ruleType` | Enum | Yes | `PRICE_ABOVE`, `PRICE_BELOW`, `PERCENT_CHANGE` |
| `thresholdValue` | Decimal(18,4) | Yes | Must be `> 0` for `PRICE_ABOVE`/`PRICE_BELOW`; non-zero for `PERCENT_CHANGE` |
| `enabled` | Boolean | Yes | Default `true` |
| `notes` | String | No | Max 300 chars |
| `createdAt` | ISO 8601 UTC | Yes | Server-managed |
| `updatedAt` | ISO 8601 UTC | Yes | Server-managed |

---

## 3. REST API Endpoints

All endpoints require `Authorization: Bearer <jwt>` (or dev stub headers when `AUTH_STUB_ENABLED=true`) and role **`ROLE_ANALYST`** (`AUTH_CONTRACT.md` §1.1).

### 3.1 Portfolios (`M2-03`)
| Method | Path | Purpose | Status Codes |
|---|---|---|---|
| `GET` | `/api/v1/portfolios` | List portfolios owned by the current user (with summary totals) | `200`, `401`, `403` |
| `POST` | `/api/v1/portfolios` | Create a new portfolio | `201`, `400`, `401`, `403`, `409` |
| `GET` | `/api/v1/portfolios/{portfolioId}` | Get single portfolio details (ownership verified) | `200`, `401`, `403`, `404` |
| `PUT` | `/api/v1/portfolios/{portfolioId}` | Rename / update portfolio metadata | `200`, `400`, `401`, `403`, `404`, `409` |
| `DELETE` | `/api/v1/portfolios/{portfolioId}` | Delete portfolio and cascade holdings | `200`, `401`, `403`, `404` |

### 3.2 Holdings (`M2-04`)
| Method | Path | Purpose | Status Codes |
|---|---|---|---|
| `GET` | `/api/v1/portfolios/{portfolioId}/holdings` | List holdings + portfolio valuation summary | `200`, `401`, `403`, `404` |
| `POST` | `/api/v1/portfolios/{portfolioId}/holdings` | Add one existing holding (supports batch later) | `201`, `400`, `401`, `403`, `404` |
| `PUT` | `/api/v1/portfolios/{portfolioId}/holdings/{holdingId}` | Update quantity, purchase price, date, or notes | `200`, `400`, `401`, `403`, `404` |
| `DELETE` | `/api/v1/portfolios/{portfolioId}/holdings/{holdingId}` | Remove holding from portfolio | `200`, `401`, `403`, `404` |

### 3.3 Watchlists (`M2-05`)
| Method | Path | Purpose | Status Codes |
|---|---|---|---|
| `GET` | `/api/v1/watchlists` | List user's watchlists with enriched item prices | `200`, `401`, `403` |
| `POST` | `/api/v1/watchlists` | Create watchlist | `201`, `400`, `401`, `403`, `409` |
| `GET` | `/api/v1/watchlists/{watchlistId}` | Get single watchlist with live prices | `200`, `401`, `403`, `404` |
| `PUT` | `/api/v1/watchlists/{watchlistId}` | Rename watchlist | `200`, `400`, `401`, `403`, `404`, `409` |
| `DELETE` | `/api/v1/watchlists/{watchlistId}` | Delete watchlist and items | `200`, `401`, `403`, `404` |
| `POST` | `/api/v1/watchlists/{watchlistId}/items` | Add symbol to watchlist (rejects duplicates & unknown symbols) | `201`, `400`, `401`, `403`, `404`, `409` |
| `DELETE` | `/api/v1/watchlists/{watchlistId}/items/{symbol}` | Remove symbol from watchlist | `200`, `401`, `403`, `404` |

### 3.4 Alert Rules (`M2-06`)
| Method | Path | Purpose | Status Codes |
|---|---|---|---|
| `GET` | `/api/v1/alerts` | List user's alert rules | `200`, `401`, `403` |
| `POST` | `/api/v1/alerts` | Create alert rule (`PRICE_ABOVE`, `PRICE_BELOW`, `PERCENT_CHANGE`) | `201`, `400`, `401`, `403`, `404` |
| `GET` | `/api/v1/alerts/{alertId}` | Get single alert rule | `200`, `401`, `403`, `404` |
| `PUT` | `/api/v1/alerts/{alertId}` | Update rule threshold/target/notes | `200`, `400`, `401`, `403`, `404` |
| `PATCH` | `/api/v1/alerts/{alertId}/status` | Enable or disable rule (`{ "enabled": true | false }`) | `200`, `400`, `401`, `403`, `404` |
| `DELETE` | `/api/v1/alerts/{alertId}` | Delete alert rule | `200`, `401`, `403`, `404` |

---

## 4. Standard Response & Error Contract

### 4.1 Example Success Response (`GET /api/v1/portfolios/{id}/holdings`)
```json
{
  "status": "success",
  "data": {
    "portfolioId": "4f8b9c21-1c3a-4b2f-8d7c-9b2a1d3e4f50",
    "summary": {
      "totalInvestment": 18500.00,
      "currentValue": 22423.00,
      "unrealizedGainLoss": 3923.00,
      "returnPercent": 21.21,
      "holdingsCount": 1
    },
    "holdings": [
      {
        "id": "9a1c2d3e-4b5c-6d7e-8f90-1234567890ab",
        "symbol": "AAPL",
        "quantity": 100.000000,
        "avgPurchasePrice": 185.0000,
        "purchaseDate": "2026-06-15",
        "notes": "Core long-term tech position",
        "currentPrice": 224.2300,
        "marketValue": 22423.0000,
        "totalCost": 18500.0000,
        "gainLoss": 3923.0000,
        "returnPercent": 21.21,
        "priceStale": false
      }
    ]
  },
  "meta": {
    "timestamp": "2026-11-18T10:30:00Z",
    "version": "v1",
    "requestId": "req-7c31ab9201ef"
  }
}
```

### 4.2 Error Codes
| Error Code | HTTP Status | Trigger |
|---|---|---|
| `UNAUTHENTICATED` | `401` | Missing/invalid token or invalid dev stub header |
| `TOKEN_EXPIRED` | `401` | Expired JWT (`exp` passed) |
| `FORBIDDEN` | `403` | Disallowed role or accessing another user's resource |
| `NOT_FOUND` | `404` | Portfolio, holding, watchlist, item, or alert ID does not exist |
| `VALIDATION_ERROR` | `400` | Invalid fields (e.g., `quantity <= 0`, future `purchaseDate`, blank name) |
| `INVALID_SYMBOL` | `400` | Ticker symbol rejected by M1 instrument/quote lookup |
| `DUPLICATE_NAME` | `409` | Portfolio or watchlist name already exists for this user |
| `DUPLICATE_WATCHLIST_ITEM` | `409` | Symbol already present in the target watchlist |
| `PRICE_SERVICE_UNAVAILABLE` | `503` | Upstream M1 lookup failed when live lookup is strictly required |

---

## 5. Cross-Module Contracts

### 5.1 Price-Lookup Interface with Member 1 (`MarketPriceClient`)
Member 2 never calls external market APIs (Twelve Data / CSE). `portfolio-service` calls Member 1 internally over `marketlens-network` (`http://market-service:8001`):
- `GET /api/v1/market/quote/{symbol}` → expects `symbol`, `price`, `change`, `change_percent`, `timestamp` (supports both `{ status: "success", data: {...} }` envelope and flat JSON while M1 transitions from stub).
- Java boundary interface:
  - `Optional<MarketQuote> getQuote(String symbol)`
  - `Map<String, MarketQuote> getQuotes(Collection<String> symbols)`
  - `boolean isKnownSymbol(String symbol)`
- When `MARKET_STUB_ENABLED=true` or `market-service` is unavailable during local Sprint 1 development, a deterministic fallback stub implementation supplies seed prices and sets `priceStale = true` on holdings responses.

### 5.2 Alert-Trigger Event Contract with Member 4 (`AlertTriggerEvent` → `PRICE_ALERT`)
Reconciling Trello `M2-01` and Member 4's `MEMBER4_SPRINT_API_CONTRACTS.md` (§4):

1. **Member 2 persistent trigger record (`alert_trigger_events` table, M2 audit):**
```json
{
  "id": "e12a34bc-5678-49de-9012-abcdef123456",
  "alertRuleId": "a9876543-210f-4edc-ba98-76543210fedc",
  "userId": "550e8400-e29b-41d4-a716-446655440000",
  "symbol": "AAPL",
  "condition": "PRICE_ABOVE",
  "thresholdValue": 230.0000,
  "observedValue": 231.4500,
  "triggeredAt": "2026-11-18T10:30:00Z"
}
```

2. **Notification event payload emitted to Member 4 (Sprint 2 evaluation engine):**
```json
{
  "user_id": "550e8400-e29b-41d4-a716-446655440000",
  "type": "PRICE_ALERT",
  "title": "AAPL Price Alert",
  "message": "AAPL crossed above target price $230.00 (current: $231.45).",
  "link": "/markets/AAPL",
  "timestamp": "2026-11-18T10:30:00Z"
}
```

### 5.3 Ownership & Auth Contract with Member 5
- Every protected endpoint enforces `@RequiresRole(AuthUser.ROLE_ANALYST)` and extracts identity via `@AuthenticatedUser AuthUser user`.
- All repository queries filter by `user.userIdAsUuid()`. Requests referencing a resource owned by a different `userId` return **`403 FORBIDDEN`** (`AUTH_CONTRACT.md` §5.3).
- In local dev before M5-04 ships, `AUTH_STUB_ENABLED=true` accepts `X-Debug-User-Id` and `X-Debug-Role`; production leaves `AUTH_STUB_ENABLED=false`.

---

## 6. Cross-Team Review & Acknowledgement

| Member | Integration Boundary | Agreement Needed | Status |
|---|---|---|---|
| **Member 1** | `GET /api/v1/market/quote/{symbol}` & `symbol` vs `instrument_id` | Confirm quote envelope & symbol validation behavior | Pending |
| **Member 4** | `AlertTriggerEvent` → `PRICE_ALERT` notification mapping | Confirm mapping from trigger telemetry to M4 notification payload | Pending |
| **Member 5** | `/api/v1/{portfolios,watchlists,alerts}/**` & `@AuthenticatedUser` | Confirm gateway routes & Java JWT filter attribute handoff | Pending |
