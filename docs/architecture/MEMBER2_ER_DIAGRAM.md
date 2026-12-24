# Portfolio, Watchlist & Alert Database Schema (M2-02)

**Owner:** Member 2 — Portfolio, Watchlist & Alert Management  
**Service:** `backend/portfolio-service` (Java 17 / Spring Boot 3.2, Flyway `portfolio_schema_history`)  
**Database:** PostgreSQL 16 (shared `marketlens` database; isolated Flyway history table)  
**Contract:** [PORTFOLIO_CONTRACT.md](../api/PORTFOLIO_CONTRACT.md)

---

## Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--o{ portfolios : "owns (CASCADE)"
    users ||--o{ watchlists : "owns (CASCADE)"
    users ||--o{ alert_rules : "configures (CASCADE)"
    users ||--o{ alert_trigger_events : "receives (CASCADE)"

    portfolios ||--o{ portfolio_holdings : "contains (CASCADE)"
    portfolios ||--o{ transactions : "records (CASCADE)"
    watchlists ||--o{ watchlist_items : "tracks (CASCADE)"
    alert_rules ||--o{ alert_trigger_events : "emits (CASCADE)"

    instruments ||--o{ portfolio_holdings : "referenced by (RESTRICT)"
    instruments ||--o{ transactions : "referenced by (RESTRICT)"
    instruments ||--o{ watchlist_items : "referenced by (RESTRICT)"
    instruments ||--o{ alert_rules : "referenced by (RESTRICT)"
    instruments ||--o{ alert_trigger_events : "referenced by (RESTRICT)"

    users {
        uuid id PK "Owned by M5 (user-auth-service)"
    }

    instruments {
        uuid id PK "Owned by M1 (market-data-service)"
        varchar symbol UK "Canonical ticker (e.g. AAPL, JKH.N0000)"
    }

    portfolios {
        uuid id PK
        uuid user_id FK "-> users.id ON DELETE CASCADE"
        varchar name "Unique per user (case-insensitive)"
        varchar description "Nullable, max 500"
        varchar currency "Default: USD"
        timestamptz created_at
        timestamptz updated_at
    }

    portfolio_holdings {
        uuid id PK
        uuid portfolio_id FK "-> portfolios.id ON DELETE CASCADE"
        uuid instrument_id FK "Nullable, -> instruments.id ON DELETE RESTRICT"
        varchar symbol "Canonical uppercase ticker (max 32)"
        numeric quantity "NUMERIC(18,6), CHECK > 0"
        numeric avg_purchase_price "NUMERIC(18,4), CHECK >= 0"
        date purchase_date
        varchar notes "Nullable, max 500"
        timestamptz created_at
        timestamptz updated_at
    }

    transactions {
        uuid id PK "Sprint 2 ledger (table created in Sprint 1)"
        uuid portfolio_id FK "-> portfolios.id ON DELETE CASCADE"
        uuid instrument_id FK "Nullable, -> instruments.id ON DELETE RESTRICT"
        varchar symbol "Canonical uppercase ticker (max 32)"
        varchar transaction_type "BUY | SELL"
        numeric quantity "NUMERIC(18,6), CHECK > 0"
        numeric price "NUMERIC(18,4), CHECK >= 0"
        numeric fees "NUMERIC(18,4), CHECK >= 0, default 0"
        timestamptz executed_at
        varchar notes "Nullable, max 500"
        timestamptz created_at
    }

    watchlists {
        uuid id PK
        uuid user_id FK "-> users.id ON DELETE CASCADE"
        varchar name "Unique per user (case-insensitive)"
        timestamptz created_at
        timestamptz updated_at
    }

    watchlist_items {
        uuid id PK
        uuid watchlist_id FK "-> watchlists.id ON DELETE CASCADE"
        uuid instrument_id FK "Nullable, -> instruments.id ON DELETE RESTRICT"
        varchar symbol "Unique (watchlist_id, symbol) & (watchlist_id, instrument_id)"
        varchar notes "Nullable, max 300"
        timestamptz added_at
    }

    alert_rules {
        uuid id PK
        uuid user_id FK "-> users.id ON DELETE CASCADE"
        varchar target_type "SYMBOL | WATCHLIST | PORTFOLIO"
        uuid instrument_id FK "Nullable, -> instruments.id ON DELETE RESTRICT"
        varchar symbol "Required when target_type = SYMBOL"
        uuid target_id "Required when target_type IN (WATCHLIST, PORTFOLIO)"
        varchar rule_type "PRICE_ABOVE | PRICE_BELOW | PERCENT_CHANGE"
        numeric threshold_value "PRICE_*: > 0; PERCENT_CHANGE: <> 0"
        boolean enabled "Default: true"
        varchar notes "Nullable, max 300"
        timestamptz created_at
        timestamptz updated_at
    }

    alert_trigger_events {
        uuid id PK "Populated by Sprint 2 evaluation engine"
        uuid alert_rule_id FK "-> alert_rules.id ON DELETE CASCADE"
        uuid user_id FK "-> users.id ON DELETE CASCADE"
        uuid instrument_id FK "Nullable, -> instruments.id ON DELETE RESTRICT"
        varchar symbol "Canonical uppercase ticker (max 32)"
        varchar condition "PRICE_ABOVE | PRICE_BELOW | PERCENT_CHANGE"
        numeric threshold_value "NUMERIC(18,4)"
        numeric observed_value "NUMERIC(18,4), CHECK >= 0"
        timestamptz triggered_at
    }
```

---

## Migration Strategy & Isolation

| Migration | Scope | Purpose |
|---|---|---|
| `db/migration/common/V1__create_portfolio_schema.sql` | Portable (PostgreSQL + H2 tests) | Creates all 7 tables, internal `ON DELETE CASCADE` FKs, `CHECK` constraints, `UNIQUE` constraints, and B-tree indexes. |
| `db/migration/postgresql/V2__link_external_fks_and_indexes.sql` | PostgreSQL only (`{vendor}`) | Adds case-insensitive unique indexes `uq_portfolios_user_name_lower` and `uq_watchlists_user_name_lower`, and conditionally attaches FKs to `users(id)` (`ON DELETE CASCADE`) and `instruments(id)` (`ON DELETE RESTRICT`) whenever those tables exist. |

### Key Design Decisions
- **Isolated Flyway metadata table (`portfolio_schema_history`):** Prevents collision with Member 5's `auth_schema_history` inside the shared `marketlens` PostgreSQL database.
- **Clean empty-DB startup:** Conditional FK attachment in `V2` lets `portfolio-service` migrate cleanly against an empty database or independently of startup order, while enforcing referential integrity once `users` (M5) and `instruments` (M1) exist.
- **Dual uniqueness on `watchlist_items`:** Enforces both `UNIQUE (watchlist_id, instrument_id)` (canonical M1 reference) and `UNIQUE (watchlist_id, symbol)` (prevents duplicate tickers even when `instrument_id` is nullable during Sprint 1).
