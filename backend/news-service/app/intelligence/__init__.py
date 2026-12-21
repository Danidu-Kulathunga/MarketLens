"""Pure-Python deterministic CSE news intelligence package."""

from __future__ import annotations

from .catalog import (
    CompanyEntry,
    get_companies_by_base,
    get_company_by_symbol,
    load_company_catalog,
)
from .classifier import (
    ECONOMYNEXT_CATEGORIES,
    GICS_CATEGORY_LABELS,
    GLOBAL_MACRO_ALLOWLIST,
    SECTOR_KEYWORD_RULES,
    WP_CATEGORY_TO_GICS,
    classify_scope,
    derive_primary_category,
    normalize_url,
    passes_global_macro_gate,
    tag_sectors,
)
from .entity_linker import (
    CURATED_ALIASES,
    EXCLUDED_SYMBOLS,
    GENERIC_ALIAS_STOPWORDS,
    GENERIC_TICKER_STOPWORDS,
    EntityLinkerContext,
    SymbolMatch,
    build_alias_patterns,
    detect_market_wrap,
    get_entity_linker_context,
    link_article_entities,
)
from .events import (
    ACQ_TARGET_CLAUSE_RE,
    EVENT_RULES,
    RIGHTS_ISSUE_HEADLINE_RE,
    attribute_events_to_symbol,
    classify_article_events,
)
from .sentiment import (
    FX_RATE_POLICY_PATTERNS,
    NEGATIVE_COMPOUNDS,
    NEGATIVE_SINGLE_WORDS,
    NEGATION_TOKENS,
    POSITIVE_COMPOUNDS,
    POSITIVE_SINGLE_WORDS,
    RISK_UNCERTAINTY_PATTERNS,
    SCORING_VERSION,
    ArticleSentiment,
    compute_event_prior,
    score_article,
)

__all__ = [
    # catalog
    "CompanyEntry",
    "load_company_catalog",
    "get_company_by_symbol",
    "get_companies_by_base",
    # entity_linker
    "CURATED_ALIASES",
    "EXCLUDED_SYMBOLS",
    "GENERIC_TICKER_STOPWORDS",
    "GENERIC_ALIAS_STOPWORDS",
    "SymbolMatch",
    "EntityLinkerContext",
    "detect_market_wrap",
    "build_alias_patterns",
    "get_entity_linker_context",
    "link_article_entities",
    # events
    "EVENT_RULES",
    "RIGHTS_ISSUE_HEADLINE_RE",
    "ACQ_TARGET_CLAUSE_RE",
    "classify_article_events",
    "attribute_events_to_symbol",
    # sentiment
    "SCORING_VERSION",
    "POSITIVE_COMPOUNDS",
    "NEGATIVE_COMPOUNDS",
    "POSITIVE_SINGLE_WORDS",
    "NEGATIVE_SINGLE_WORDS",
    "NEGATION_TOKENS",
    "RISK_UNCERTAINTY_PATTERNS",
    "FX_RATE_POLICY_PATTERNS",
    "ArticleSentiment",
    "compute_event_prior",
    "score_article",
    # classifier
    "ECONOMYNEXT_CATEGORIES",
    "WP_CATEGORY_TO_GICS",
    "SECTOR_KEYWORD_RULES",
    "GLOBAL_MACRO_ALLOWLIST",
    "GICS_CATEGORY_LABELS",
    "normalize_url",
    "passes_global_macro_gate",
    "tag_sectors",
    "classify_scope",
    "derive_primary_category",
]
