-- MarketLens News & Intelligence Service Schema Migration (Member 3)
-- 001: Create canonical news_articles and article_companies tables with indexes

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 1. Canonical News Articles Table
CREATE TABLE IF NOT EXISTS news_articles (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    title TEXT NOT NULL,
    source VARCHAR(100) NOT NULL,
    published_at TIMESTAMP WITH TIME ZONE NOT NULL,
    url TEXT UNIQUE NOT NULL, -- Database-level duplicate prevention
    summary TEXT,
    content TEXT, -- Stored internally for search, matching, and future AI sentiment (not exposed in v1 API)
    category VARCHAR(100),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 2. Article-to-Company Mapping Table (CSE Stock Symbols)
CREATE TABLE IF NOT EXISTS article_companies (
    article_id UUID NOT NULL REFERENCES news_articles(id) ON DELETE CASCADE,
    symbol VARCHAR(20) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (article_id, symbol)
);

-- 3. Indexes
-- Supports /news/latest and stable pagination tie-breaking
CREATE INDEX IF NOT EXISTS idx_news_articles_published_at_id
    ON news_articles (published_at DESC, id DESC);

CREATE INDEX IF NOT EXISTS idx_news_articles_source
    ON news_articles (source);

CREATE INDEX IF NOT EXISTS idx_news_articles_category
    ON news_articles (category);

-- Supports /news/companies/{symbol}
CREATE INDEX IF NOT EXISTS idx_article_companies_symbol
    ON article_companies (symbol);
