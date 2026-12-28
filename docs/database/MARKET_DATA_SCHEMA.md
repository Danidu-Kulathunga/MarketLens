# Market Data Database Schema (Module 1)

**Database:** PostgreSQL 16 + TimescaleDB  
**Service:** `backend/market-data-service`  
**Contract:** [CONTRACT_MARKET_DATA_V1.md](../api/CONTRACT_MARKET_DATA_V1.md)

## Entity-Relationship Diagram

```mermaid
erDiagram
    instruments ||--o{ historical_prices : "has OHLCV bars"
    market_data_sources ||--o{ market_sync_records : "tracks runs"

    instruments {
        uuid id PK
        varchar symbol UK "Canonical CSE symbol (e.g. JKH.N0000)"
        varchar ticker "Display alias (e.g. JKH)"
        varchar name "Legal entity name"
        varchar asset_class "EQUITY | INDEX"
        varchar exchange "Default: CSE"
        varchar currency "Default: LKR"
        varchar sector "Nullable"
        boolean is_active "Default: true"
        timestamptz created_at
        timestamptz updated_at
    }

    market_data_sources {
        int id PK
        varchar code UK "e.g. CSE_FEED, TWELVE_DATA, CSV_IMPORT"
        varchar name
        varchar source_type "API | FILE_UPLOAD"
        boolean is_active "Default: true"
    }

    market_sync_records {
        uuid id PK
        varchar source_code FK "-> market_data_sources.code"
        varchar status "RUNNING | COMPLETED | FAILED"
        int records_fetched ">= 0"
        int records_loaded ">= 0"
        int records_rejected ">= 0"
        timestamptz started_at
        timestamptz completed_at "Nullable"
        text error_message "Nullable"
    }

    historical_prices {
        uuid instrument_id PK,FK "-> instruments.id (CASCADE)"
        timestamptz timestamp PK "TimescaleDB hypertable time column"
        varchar interval PK "1d | 1w | 1mo"
        varchar source PK "Data source code"
        numeric open "> 0"
        numeric high ">= GREATEST(open, close)"
        numeric low "<= LEAST(open, close)"
        numeric close "> 0"
        bigint volume ">= 0"
        numeric turnover "Nullable, >= 0"
    }
```

## Key Indexes & TimescaleDB Configuration

- **`historical_prices` hypertable:** Partitioned on `timestamp` via `create_hypertable('historical_prices', 'timestamp')`.
- **Composite Primary Key:** `(instrument_id, timestamp, interval, source)` ensures idempotent upserts and satisfies TimescaleDB's requirement that unique keys include the partitioning column.
- **Query Indexes:**
  - `ix_historical_prices_instrument_timestamp_desc` on `(instrument_id, timestamp DESC)` for fast latest-quote and chart history lookups.
  - `ix_instruments_symbol` and `ix_instruments_ticker` for fast symbol/search resolution.
