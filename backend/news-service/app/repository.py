"""
MarketLens - News & Intelligence Service PostgreSQL Read Repository
Owner: Member 3 (Financial News & Market Intelligence)
"""
from datetime import datetime
from typing import Any, Optional
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from app.intelligence.catalog import get_company_by_symbol
from app.intelligence.entity_linker import SymbolMatch
from app.schemas import Article, NewsBookmark


class ArticleNotFoundError(Exception):
    """Raised when a target article does not exist in news_articles."""


class AlreadyBookmarkedError(Exception):
    """Raised when a user attempts to bookmark an already-saved article."""


SORT_COLUMNS: dict[str, str] = {
    "publishedAt": "a.published_at",
    "title": "a.title",
}

SORT_ORDERS: dict[str, str] = {
    "asc": "ASC",
    "desc": "DESC",
}


def _fetch_symbols_by_article_ids(
    conn: psycopg.Connection,
    article_ids: list[UUID],
) -> dict[UUID, list[str]]:
    """Fetch sorted company symbols grouped by article ID."""
    if not article_ids:
        return {}

    query = """
        SELECT article_id, symbol
        FROM article_companies
        WHERE article_id = ANY(%s)
        ORDER BY symbol ASC
    """
    with conn.cursor() as cur:
        cur.execute(query, (article_ids,))
        rows = cur.fetchall()

    symbols_by_article: dict[UUID, list[str]] = {}
    for row in rows:
        article_id: UUID = row["article_id"]
        symbol: str = row["symbol"]
        symbols_by_article.setdefault(article_id, []).append(symbol)

    return symbols_by_article


def _row_to_article(row: dict[str, Any], symbols: list[str]) -> Article:
    """Map a news_articles database row and its company symbols to a canonical Article."""
    return Article(
        id=row["id"],
        title=row["title"],
        source=row["source"],
        published_at=row["published_at"],
        url=row["url"],
        summary=row["summary"],
        company_symbols=symbols,
        category=row["category"],
    )


def get_article_by_id(
    conn: psycopg.Connection,
    article_id: UUID,
) -> Optional[Article]:
    """Retrieve a single canonical article by its UUID, or None if not found."""
    query = """
        SELECT id, title, source, published_at, url, summary, category
        FROM news_articles
        WHERE id = %s
    """
    with conn.cursor() as cur:
        cur.execute(query, (article_id,))
        row = cur.fetchone()

    if row is None:
        return None

    symbols_by_id = _fetch_symbols_by_article_ids(conn, [row["id"]])
    return _row_to_article(row, symbols_by_id.get(row["id"], []))


def list_articles(
    conn: psycopg.Connection,
    *,
    keyword: Optional[str] = None,
    symbol: Optional[str] = None,
    source: Optional[str] = None,
    category: Optional[str] = None,
    published_from: Optional[datetime] = None,
    published_to: Optional[datetime] = None,
    sort_by: str = "publishedAt",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Article], int]:
    """Query filtered, sorted, and paginated canonical articles with total match count."""
    sort_column = SORT_COLUMNS.get(sort_by)
    if sort_column is None:
        raise ValueError(f"Invalid sort_by value: {sort_by!r}")

    order_direction = SORT_ORDERS.get(sort_order)
    if order_direction is None:
        raise ValueError(f"Invalid sort_order value: {sort_order!r}")

    if page < 1:
        raise ValueError("page must be greater than or equal to 1")
    if page_size < 1:
        raise ValueError("page_size must be greater than or equal to 1")

    where_clauses: list[str] = []
    params: list[Any] = []

    if keyword:
        pattern = f"%{keyword}%"
        where_clauses.append(
            "(a.title ILIKE %s OR COALESCE(a.summary, '') ILIKE %s)"
        )
        params.extend([pattern, pattern])

    if symbol:
        where_clauses.append(
            "EXISTS ("
            "SELECT 1 FROM article_companies ac "
            "WHERE ac.article_id = a.id AND UPPER(ac.symbol) = UPPER(%s)"
            ")"
        )
        params.append(symbol)

    if source:
        where_clauses.append("LOWER(a.source) = LOWER(%s)")
        params.append(source)

    if category:
        where_clauses.append("LOWER(a.category) = LOWER(%s)")
        params.append(category)

    if published_from is not None:
        where_clauses.append("a.published_at >= %s")
        params.append(published_from)

    if published_to is not None:
        where_clauses.append("a.published_at <= %s")
        params.append(published_to)

    where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    count_query = f"SELECT COUNT(*) AS total FROM news_articles a{where_sql}"
    offset = (page - 1) * page_size
    list_query = (
        "SELECT a.id, a.title, a.source, a.published_at, a.url, a.summary, a.category "
        f"FROM news_articles a{where_sql} "
        f"ORDER BY {sort_column} {order_direction}, a.id {order_direction} "
        "LIMIT %s OFFSET %s"
    )

    with conn.cursor() as cur:
        cur.execute(count_query, params)
        count_row = cur.fetchone()
        total_items = int(count_row["total"]) if count_row is not None else 0

        cur.execute(list_query, [*params, page_size, offset])
        rows = cur.fetchall()

    article_ids = [row["id"] for row in rows]
    symbols_by_id = _fetch_symbols_by_article_ids(conn, article_ids)
    articles = [
        _row_to_article(row, symbols_by_id.get(row["id"], []))
        for row in rows
    ]

    return articles, total_items


