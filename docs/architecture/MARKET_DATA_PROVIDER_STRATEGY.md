# MarketLens — Multi-Market Data Provider, Silent CSE Routing & Failover Strategy

This document specifies the backend architecture, failover logic, database provenance rules, and Admin health telemetry API for MarketLens's hybrid market-data retrieval strategy (covering Sprint 1 tasks **`[M1-03]`** and **`[M1-04]`**).

---

## 1. Architectural Goal

MarketLens is designed to support **multiple global markets** over time (via a configurable Universal Data Provider API key) while **silently relying on the free Colombo Stock Exchange (CSE) public API + an automatic backup API** for Sri Lankan securities in the backend:

- **Analysts & downstream modules (`portfolio`, `news`, `ai`)** only interact with canonical MarketLens models and never know or care which upstream provider fulfilled a symbol.
- **Admins & Data Managers** have full operational visibility on the **Data Management / API Health** dashboard and **Admin System Settings** page — including live provider status, latency, active failover banners, and manual retry/test controls.

```text
Market Data Request / Scheduled Sync
                 │
                 ▼
       ┌───────────────────┐
       │ MarketDataRouter  │  (Routes by normalized exchange / symbol)
       └─────────┬─────────┘
                 │
    ┌────────────┴────────────────────────────┐
    │ CSE (*.N0000 / *.X0000 / exchange=CSE)  │ Global markets (e.g. AAPL, MSFT)
    ▼                                         ▼
┌──────────────────────────┐        ┌──────────────────────────┐
│ Primary (Silent):        │        │ Universal Provider:      │
│ CsePortalProvider        │        │ TwelveDataProvider       │
│ (cse.lk/api/, keyless)   │        │ (Admin API Key / .env)   │
└────────────┬─────────────┘        └──────────────────────────┘
             │ timeout / 5xx / schema break / date gap
             ▼ (auto-failover + Admin alert)
┌──────────────────────────┐
│ Backup API:              │
│ CseBackupProvider        │
│ (tvDatafeed / CSELK)     │
└────────────┬─────────────┘
             │
             ▼
  Canonical Models (Quote / PriceBar / Instrument)
             │
             ▼
  TimescaleDB (historical_prices: source="cse" | "global")
  + Telemetry (market_sync_records: actual provider code)
             │
             ▼
  Admin API Health Page (/data-management)
```

---

## 2. Backend Module Layout (`backend/market-data-service/app/`)

| File | Responsibility |
| :--- | :--- |
| `app/config.py` | Pydantic `BaseSettings` reading `.env` defaults (`TWELVE_DATA_API_KEY` optional, `CSE_BASE_URL`, `CSE_BACKUP_ENABLED`, `CSE_FAILOVER_THRESHOLD`, `CSE_RECOVERY_COOLDOWN_SECONDS`, timeouts, retries). |
| `app/exceptions.py` | Typed provider exceptions (`ProviderError`, `ProviderRateLimitError`, `ProviderSchemaError`, `ProviderUnconfiguredError`) mapped to API contract code `PROVIDER_ERROR`. |
| `app/schemas/canonical.py` | Canonical `CanonicalQuote`, `CanonicalPriceBar`, `CanonicalInstrument`, and `ProviderHealthSnapshot` models. No raw upstream JSON leaks past the adapter boundary. |
| `app/providers/base.py` | Abstract `MarketDataProvider` interface (`code`, `get_quote`, `get_batch_quotes`, `get_historical_bars`, `search_symbols`, `health_check`). |
| `app/providers/normalizer.py` | Symbol normalization (uppercase, trim, aliases) and exchange classification. Preserves CSE voting (`.N0000`) and non-voting (`.X0000`) suffixes and aligns with Member 3's `cse_symbols.json` (`primary_symbol` = `COMB.N0000`, `base_symbol` = `COMB`). |
| `app/providers/cse_portal.py` | **Primary silent CSE adapter** (`https://www.cse.lk/api/`, `POST`, `httpx`). Uses batch `tradeSummary` (~1 request for all ~280 CSE tickers), `marketStatus` (holiday check), `marketSummery`, `aspiData`, `snpData`, `companyInfoSummery`, and `chartData`. |
| `app/providers/cse_backup.py` | **Backup CSE adapter** (`tvDatafeed`, exchange `CSELK`). Automatically triggered on primary failover or when bridging >1 trading day historical gaps (e.g., Q2 2026 → present). |
| `app/providers/twelvedata.py` | **Universal multi-market adapter** using the Admin/env API key for non-CSE symbols. Raises `ProviderUnconfiguredError` cleanly if unconfigured without impacting CSE operations. |
| `app/providers/router.py` | `MarketDataRouter` managing exchange routing, circuit-breaker failure counts, automatic failover (`cse_primary` → `cse_backup`), recovery cooldown checks, and live health telemetry. |

