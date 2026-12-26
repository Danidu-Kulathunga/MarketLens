-- M2-02: PostgreSQL-specific case-insensitive unique indexes and cross-service FKs
-- Safely attaches foreign keys to users(id) (M5) and instruments(id) (M1) when present,
-- allowing migrations to succeed cleanly on an empty database as well as the shared stack.

CREATE UNIQUE INDEX IF NOT EXISTS uq_portfolios_user_name_lower
    ON portfolios (user_id, LOWER(name));

CREATE UNIQUE INDEX IF NOT EXISTS uq_watchlists_user_name_lower
    ON watchlists (user_id, LOWER(name));

DO $$
BEGIN
    -- Attach user foreign keys when M5's users table exists
    IF to_regclass('public.users') IS NOT NULL THEN
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_portfolios_user') THEN
            ALTER TABLE portfolios
                ADD CONSTRAINT fk_portfolios_user
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE;
        END IF;

        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_watchlists_user') THEN
            ALTER TABLE watchlists
                ADD CONSTRAINT fk_watchlists_user
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE;
        END IF;

        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_alert_rules_user') THEN
            ALTER TABLE alert_rules
                ADD CONSTRAINT fk_alert_rules_user
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE;
        END IF;

        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_alert_trigger_events_user') THEN
            ALTER TABLE alert_trigger_events
                ADD CONSTRAINT fk_alert_trigger_events_user
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE;
        END IF;
    END IF;

    -- Attach instrument foreign keys when M1's instruments table exists
    IF to_regclass('public.instruments') IS NOT NULL THEN
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_portfolio_holdings_instrument') THEN
            ALTER TABLE portfolio_holdings
                ADD CONSTRAINT fk_portfolio_holdings_instrument
                FOREIGN KEY (instrument_id) REFERENCES instruments (id) ON DELETE RESTRICT;
        END IF;

        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_transactions_instrument') THEN
            ALTER TABLE transactions
                ADD CONSTRAINT fk_transactions_instrument
                FOREIGN KEY (instrument_id) REFERENCES instruments (id) ON DELETE RESTRICT;
        END IF;

        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_watchlist_items_instrument') THEN
            ALTER TABLE watchlist_items
                ADD CONSTRAINT fk_watchlist_items_instrument
                FOREIGN KEY (instrument_id) REFERENCES instruments (id) ON DELETE RESTRICT;
        END IF;

        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_alert_rules_instrument') THEN
            ALTER TABLE alert_rules
                ADD CONSTRAINT fk_alert_rules_instrument
                FOREIGN KEY (instrument_id) REFERENCES instruments (id) ON DELETE RESTRICT;
        END IF;

        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_alert_trigger_events_instrument') THEN
            ALTER TABLE alert_trigger_events
                ADD CONSTRAINT fk_alert_trigger_events_instrument
                FOREIGN KEY (instrument_id) REFERENCES instruments (id) ON DELETE RESTRICT;
        END IF;
    END IF;
END $$;