def _extract_col(row: Any, key: str, idx: int = 0) -> Any:
    """Extract a column from either a dict_row mapping or a tuple row."""
    return row[key] if isinstance(row, dict) else row[idx]


def create_ingest_run(
    conn: psycopg.Connection,
    *,
    pipeline_version: str,
    sources_requested: list[str],
    days_back: int,
) -> int:
    """Insert a new `running` collector run record into `news_ingest_runs` and return `run_id`."""
    query = """
        INSERT INTO news_ingest_runs (
            pipeline_version,
            sources_requested,
            days_back,
            status
        ) VALUES (%s, %s, %s, 'running')
        RETURNING run_id
    """
    with conn.cursor() as cur:
        cur.execute(query, (pipeline_version, sources_requested, days_back))
        row = cur.fetchone()
    if row is None:
        raise RuntimeError("Failed to create news_ingest_runs record")
    return int(_extract_col(row, "run_id", 0))


def finish_ingest_run(
    conn: psycopg.Connection,
    run_id: int,
    *,
    status: str,
    items_fetched: int,
    items_upserted: int,
    symbol_links_upserted: int,
    source_stats: dict[str, Any],
    error_message: Optional[str] = None,
) -> None:
    """Finalize an existing `news_ingest_runs` record with counts, stats, and completion timestamp."""
    query = """
        UPDATE news_ingest_runs
        SET status = %s,
            items_fetched = %s,
            items_upserted = %s,
            symbol_links_upserted = %s,
            source_stats = %s,
            error_message = %s,
            completed_at = CURRENT_TIMESTAMP
        WHERE run_id = %s
    """
    with conn.cursor() as cur:
        cur.execute(
            query,
            (
                status,
                items_fetched,
                items_upserted,
                symbol_links_upserted,
                Jsonb(source_stats),
                error_message,
                run_id,
            ),
        )


