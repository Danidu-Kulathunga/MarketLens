# API & Canonical Data Contract: Module 1 (Market Exploration & Stock Analysis)

**Version:** 1.0.0  
**Status:** Approved / Frozen for Sprint 1  
**Author:** Member 1 (Market Exploration, Financial Data, Data Management & Stock Analysis)  
**Target Exchange:** Colombo Stock Exchange (CSE)  
**Base Currency:** LKR (Sri Lankan Rupee)  
**Consumers:** Member 2 (Portfolio & Alerts), Member 3 (News), Member 4 (AI Assistant & Dashboard), Member 5 (Predictive Analytics), Frontend

---

## 1. Architectural Philosophy

1. **Canonical Model Isolation**: Upstream provider schemas (CSE API feeds, Twelve Data, CSV uploads) are never exposed directly to consumers. All incoming data is validated, transformed, and normalized into this canonical model.
2. **Unified Envelope**: All HTTP responses strictly use the standard `{ success, data, error, timestamp }` envelope.
3. **UTC Everywhere**: All timestamps stored and transmitted must follow ISO-8601 UTC (`YYYY-MM-DDTHH:MM:SSZ`).
4. **Idempotence**: Synchronizations and inserts are keyed by `(symbol, timestamp, interval)` to allow safe re-runs.

---

## 2. Standard Response Envelope & Error Codes

### 2.1 Success Response (`200 OK`)

```json
{
  "success": true,
  "data": { ... },
  "error": null,
  "timestamp": "2026-11-20T00:00:00Z"
}
```

### 2.2 Error Response (`4xx / 5xx`)

```json
{
  "success": false,
  "data": null,
  "error": {
    "code": "INVALID_SYMBOL",
    "message": "Instrument 'XYZ.N0000' is not registered on the CSE.",
    "details": null
  },
  "timestamp": "2026-11-20T00:00:00Z"
}
```

### 2.3 Error Code Dictionary

| Error Code            | HTTP Status | Description                                                                  |
| :-------------------- | :---------: | :--------------------------------------------------------------------------- |
| `INVALID_SYMBOL`      |     404     | Symbol not recognized or inactive.                                           |
| `VALIDATION_ERROR`    |     400     | Query parameters failed validation (e.g., invalid date format, start > end). |
| `NOT_FOUND`           |     404     | Requested record or resource does not exist.                                 |
| `PROVIDER_ERROR`      |     502     | Upstream exchange/data provider failed or timed out.                         |
| `RATE_LIMIT_EXCEEDED` |     429     | Request rate limit exceeded.                                                 |
| `INTERNAL_ERROR`      |     500     | Unhandled server exception.                                                  |

---

## 3. Canonical Domain Models

### 3.1 `Instrument`

Represents a tradable equity or index on the exchange.

```typescript
interface Instrument {
  id: string; // UUID or numeric ID
  symbol: string; // CSE canonical symbol (e.g., "JKH.N0000", "COMB.N0000")
  ticker: string; // Display alias (e.g., "JKH", "COMB")
  name: string; // Legal entity name (e.g., "John Keells Holdings PLC")
  asset_class: "EQUITY" | "INDEX";
  exchange: "CSE";
  currency: "LKR";
  sector?: string; // e.g., "Capital Goods", "Banking", "Telecommunications"
  is_active: boolean;
  created_at: string; // ISO-8601 UTC
  updated_at: string; // ISO-8601 UTC
}
```

### 3.2 `PriceBar` (OHLCV Candle)

Single time-aggregated price observation.

```typescript
interface PriceBar {
  symbol: string; // Canonical symbol (e.g., "JKH.N0000")
  timestamp: string; // Bar start time in ISO-8601 UTC
  open: number; // Opening price in LKR (open > 0)
  high: number; // Highest price in LKR (high >= max(open, close))
  low: number; // Lowest price in LKR (low <= min(open, close))
  close: number; // Closing / last traded price in LKR (close > 0)
  volume: number; // Quantity of shares traded (volume >= 0)
  turnover?: number; // Total value traded in LKR (turnover >= 0)
  interval: "1d" | "1w" | "1mo";
  source: string; // e.g., "CSE_FEED", "MANUAL_UPLOAD"
}
```

### 3.3 `DataSource`

Registry of upstream ingestion channels.

```typescript
interface DataSource {
  id: number;
  code: string; // Unique identifier, e.g., "CSE_SCRAPER", "TWELVE_DATA", "CSV_IMPORT"
  name: string; // Human-readable title
  source_type: "API" | "FILE_UPLOAD";
  is_active: boolean;
}
```

### 3.4 `SyncRecord`

Audit entry for data ingestion pipeline runs.

```typescript
interface SyncRecord {
  id: string; // UUID
  source_code: string;
  status: "RUNNING" | "COMPLETED" | "FAILED";
  records_fetched: number;
  records_loaded: number;
  records_rejected: number;
  started_at: string; // ISO-8601 UTC
  completed_at?: string; // ISO-8601 UTC
  error_message?: string;
}
```

---

