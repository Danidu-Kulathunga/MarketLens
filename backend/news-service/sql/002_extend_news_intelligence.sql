-- MarketLens News & Intelligence Service Schema Migration (Member 3)
-- 002: Add news_ingest_runs table and extend news_articles and article_companies for news intelligence

-- 1. Collector Ingest Runs Table
CREATE TABLE IF NOT EXISTS news_ingest_runs (
    run_id BIGSERIAL PRIMARY KEY,
    pipeline_version TEXT NOT NULL,
    sources_requested TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    days_back INTEGER NOT NULL DEFAULT 14 CHECK (days_back >= 1),
    items_fetched INTEGER NOT NULL DEFAULT 0 CHECK (items_fetched >= 0),
    items_upserted INTEGER NOT NULL DEFAULT 0 CHECK (items_upserted >= 0),
    symbol_links_upserted INTEGER NOT NULL DEFAULT 0 CHECK (symbol_links_upserted >= 0),
    source_stats JSONB NOT NULL DEFAULT '{}'::JSONB,
    status TEXT NOT NULL CHECK (status IN ('running', 'completed', 'failed')),
    error_message TEXT,
    started_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMPTZ
);

-- 2. Extend news_articles with intelligence, deduplication, and lineage fields
ALTER TABLE news_articles
    ADD COLUMN IF NOT EXISTS canonical_url TEXT;

ALTER TABLE news_articles
    ADD COLUMN IF NOT EXISTS external_id TEXT;

ALTER TABLE news_articles
    ADD COLUMN IF NOT EXISTS scope TEXT NOT NULL DEFAULT 'sri_lanka'
        CHECK (scope IN ('company', 'sector', 'sri_lanka', 'global'));

ALTER TABLE news_articles
    ADD COLUMN IF NOT EXISTS sector_codes TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[];

ALTER TABLE news_articles
    ADD COLUMN IF NOT EXISTS is_market_wrap BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE news_articles
    ADD COLUMN IF NOT EXISTS event_types TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[];

ALTER TABLE news_articles
    ADD COLUMN IF NOT EXISTS headline_polarity NUMERIC(6,4)
        CHECK (headline_polarity IS NULL OR headline_polarity BETWEEN -1 AND 1);

ALTER TABLE news_articles
    ADD COLUMN IF NOT EXISTS body_polarity NUMERIC(6,4)
        CHECK (body_polarity IS NULL OR body_polarity BETWEEN -1 AND 1);

ALTER TABLE news_articles
    ADD COLUMN IF NOT EXISTS polarity_score NUMERIC(6,4)
        CHECK (polarity_score IS NULL OR polarity_score BETWEEN -1 AND 1);

ALTER TABLE news_articles
    ADD COLUMN IF NOT EXISTS uncertainty_risk_score NUMERIC(6,4)
        CHECK (uncertainty_risk_score IS NULL OR uncertainty_risk_score BETWEEN 0 AND 1);

ALTER TABLE news_articles
    ADD COLUMN IF NOT EXISTS content_sha256 TEXT;

ALTER TABLE news_articles
    ADD COLUMN IF NOT EXISTS source_meta JSONB NOT NULL DEFAULT '{}'::JSONB;

ALTER TABLE news_articles
    ADD COLUMN IF NOT EXISTS last_run_id BIGINT REFERENCES news_ingest_runs(run_id) ON DELETE SET NULL;

-- 3. Extend article_companies with entity-matching metadata
ALTER TABLE article_companies
    ADD COLUMN IF NOT EXISTS match_method TEXT
        CHECK (match_method IS NULL OR match_method IN ('cdn_pdf_url', 'explicit_cse_ticker', 'paren_ticker', 'company_alias'));

ALTER TABLE article_companies
    ADD COLUMN IF NOT EXISTS matched_alias TEXT;

ALTER TABLE article_companies
    ADD COLUMN IF NOT EXISTS confidence NUMERIC(4,2)
        CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1);

ALTER TABLE article_companies
    ADD COLUMN IF NOT EXISTS in_headline BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE article_companies
    ADD COLUMN IF NOT EXISTS mention_count INTEGER NOT NULL DEFAULT 1
        CHECK (mention_count >= 1);

-- 4. Indexes
CREATE UNIQUE INDEX IF NOT EXISTS idx_news_articles_canonical_url
    ON news_articles (canonical_url);

CREATE UNIQUE INDEX IF NOT EXISTS idx_news_articles_source_external_id
    ON news_articles (source, external_id);

CREATE INDEX IF NOT EXISTS idx_news_articles_scope_published_at
    ON news_articles (scope, published_at DESC);

CREATE INDEX IF NOT EXISTS idx_news_articles_sector_codes
    ON news_articles USING GIN (sector_codes);

CREATE INDEX IF NOT EXISTS idx_news_articles_event_types
    ON news_articles USING GIN (event_types);

CREATE INDEX IF NOT EXISTS idx_news_ingest_runs_started_at
    ON news_ingest_runs (started_at DESC);
