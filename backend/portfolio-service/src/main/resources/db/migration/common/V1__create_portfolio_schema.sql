-- M2-02: Core Portfolio, Watchlist, and Alert schema
-- Portable SQL compatible with PostgreSQL 16 and H2 (PostgreSQL mode) for clean tests.
-- Cross-service foreign keys to users(id) and instruments(id) plus case-insensitive
-- unique indexes are attached in postgresql/V2__link_external_fks_and_indexes.sql.

CREATE TABLE portfolios (
    id          UUID PRIMARY KEY,
    user_id     UUID                     NOT NULL,
    name        VARCHAR(100)             NOT NULL,
    description VARCHAR(500),
    currency    VARCHAR(10)              NOT NULL DEFAULT 'USD',
    created_at  TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_portfolios_name_not_blank     CHECK (LENGTH(TRIM(name)) > 0),
    CONSTRAINT chk_portfolios_currency_not_blank CHECK (LENGTH(TRIM(currency)) > 0)
);

CREATE INDEX idx_portfolios_user_id ON portfolios (user_id);

CREATE TABLE portfolio_holdings (
    id                 UUID PRIMARY KEY,
    portfolio_id       UUID                     NOT NULL REFERENCES portfolios (id) ON DELETE CASCADE,
    instrument_id      UUID,
    symbol             VARCHAR(32)              NOT NULL,
    quantity           NUMERIC(18, 6)           NOT NULL,
    avg_purchase_price NUMERIC(18, 4)           NOT NULL,
    purchase_date      DATE                     NOT NULL,
    notes              VARCHAR(500),
    created_at         TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at         TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_holdings_symbol_not_blank   CHECK (LENGTH(TRIM(symbol)) > 0),
    CONSTRAINT chk_holdings_quantity_positive  CHECK (quantity > 0),
    CONSTRAINT chk_holdings_price_non_negative CHECK (avg_purchase_price >= 0)
);

CREATE INDEX idx_portfolio_holdings_portfolio_id  ON portfolio_holdings (portfolio_id);
CREATE INDEX idx_portfolio_holdings_instrument_id ON portfolio_holdings (instrument_id);
CREATE INDEX idx_portfolio_holdings_symbol        ON portfolio_holdings (symbol);

-- Table reserved for Sprint 2 simulated BUY/SELL transactions
CREATE TABLE transactions (
    id               UUID PRIMARY KEY,
    portfolio_id     UUID                     NOT NULL REFERENCES portfolios (id) ON DELETE CASCADE,
    instrument_id    UUID,
    symbol           VARCHAR(32)              NOT NULL,
    transaction_type VARCHAR(10)              NOT NULL,
    quantity         NUMERIC(18, 6)           NOT NULL,
    price            NUMERIC(18, 4)           NOT NULL,
    fees             NUMERIC(18, 4)           NOT NULL DEFAULT 0,
    executed_at      TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    notes            VARCHAR(500),
    created_at       TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_transactions_symbol_not_blank  CHECK (LENGTH(TRIM(symbol)) > 0),
    CONSTRAINT chk_transactions_type              CHECK (transaction_type IN ('BUY', 'SELL')),
    CONSTRAINT chk_transactions_quantity_positive CHECK (quantity > 0),
    CONSTRAINT chk_transactions_price_non_neg     CHECK (price >= 0),
    CONSTRAINT chk_transactions_fees_non_neg      CHECK (fees >= 0)
);

CREATE INDEX idx_transactions_portfolio_id  ON transactions (portfolio_id);
CREATE INDEX idx_transactions_instrument_id ON transactions (instrument_id);
CREATE INDEX idx_transactions_executed_at   ON transactions (executed_at);

CREATE TABLE watchlists (
    id         UUID PRIMARY KEY,
    user_id    UUID                     NOT NULL,
    name       VARCHAR(100)             NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_watchlists_name_not_blank CHECK (LENGTH(TRIM(name)) > 0)
);

CREATE INDEX idx_watchlists_user_id ON watchlists (user_id);

