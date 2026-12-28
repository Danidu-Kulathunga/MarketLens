-- MarketLens News & Intelligence Service Schema Migration (Member 3)
-- 003: Create news_bookmarks table for Saved Articles & Research Notes

CREATE TABLE IF NOT EXISTS news_bookmarks (
    id BIGSERIAL PRIMARY KEY,
    user_id VARCHAR(128) NOT NULL,
    article_id UUID NOT NULL REFERENCES news_articles(id) ON DELETE CASCADE,
    tag VARCHAR(32) NOT NULL DEFAULT 'Research'
        CHECK (tag IN ('Research', 'Watch', 'Bullish', 'Bearish')),
    note TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, article_id)
);

CREATE INDEX IF NOT EXISTS idx_news_bookmarks_user_updated_at
    ON news_bookmarks (user_id, updated_at DESC);