def upsert_article_with_companies(
    conn: psycopg.Connection,
    *,
    title: str,
    source: str,
    published_at: datetime,
    url: str,
    canonical_url: str,
    external_id: str,
    summary: Optional[str],
    content: str,
    category: Optional[str],
    scope: str,
    sector_codes: list[str],
    is_market_wrap: bool,
    event_types: list[str],
    headline_polarity: float,
    body_polarity: float,
    polarity_score: float,
    uncertainty_risk_score: float,
    content_sha256: str,
    source_meta: dict[str, Any],
    run_id: int,
    symbol_matches: list[SymbolMatch],
) -> tuple[UUID, int]:
    """Idempotently upsert an article across all three unique keys and sync `article_companies`."""
    lookup_query = """
        SELECT id
        FROM news_articles
        WHERE canonical_url = %s
           OR url = %s
           OR (source = %s AND external_id = %s)
        ORDER BY created_at ASC
        LIMIT 1
    """
    update_query = """
        UPDATE news_articles
        SET title = %s,
            source = %s,
            published_at = %s,
            url = %s,
            canonical_url = %s,
            external_id = %s,
            summary = %s,
            content = %s,
            category = %s,
            scope = %s,
            sector_codes = %s,
            is_market_wrap = %s,
            event_types = %s,
            headline_polarity = %s,
            body_polarity = %s,
            polarity_score = %s,
            uncertainty_risk_score = %s,
            content_sha256 = %s,
            source_meta = %s,
            last_run_id = %s,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = %s
        RETURNING id
    """
    insert_query = """
        INSERT INTO news_articles (
            title,
            source,
            published_at,
            url,
            canonical_url,
            external_id,
            summary,
            content,
            category,
            scope,
            sector_codes,
            is_market_wrap,
            event_types,
            headline_polarity,
            body_polarity,
            polarity_score,
            uncertainty_risk_score,
            content_sha256,
            source_meta,
            last_run_id
        ) VALUES (
            %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s,
            %s, %s, %s, %s
        )
        RETURNING id
    """
    upsert_company_query = """
        INSERT INTO article_companies (
            article_id,
            symbol,
            match_method,
            matched_alias,
            confidence,
            in_headline,
            mention_count
        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (article_id, symbol) DO UPDATE SET
            match_method = EXCLUDED.match_method,
            matched_alias = EXCLUDED.matched_alias,
            confidence = EXCLUDED.confidence,
            in_headline = EXCLUDED.in_headline,
            mention_count = EXCLUDED.mention_count
    """

    article_values = (
        title,
        source,
        published_at,
        url,
        canonical_url,
        external_id,
        summary,
        content,
        category,
        scope,
        sector_codes,
        is_market_wrap,
        event_types,
        headline_polarity,
        body_polarity,
        polarity_score,
        uncertainty_risk_score,
        content_sha256,
        Jsonb(source_meta),
        run_id,
    )

    with conn.cursor() as cur:
        cur.execute(lookup_query, (canonical_url, url, source, external_id))
        existing = cur.fetchone()

        if existing is not None:
            existing_id = _extract_col(existing, "id", 0)
            cur.execute(update_query, (*article_values, existing_id))
            row = cur.fetchone()
        else:
            cur.execute(insert_query, article_values)
            row = cur.fetchone()

        if row is None:
            raise RuntimeError("Failed to upsert news_articles record")

        raw_id = _extract_col(row, "id", 0)
        article_id = raw_id if isinstance(raw_id, UUID) else UUID(str(raw_id))

        if symbol_matches:
            keep_symbols = [match.primary_symbol for match in symbol_matches]
            for match in symbol_matches:
                cur.execute(
                    upsert_company_query,
                    (
                        article_id,
                        match.primary_symbol,
                        match.match_method,
                        match.matched_alias,
                        round(match.confidence, 2),
                        match.in_headline,
                        match.mention_count,
                    ),
                )
            cur.execute(
                """
                DELETE FROM article_companies
                WHERE article_id = %s AND NOT (symbol = ANY(%s))
                """,
                (article_id, keep_symbols),
            )
        else:
            cur.execute(
                "DELETE FROM article_companies WHERE article_id = %s",
                (article_id,),
            )

    return article_id, len(symbol_matches)