## 4. REST API Endpoint Specifications

### 4.1 Market Overview & Summary

`GET /api/v1/market/overview`

- **Description:** Returns the latest snapshot of the CSE market, including benchmark indices (`ASPI`, `S&P SL20`), market turnover, and top gainers/losers.
- **Response `data` payload:**

```json
{
  "market_status": "OPEN",
  "exchange": "CSE",
  "indices": [
    {
      "symbol": "ASPI",
      "name": "All Share Price Index",
      "current": 12450.25,
      "change": 45.3,
      "change_percent": 0.37
    },
    {
      "symbol": "S&P SL20",
      "name": "S&P Sri Lanka 20",
      "current": 3720.8,
      "change": -12.1,
      "change_percent": -0.32
    }
  ],
  "market_turnover_lkr": 1850320400.0,
  "top_gainers": [
    { "symbol": "JKH.N0000", "price": 198.5, "change_percent": 3.12 }
  ],
  "top_losers": [
    { "symbol": "COMB.N0000", "price": 112.0, "change_percent": -1.75 }
  ],
  "last_updated": "2026-11-20T00:00:00Z"
}
```

### 4.2 Asset Search / Autocomplete

`GET /api/v1/market/search?q={query}&limit=10&page=1`

- **Description:** Searches active CSE instruments by ticker, canonical symbol, or company name.
- **Query Parameters:**
  - `q` (string, required): Search keyword (e.g., `JKH`, `John`, `Commercial`). Case-insensitive.
  - `limit` (integer, optional, default: `10`, max: `50`): Page size.
  - `page` (integer, optional, default: `1`): Page number.
- **Response `data` payload:**

```json
{
  "items": [
    {
      "symbol": "JKH.N0000",
      "ticker": "JKH",
      "name": "John Keells Holdings PLC",
      "exchange": "CSE",
      "currency": "LKR",
      "sector": "Capital Goods"
    }
  ],
  "pagination": {
    "page": 1,
    "limit": 10,
    "total_items": 1,
    "total_pages": 1
  }
}
```

### 4.3 Asset Detail & Latest Quote

`GET /api/v1/market/stocks/{symbol}`

- **Description:** Returns instrument metadata alongside the most recent trading quote.
- **Path Parameter:**
  - `symbol` (string, required): e.g., `JKH.N0000` or alias `JKH`.
- **Response `data` payload:**

```json
{
  "symbol": "JKH.N0000",
  "ticker": "JKH",
  "name": "John Keells Holdings PLC",
  "exchange": "CSE",
  "currency": "LKR",
  "sector": "Capital Goods",
  "quote": {
    "price": 198.5,
    "change": 6.0,
    "change_percent": 3.12,
    "open": 193.0,
    "high": 200.0,
    "low": 192.5,
    "previous_close": 192.5,
    "volume": 1420500,
    "turnover": 281969250.0,
    "timestamp": "2026-11-20T00:00:00Z"
  }
}
```

### 4.4 Historical OHLCV Candles

`GET /api/v1/market/history/{symbol}?interval=1d&start_date=2025-01-01&end_date=2026-11-20&limit=100`

- **Description:** Retrieves historical OHLCV bars for charts and downstream analytics.
- **Query Parameters:**
  - `interval` (string, optional, default: `"1d"`): `"1d"`, `"1w"`, or `"1mo"`.
  - `start_date` (string, optional): ISO-8601 date/timestamp.
  - `end_date` (string, optional): ISO-8601 date/timestamp.
  - `limit` (integer, optional, default: `100`, max: `1000`).
- **Response `data` payload:**

```json
{
  "symbol": "JKH.N0000",
  "interval": "1d",
  "count": 2,
  "bars": [
    {
      "timestamp": "2026-11-19T00:00:00Z",
      "open": 193.0,
      "high": 200.0,
      "low": 192.5,
      "close": 198.5,
      "volume": 1420500,
      "turnover": 281969250.0
    },
    {
      "timestamp": "2026-11-18T00:00:00Z",
      "open": 190.0,
      "high": 194.0,
      "low": 189.5,
      "close": 192.5,
      "volume": 980200,
      "turnover": 188688500.0
    }
  ]
}
```

---

## 5. Inter-Module Dependency Guarantees

- **For Member 2 (Portfolio & Alerts):** Internal Python method `get_latest_price(symbol: str) -> float` will be exposed directly by the service layer for synchronous price lookups.
- **For Member 3 (News):** Symbol list and alias mappings will be exposed via a lightweight cached lookup to correlate article entities with tickers.
- **For Member 1 (Data Ingestion & Pipeline):** The `PriceBar` schema defined above is the exact schema that the CSV/JSON ingestion pipeline must output.
- **For Member 4 (AI Assistant & Dashboard):** Market summaries, movers, historical prices, indicators, and momentum endpoints provide structured context for the Personal Dashboard and AI Financial Assistant.
- **For Member 5 (Predictive Analytics):** `GET /api/v1/market/history/{symbol}` guarantees clean, ascending or descending chronological bars without missing days or negative volumes.
