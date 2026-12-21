"""EconomyNext news intelligence ingestion pipeline and CLI entrypoint."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from typing import Any, Optional

from app.db import get_db_connection
from app.ingestion.economynext import fetch_economynext_posts
from app.intelligence import (
    ECONOMYNEXT_CATEGORIES,
    classify_article_events,
    classify_scope,
    derive_primary_category,
    detect_market_wrap,
    link_article_entities,
    normalize_url,
    passes_global_macro_gate,
    score_article,
    tag_sectors,
)
from app.repository import (
    create_ingest_run,
    finish_ingest_run,
    upsert_article_with_companies,
)

PIPELINE_VERSION = "marketlens_news_collector_v1"
ECONOMYNEXT_SOURCE_LABEL = "EconomyNext"


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def deduplicate_by_canonical_url(
    posts: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    """Deduplicate raw posts in-memory by normalized canonical_url, keeping richer content."""
    by_canon: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    deduped_count = 0

    for post in posts:
        canon = normalize_url(str(post.get("url") or ""))
        if not canon:
            continue
        candidate = dict(post)
        candidate["canonical_url"] = canon

        prev = by_canon.get(canon)
        if prev is None:
            by_canon[canon] = candidate
            order.append(canon)
            continue

        deduped_count += 1
        prev_score = (len(str(prev.get("content") or "")), len(str(prev.get("summary") or "")))
        cand_score = (len(str(candidate.get("content") or "")), len(str(candidate.get("summary") or "")))
        if cand_score > prev_score:
            by_canon[canon] = candidate

    return [by_canon[c] for c in order], deduped_count


def enrich_economynext_post(post: dict[str, Any]) -> Optional[dict[str, Any]]:
    """Run a fetched EconomyNext post through the deterministic intelligence pipeline.

    Returns an enriched dict ready for DB upsert, or None if filtered out by the global macro gate.
    """
    title = str(post.get("title") or "").strip()
    summary = post.get("summary")
    content = str(post.get("content") or "").strip()
    url = str(post.get("url") or "").strip()
    raw_html = str(post.get("raw_html") or "")
    wp_category_ids = [int(c) for c in (post.get("wp_category_ids") or [])]
    wp_tags = [int(t) for t in (post.get("wp_tags") or [])]

    # 1. Canonical URL normalization
    canonical_url = str(post.get("canonical_url") or "") or normalize_url(url)
    if not title or not url or not canonical_url:
        return None

    # 2. Market wrap detection
    is_wrap = detect_market_wrap(title, content)

    # 3. CSE entity linking
    matches = link_article_entities(
        title,
        content,
        raw_html=raw_html,
        is_market_wrap=is_wrap,
        allow_aliases=True,
    )

    # 4. GICS sector tagging
    sector_codes = tag_sectors(title, summary, content, wp_category_ids)

    # 5. Scope classification (use lowercase "economynext" per classify_scope contract)
    scope = classify_scope(
        "economynext",
        title,
        wp_category_ids,
        matches,
        sector_codes,
        is_wrap,
    )

    # 6. Global macro transmission gate
    macro_gate_channels: list[str] = []
    if scope == "global":
        passed, macro_gate_channels = passes_global_macro_gate(title, summary)
        if not passed:
            return None

    # 7. Corporate event classification
    event_types = classify_article_events(
        title,
        content,
        matches,
        is_market_wrap=is_wrap,
    )

    # 8. Deterministic financial lexicon sentiment & uncertainty scoring
    sentiment = score_article(
        title,
        content,
        event_types,
        is_market_wrap=is_wrap,
    )

    # 9. Human-readable primary category
    category = derive_primary_category(sector_codes, scope, wp_category_ids)

    # 10. Content hash & structured source metadata
    content_sha256 = _sha256_text(f"{title}\n{summary or ''}\n{content}")
    source_meta: dict[str, Any] = {
        "wp_categories": wp_category_ids,
        "wp_category_names": [
            ECONOMYNEXT_CATEGORIES[c] for c in wp_category_ids if c in ECONOMYNEXT_CATEGORIES
        ],
        "wp_tags": wp_tags,
        "positive_hits": sentiment.positive_hits,
        "negative_hits": sentiment.negative_hits,
        "risk_hits": sentiment.risk_hits,
        "fx_rate_policy_hits": sentiment.fx_rate_policy_hits,
    }
    if post.get("slug"):
        source_meta["slug"] = post["slug"]
    if post.get("date_lkt"):
        source_meta["date_lkt"] = post["date_lkt"]
    if post.get("modified_gmt"):
        source_meta["modified_gmt"] = post["modified_gmt"]
    if macro_gate_channels:
        source_meta["macro_gate_channels"] = macro_gate_channels

    return {
        "title": title,
        "source": ECONOMYNEXT_SOURCE_LABEL,
        "published_at": post["published_at"],
        "url": url,
        "canonical_url": canonical_url,
        "external_id": str(post["external_id"]),
        "summary": summary,
        "content": content,
        "category": category,
        "scope": scope,
        "sector_codes": sector_codes,
        "is_market_wrap": is_wrap,
        "event_types": event_types,
        "headline_polarity": sentiment.headline_polarity,
        "body_polarity": sentiment.body_polarity,
        "polarity_score": sentiment.polarity_score,
        "uncertainty_risk_score": sentiment.uncertainty_risk_score,
        "content_sha256": content_sha256,
        "source_meta": source_meta,
        "symbol_matches": matches,
    }


def run_ingestion(days: int = 14, dry_run: bool = False) -> dict[str, Any]:
    """Fetch, enrich, deduplicate, and optionally persist EconomyNext intelligence articles."""
    if days < 1:
        raise ValueError("days must be >= 1")

    raw_posts, fetch_stats = fetch_economynext_posts(days_back=days)
    deduped_posts, deduped_count = deduplicate_by_canonical_url(raw_posts)

    enriched_items: list[dict[str, Any]] = []
    dropped_global_noise = 0
    scope_counts: Counter[str] = Counter()
    total_symbol_links = 0

    for post in deduped_posts:
        enriched = enrich_economynext_post(post)
        if enriched is None:
            dropped_global_noise += 1
            continue
        enriched_items.append(enriched)
        scope_counts[enriched["scope"]] += 1
        total_symbol_links += len(enriched["symbol_matches"])

    source_stats: dict[str, Any] = {
        "economynext": {
            **fetch_stats,
            "deduped_canonical_url": deduped_count,
            "dropped_global_noise": dropped_global_noise,
            "enriched_items": len(enriched_items),
            "scope_counts": dict(scope_counts),
        }
    }

    if dry_run:
        return {
            "status": "dry_run",
            "run_id": None,
            "pipeline_version": PIPELINE_VERSION,
            "days_back": days,
            "items_fetched": len(raw_posts),
            "items_enriched": len(enriched_items),
            "items_upserted": 0,
            "symbol_links_upserted": total_symbol_links,
            "dropped_global_noise": dropped_global_noise,
            "scope_counts": dict(scope_counts),
            "source_stats": source_stats,
        }

    with get_db_connection() as conn:
        run_id = create_ingest_run(
            conn,
            pipeline_version=PIPELINE_VERSION,
            sources_requested=["economynext"],
            days_back=days,
        )
        conn.commit()

        items_upserted = 0
        links_upserted = 0
        try:
            for item in enriched_items:
                _, link_count = upsert_article_with_companies(
                    conn,
                    title=item["title"],
                    source=item["source"],
                    published_at=item["published_at"],
                    url=item["url"],
                    canonical_url=item["canonical_url"],
                    external_id=item["external_id"],
                    summary=item["summary"],
                    content=item["content"],
                    category=item["category"],
                    scope=item["scope"],
                    sector_codes=item["sector_codes"],
                    is_market_wrap=item["is_market_wrap"],
                    event_types=item["event_types"],
                    headline_polarity=item["headline_polarity"],
                    body_polarity=item["body_polarity"],
                    polarity_score=item["polarity_score"],
                    uncertainty_risk_score=item["uncertainty_risk_score"],
                    content_sha256=item["content_sha256"],
                    source_meta=item["source_meta"],
                    run_id=run_id,
                    symbol_matches=item["symbol_matches"],
                )
                items_upserted += 1
                links_upserted += link_count

            finish_ingest_run(
                conn,
                run_id,
                status="completed",
                items_fetched=len(raw_posts),
                items_upserted=items_upserted,
                symbol_links_upserted=links_upserted,
                source_stats=source_stats,
            )
            conn.commit()
        except Exception as exc:
            conn.rollback()
            finish_ingest_run(
                conn,
                run_id,
                status="failed",
                items_fetched=len(raw_posts),
                items_upserted=0,
                symbol_links_upserted=0,
                source_stats=source_stats,
                error_message=f"{type(exc).__name__}: {str(exc)[:500]}",
            )
            conn.commit()
            raise

    return {
        "status": "completed",
        "run_id": run_id,
        "pipeline_version": PIPELINE_VERSION,
        "days_back": days,
        "items_fetched": len(raw_posts),
        "items_enriched": len(enriched_items),
        "items_upserted": items_upserted,
        "symbol_links_upserted": links_upserted,
        "dropped_global_noise": dropped_global_noise,
        "scope_counts": dict(scope_counts),
        "source_stats": source_stats,
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run MarketLens EconomyNext news intelligence ingestion."
    )
    parser.add_argument(
        "--days",
        type=int,
        default=14,
        help="Lookback window in days (default: 14).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch, enrich, and report summary without writing to PostgreSQL.",
    )
    args = parser.parse_args(argv)

    summary = run_ingestion(days=args.days, dry_run=args.dry_run)
    print(json.dumps(summary, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