def get_company_sentiment_stats(
    conn: psycopg.Connection,
    symbol: str,
    *,
    days: int = 30,
) -> dict[str, Any]:
    """Aggregate live sentiment and uncertainty metrics for a symbol over the trailing window."""
    if days < 1:
        raise ValueError("days must be greater than or equal to 1")

    cleaned = symbol.strip().upper()
    entry = get_company_by_symbol(cleaned)
    if entry is not None:
        resolved_symbol = entry.primary_symbol
        match_symbols = list(
            dict.fromkeys(
                [
                    entry.primary_symbol.upper(),
                    *(s.upper() for s in entry.symbols),
                    entry.base_symbol.upper(),
                ]
            )
        )
    else:
        resolved_symbol = cleaned
        match_symbols = [cleaned]

    query = """
        WITH matched_articles AS (
            SELECT DISTINCT
                a.id,
                a.polarity_score,
                a.uncertainty_risk_score
            FROM article_companies ac
            JOIN news_articles a ON a.id = ac.article_id
            WHERE UPPER(ac.symbol) = ANY(%s)
              AND a.is_market_wrap = FALSE
              AND a.published_at >= NOW() - (%s * INTERVAL '1 day')
        )
        SELECT
            COUNT(*) AS article_count,
            COUNT(*) FILTER (WHERE polarity_score >= 0.15) AS bullish_count,
            COUNT(*) FILTER (WHERE polarity_score <= -0.15) AS bearish_count,
            COUNT(*) FILTER (
                WHERE polarity_score IS NULL
                   OR (polarity_score > -0.15 AND polarity_score < 0.15)
            ) AS neutral_count,
            AVG(polarity_score)::double precision AS avg_polarity,
            AVG(uncertainty_risk_score)::double precision AS avg_uncertainty_risk
        FROM matched_articles
    """

    with conn.cursor() as cur:
        cur.execute(query, (match_symbols, days))
        row = cur.fetchone()

    if row is None:
        article_count = 0
        bullish_count = 0
        bearish_count = 0
        neutral_count = 0
        avg_polarity = None
        avg_uncertainty = None
    else:
        article_count = int(_extract_col(row, "article_count", 0) or 0)
        bullish_count = int(_extract_col(row, "bullish_count", 1) or 0)
        bearish_count = int(_extract_col(row, "bearish_count", 2) or 0)
        neutral_count = int(_extract_col(row, "neutral_count", 3) or 0)
        avg_polarity = _extract_col(row, "avg_polarity", 4)
        avg_uncertainty = _extract_col(row, "avg_uncertainty_risk", 5)

    if article_count > 0:
        bullish_pct = round(bullish_count * 100.0 / article_count, 1)
        bearish_pct = round(bearish_count * 100.0 / article_count, 1)
        neutral_pct = round(neutral_count * 100.0 / article_count, 1)
    else:
        bullish_pct = 0.0
        bearish_pct = 0.0
        neutral_pct = 0.0

    overall_score = round(float(avg_polarity), 4) if avg_polarity is not None else 0.0
    if overall_score == 0.0:
        overall_score = 0.0
    avg_uncertainty_risk = (
        round(float(avg_uncertainty), 4) if avg_uncertainty is not None else 0.0
    )

    if overall_score >= 0.15:
        sentiment_label = "bullish"
    elif overall_score <= -0.15:
        sentiment_label = "bearish"
    else:
        sentiment_label = "neutral"

    return {
        "symbol": resolved_symbol,
        "window_days": days,
        "article_count": article_count,
        "bullish_count": bullish_count,
        "bearish_count": bearish_count,
        "neutral_count": neutral_count,
        "bullish_pct": bullish_pct,
        "bearish_pct": bearish_pct,
        "neutral_pct": neutral_pct,
        "overall_score": overall_score,
        "avg_uncertainty_risk": avg_uncertainty_risk,
        "sentiment_label": sentiment_label,
    }


def _row_to_bookmark(row: dict[str, Any], article: Article) -> NewsBookmark:
    """Map a news_bookmarks database row and joined Article to NewsBookmark."""
    return NewsBookmark(
        id=int(row["bookmark_id"]),
        article_id=row["article_id"],
        tag=row["tag"],
        note=row["note"],
        created_at=row["bookmark_created_at"],
        updated_at=row["bookmark_updated_at"],
        article=article,
    )