CREATE TABLE watchlist_items (
    id            UUID PRIMARY KEY,
    watchlist_id  UUID                     NOT NULL REFERENCES watchlists (id) ON DELETE CASCADE,
    instrument_id UUID,
    symbol        VARCHAR(32)              NOT NULL,
    notes         VARCHAR(300),
    added_at      TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_watchlist_items_symbol_not_blank CHECK (LENGTH(TRIM(symbol)) > 0),
    CONSTRAINT uq_watchlist_items_watchlist_instrument UNIQUE (watchlist_id, instrument_id),
    CONSTRAINT uq_watchlist_items_watchlist_symbol     UNIQUE (watchlist_id, symbol)
);

CREATE INDEX idx_watchlist_items_watchlist_id  ON watchlist_items (watchlist_id);
CREATE INDEX idx_watchlist_items_instrument_id ON watchlist_items (instrument_id);
CREATE INDEX idx_watchlist_items_symbol        ON watchlist_items (symbol);

CREATE TABLE alert_rules (
    id              UUID PRIMARY KEY,
    user_id         UUID                     NOT NULL,
    target_type     VARCHAR(20)              NOT NULL,
    instrument_id   UUID,
    symbol          VARCHAR(32),
    target_id       UUID,
    rule_type       VARCHAR(20)              NOT NULL,
    threshold_value NUMERIC(18, 4)           NOT NULL,
    enabled         BOOLEAN                  NOT NULL DEFAULT TRUE,
    notes           VARCHAR(300),
    created_at      TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_alert_rules_target_type CHECK (target_type IN ('SYMBOL', 'WATCHLIST', 'PORTFOLIO')),
    CONSTRAINT chk_alert_rules_rule_type   CHECK (rule_type IN ('PRICE_ABOVE', 'PRICE_BELOW', 'PERCENT_CHANGE')),
    CONSTRAINT chk_alert_rules_threshold   CHECK (
        (rule_type IN ('PRICE_ABOVE', 'PRICE_BELOW') AND threshold_value > 0)
        OR (rule_type = 'PERCENT_CHANGE' AND threshold_value <> 0)
    ),
    CONSTRAINT chk_alert_rules_target_binding CHECK (
        (target_type = 'SYMBOL' AND symbol IS NOT NULL AND LENGTH(TRIM(symbol)) > 0)
        OR (target_type IN ('WATCHLIST', 'PORTFOLIO') AND target_id IS NOT NULL)
    )
);

CREATE INDEX idx_alert_rules_user_id       ON alert_rules (user_id);
CREATE INDEX idx_alert_rules_instrument_id ON alert_rules (instrument_id);
CREATE INDEX idx_alert_rules_symbol        ON alert_rules (symbol);
CREATE INDEX idx_alert_rules_enabled       ON alert_rules (enabled);

CREATE TABLE alert_trigger_events (
    id              UUID PRIMARY KEY,
    alert_rule_id   UUID                     NOT NULL REFERENCES alert_rules (id) ON DELETE CASCADE,
    user_id         UUID                     NOT NULL,
    instrument_id   UUID,
    symbol          VARCHAR(32)              NOT NULL,
    condition       VARCHAR(20)              NOT NULL,
    threshold_value NUMERIC(18, 4)           NOT NULL,
    observed_value  NUMERIC(18, 4)           NOT NULL,
    triggered_at    TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_alert_trigger_symbol_not_blank    CHECK (LENGTH(TRIM(symbol)) > 0),
    CONSTRAINT chk_alert_trigger_condition           CHECK (condition IN ('PRICE_ABOVE', 'PRICE_BELOW', 'PERCENT_CHANGE')),
    CONSTRAINT chk_alert_trigger_observed_non_neg    CHECK (observed_value >= 0)
);

CREATE INDEX idx_alert_trigger_events_rule_id      ON alert_trigger_events (alert_rule_id);
CREATE INDEX idx_alert_trigger_events_user_id      ON alert_trigger_events (user_id);
CREATE INDEX idx_alert_trigger_events_triggered_at ON alert_trigger_events (triggered_at);
