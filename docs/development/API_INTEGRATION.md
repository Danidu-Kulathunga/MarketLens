# MarketLens — API Design & Cross-Module Integration Standards

This document establishes the communication protocols, payload formats, error handling standards, and versioning rules across all five microservices and the React frontend.

---

## 1. Architectural Integration Principles

1. **Gateway As Single Client Entry Point**: The React frontend talks exclusively through the API Gateway (`/api/v1/...`). The browser never directly calls raw backend service ports.
2. **Canonical Envelope Format**: Every API response must return the standard JSON envelope containing `status`, `data`, and `meta`.
3. **Internal Microservice Communication**: Internal services communicate over the internal Docker network (`marketlens-network`) via HTTP REST using predictable DNS names (e.g. `http://pipeline-service:8003`).

---

## 2. Standard API Response Formats

### Successful Response Envelope (`200 OK`, `201 Created`)
```json
{
  "status": "success",
  "data": {
    "symbol": "AAPL",
    "price": 224.23,
    "change": 1.85,
    "change_percent": 0.83
  },
  "meta": {
    "timestamp": "2026-11-16T20:00:00Z",
    "version": "v1",
    "requestId": "req-98fa-1234"
  }
}
```

### Error Response Envelope (`400`, `401`, `403`, `404`, `500`)
```json
{
  "status": "error",
  "error": {
    "code": "SYMBOL_NOT_FOUND",
    "message": "The requested ticker symbol 'INVALID' was not found in market catalog.",
    "details": [
      {
        "field": "symbol",
        "issue": "Unknown ticker or unmapped exchange listing"
      }
    ]
  },
  "meta": {
    "timestamp": "2026-11-16T20:00:00Z",
    "version": "v1"
  }
}
```

---

## 3. Microservice Routing & Base Paths

| Service | Routing Prefix | Lead Member | Example Route |
| :--- | :--- | :--- | :--- |
| **Auth, Users, Admin & API Keys** | `/api/v1/auth`, `/api/v1/admin`, `/api/v1/api-keys` | Member 5 | `/api/v1/auth/me` |
| **Market Data** | `/api/v1/market` | Member 1 | `/api/v1/market/quote/{symbol}` |
| **Data Management & Pipeline** | `/api/v1/pipeline` | Member 1 | `/api/v1/pipeline/canonical/market-data/{symbol}` |
| **Portfolio, Watchlist & Alerts** | `/api/v1/portfolio` | Member 2 | `/api/v1/portfolio/holdings` |
| **News & Sentiment** | `/api/v1/news` | Member 3 | `/api/v1/news/articles` |
| **AI Assistant, Dashboard & Notifications** | `/api/v1/ai` (chat/analysis), `/api/v1/dashboard`, `/api/v1/notifications` | Member 4 | `/api/v1/dashboard/summary` |
| **Predictive Analytics** | `/api/v1/ai/predict`, `/api/v1/ai/predictions` | Member 5 | `/api/v1/ai/predict/{symbol}` |

---

## 4. Cross-Module Communication: Member 1 ➔ Member 5 ➔ Member 4

Member 5 (Predictive Analytics) does not ingest external APIs or parse CSV files. Instead, it queries Member 1's Market Data & Pipeline services for canonical historical OHLCV data and technical indicators (and Member 3 for news sentiment), then exposes prediction outputs that Member 4's AI Financial Assistant can consume for context:

```text
[External APIs / Uploaded CSV]
             │
             ▼
┌───────────────────────────────┐
│ Member 1: Market & Pipeline   │
│ (Cleans, validates, stores)   │
└──────────────┬────────────────┘
               │  GET /api/v1/pipeline/canonical/market-data/{symbol}
               │  GET /api/v1/market/history/{symbol}
               ▼
┌───────────────────────────────┐
│ Member 5: Predictive Analytics│
│ (Feature store, ML models)    │
└──────────────┬────────────────┘
               │  GET /api/v1/ai/predict/{symbol}
               ▼
┌───────────────────────────────┐
│ Member 4 / Member 5 Frontend  │
│ (AI Assistant & Predictions)  │
└───────────────────────────────┘
```

See [CONTRACT_MEMBER4_MEMBER5.md](../api/CONTRACT_MEMBER4_MEMBER5.md) for the exact payload contract and code examples.

## 5. Auth Error Codes

These `error.code` values are returned by the Auth service and by any service validating a JWT. Defined in `docs/api/AUTH_CONTRACT.md`.

| Code | HTTP | When |
|---|---|---|
| `UNAUTHENTICATED` | 401 | Missing header, malformed or badly signed token, wrong issuer |
| `TOKEN_EXPIRED` | 401 | Valid token but expired; call `/api/v1/auth/refresh` and retry once |
| `INVALID_CREDENTIALS` | 401 | Wrong email or password at login |
| `FORBIDDEN` | 403 | Valid token, but the role or ownership check failed |

---

## 6. Market Data Provider Routing & Admin Health Telemetry

MarketLens keeps a **Universal Data Provider API key** (e.g., Twelve Data for global markets) while silently routing Colombo Stock Exchange (CSE) tickers to the keyless CSE primary feed with automatic failover to a backup feed. Operational health and failover state are reported to Admins via `/api/v1/market/providers/health`, `/api/v1/market/providers/{code}/test`, and `/api/v1/market/providers/{code}/sync`.

See [MARKET_DATA_PROVIDER_STRATEGY.md](../architecture/MARKET_DATA_PROVIDER_STRATEGY.md) for the full backend adapter layout, failover circuit-breaker rules, and TimescaleDB provenance conventions.