def create_bookmark(
    conn: psycopg.Connection,
    *,
    user_id: str,
    article_id: UUID,
    tag: str = "Research",
    note: str = "",
) -> NewsBookmark:
    """Create a bookmark for a user on an existing article."""
    article = get_article_by_id(conn, article_id)
    if article is None:
        raise ArticleNotFoundError(f"Article not found: {article_id}")

    query = """
        INSERT INTO news_bookmarks (user_id, article_id, tag, note)
        VALUES (%s, %s, %s, %s)
        RETURNING
            id AS bookmark_id,
            article_id,
            tag,
            note,
            created_at AS bookmark_created_at,
            updated_at AS bookmark_updated_at
    """
    try:
        with conn.cursor() as cur:
            cur.execute(query, (user_id, article_id, tag, note))
            row = cur.fetchone()
        conn.commit()
    except psycopg.errors.UniqueViolation as exc:
        conn.rollback()
        raise AlreadyBookmarkedError("Article is already bookmarked.") from exc
    except psycopg.errors.ForeignKeyViolation as exc:
        conn.rollback()
        raise ArticleNotFoundError(f"Article not found: {article_id}") from exc

    if row is None:
        raise RuntimeError("Failed to create news_bookmarks record")

    return _row_to_bookmark(row, article)


def list_bookmarks(
    conn: psycopg.Connection,
    *,
    user_id: str,
    tag: Optional[str] = None,
) -> list[NewsBookmark]:
    """List a user's saved bookmarks ordered by updated_at DESC, joined with articles."""
    where_clauses = ["b.user_id = %s"]
    params: list[Any] = [user_id]
    if tag is not None:
        where_clauses.append("b.tag = %s")
        params.append(tag)

    where_sql = " AND ".join(where_clauses)
    query = f"""
        SELECT
            b.id AS bookmark_id,
            b.article_id,
            b.tag,
            b.note,
            b.created_at AS bookmark_created_at,
            b.updated_at AS bookmark_updated_at,
            a.id,
            a.title,
            a.source,
            a.published_at,
            a.url,
            a.summary,
            a.category
        FROM news_bookmarks b
        JOIN news_articles a ON a.id = b.article_id
        WHERE {where_sql}
        ORDER BY b.updated_at DESC, b.id DESC
    """
    with conn.cursor() as cur:
        cur.execute(query, params)
        rows = cur.fetchall()

    article_ids = [row["id"] for row in rows]
    symbols_by_id = _fetch_symbols_by_article_ids(conn, article_ids)
    return [
        _row_to_bookmark(row, _row_to_article(row, symbols_by_id.get(row["id"], [])))
        for row in rows
    ]


def update_bookmark(
    conn: psycopg.Connection,
    *,
    user_id: str,
    bookmark_id: int,
    tag: Optional[str] = None,
    note: Optional[str] = None,
) -> Optional[NewsBookmark]:
    """Update a bookmark's tag and/or note while enforcing user ownership."""
    set_clauses: list[str] = []
    params: list[Any] = []

    if tag is not None:
        set_clauses.append("tag = %s")
        params.append(tag)
    if note is not None:
        set_clauses.append("note = %s")
        params.append(note)

    if not set_clauses:
        raise ValueError("At least one of 'tag' or 'note' must be provided.")

    set_clauses.append("updated_at = NOW()")
    set_sql = ", ".join(set_clauses)

    query = f"""
        UPDATE news_bookmarks
        SET {set_sql}
        WHERE id = %s AND user_id = %s
        RETURNING
            id AS bookmark_id,
            article_id,
            tag,
            note,
            created_at AS bookmark_created_at,
            updated_at AS bookmark_updated_at
    """
    with conn.cursor() as cur:
        cur.execute(query, [*params, bookmark_id, user_id])
        row = cur.fetchone()

    if row is None:
        return None

    conn.commit()
    article = get_article_by_id(conn, row["article_id"])
    if article is None:
        return None

    return _row_to_bookmark(row, article)


def delete_bookmark(
    conn: psycopg.Connection,
    *,
    user_id: str,
    bookmark_id: int,
) -> bool:
    """Delete a bookmark owned by the given user, returning True if deleted."""
    query = """
        DELETE FROM news_bookmarks
        WHERE id = %s AND user_id = %s
        RETURNING id
    """
    with conn.cursor() as cur:
        cur.execute(query, (bookmark_id, user_id))
        row = cur.fetchone()

    if row is None:
        return False

    conn.commit()
    return True