---

## 3. Historical Data & Scalable Ingestion Strategy (Q2 2026 Onwards)

1. **Decouple Reads from Writes:**
   - User-facing REST endpoints (`GET /api/v1/market/...`) **never** call external APIs directly; they read strictly from PostgreSQL / TimescaleDB (plus optional short-TTL cache).
2. **Three-Phase CSE Data Lifecycle:**
   - **Phase 1 — Historical Seed (1991 → Q2 2026):** Bulk-load the secured CSE Data Library files into `instruments` and `historical_prices` via idempotent upserts.
   - **Phase 2 — Watermark Gap Bridge (Q2 2026 → Today):** Query `MAX(timestamp)` per instrument and backfill missing trading days using `CseBackupProvider` (`tvDatafeed / CSELK`) or CSE `chartData`.
   - **Phase 3 — Daily EOD Scheduler (Ongoing):** Run Mon–Fri at **15:00 & 16:00 `Asia/Colombo`** (after 14:30 market close). Check `marketStatus` to skip holidays, fetch `tradeSummary` + indices in ~5 total HTTP calls, validate, and upsert idempotently.
3. **Emergency Fallback:**
   - If both automated CSE feeds fail, a Data Manager can upload a CSE daily CSV via Stream B (`/data-import`) through the exact same canonical ETL.

---

## 4. Database Provenance & Primary Key Rule

In `backend/market-data-service/app/models.py`:
- **`historical_prices`** uses composite PK `(instrument_id, timestamp, interval, source)`.
  - **Rule:** Write all CSE OHLCV rows under a single canonical `source = "cse"` (whether loaded from historical archive, `cse_primary`, `cse_backup`, or CSV upload) so TimescaleDB `time_bucket` aggregations never see duplicate candles for overlapping dates.
- **`market_data_sources`** seeds the concrete operational providers:
  - `twelvedata` (`Universal Data Provider (Twelve Data)`, `api`)
  - `cse_primary` (`CSE Primary Feed`, `api`)
  - `cse_backup` (`CSE Backup Feed (TradingView CSELK)`, `api`)
  - `csv_upload` (`Manual Dataset Upload`, `file`)
- **`market_sync_records`** logs exact provenance (`source_code`, `records_fetched`, `records_loaded`, `records_rejected`, `status` in `SUCCESS | PARTIAL | FAILOVER | FAILED`, `error_message`) for every run.

---

## 5. Circuit Breaker & Admin Health Telemetry API

### Circuit Breaker Behavior (`MarketDataRouter`)
- Track `consecutive_failures` on `cse_primary`.
- When `consecutive_failures >= CSE_FAILOVER_THRESHOLD` (default `3`), mark `cse_primary` as **`Degraded`** and switch `cse_backup` from **`Standby`** to **`Failover Active`**.
- Emit an Admin health alert (`hasAlert = true`) surfaced on `/data-management` (**Data Ingestion Providers & API Health**).
- After `CSE_RECOVERY_COOLDOWN_SECONDS` (default `300s`), probe `cse_primary.health_check()`. On success, restore primary routing and return `cse_backup` to **`Standby`**.

### Admin Provider Health & Control Endpoints
Protected by `ROLE_ADMIN` / `ROLE_DATA_MANAGER` JWT:

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/v1/market/providers/health` | Returns live status, role (`Universal` / `Silent Primary` / `Backup`), latency, synced-today record counts from `market_sync_records`, failover state, and active alerts for the Admin API Health page. |
| `POST` | `/api/v1/market/providers/{code}/test` | Executes `health_check()` for a specific provider (`twelvedata`, `cse_primary`, `cse_backup`) and returns latency + connectivity result (powers Admin **Test Connection**). |
| `POST` | `/api/v1/market/providers/{code}/sync` | Triggers a manual retry/sync and resets the circuit breaker on success (powers **Retry Sync** on API health cards). |

---

## 6. Testing Requirements (CI-Safe)

- **Zero live calls in CI:** Record static fixtures in `backend/market-data-service/tests/fixtures/` for `CsePortalProvider`, `CseBackupProvider`, and `TwelveDataProvider`.
- Required unit test cases:
  1. Symbol normalization & exchange routing (`COMB.N0000` / `COMB.X0000` → `cse_primary`; `AAPL` → `twelvedata`).
  2. Automatic failover (`cse_primary` timeout/5xx/schema error → transparent fallback to `cse_backup` + `Degraded` / `Failover Active` health telemetry).
  3. Circuit breaker recovery back to `cse_primary` after cooldown.
  4. Keyless operation for CSE even when `TWELVE_DATA_API_KEY` is unset.
