"""News ingestion package for MarketLens News & Intelligence Service."""

from __future__ import annotations

from .economynext import fetch_economynext_posts, parse_published_at, strip_html

__all__ = [
    "fetch_economynext_posts",
    "parse_published_at",
    "strip_html",
]
