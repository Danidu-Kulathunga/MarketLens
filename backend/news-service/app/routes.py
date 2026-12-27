"""
MarketLens - News & Intelligence Service API v1 Routes
Owner: Member 3 (Financial News & Market Intelligence)
Contract: docs/api/NEWS_API_CONTRACT_V1.md
"""
from datetime import datetime, timezone
import math
import re
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import JSONResponse
import psycopg

from app.auth import get_current_user_id
from app.db import get_db
from app.intelligence.context_selector import get_stock_news_context
from app.repository import (
    AlreadyBookmarkedError,
    ArticleNotFoundError,
    create_bookmark,
    delete_bookmark,
    get_article_by_id,
    list_articles,
    list_bookmarks,
    update_bookmark,
)
from app.schemas import (
    ApiResponse,
    Article,
    BookmarkCreateRequest,
    BookmarkDeleteResult,
    BookmarkTag,
    BookmarkUpdateRequest,
    ErrorDetail,
    NewsBookmark,
    PaginatedArticles,
    Pagination,
    StockNewsContext,
)

news_router = APIRouter(prefix="/api/v1/news", tags=["news"])

CSE_SYMBOL_PATTERN = re.compile(r"^[A-Z0-9]{1,12}\.[A-Z][0-9]{4}$")

LATEST_ALLOWED_PARAMS: set[str] = {"source", "category", "page", "pageSize"}
SEARCH_ALLOWED_PARAMS: set[str] = {
    "keyword",
    "symbol",
    "source",
    "category",
    "from",
    "to",
    "sortBy",
    "sortOrder",
    "page",
    "pageSize",
}
COMPANY_NEWS_ALLOWED_PARAMS: set[str] = {
    "source",
    "category",
    "from",
    "to",
    "sortBy",
    "sortOrder",
    "page",
    "pageSize",
}
COMPANY_CONTEXT_ALLOWED_PARAMS: set[str] = {"days"}
BOOKMARKS_LIST_ALLOWED_PARAMS: set[str] = {"tag"}


def error_response(status_code: int, code: str, message: str) -> JSONResponse:
    """Build a standardized JSON error response matching the v1 envelope."""
    payload = ApiResponse[None](
        success=False,
        data=None,
        error=ErrorDetail(code=code, message=message),
    ).model_dump(by_alias=True)
    return JSONResponse(status_code=status_code, content=payload)


def _reject_unsupported_params(
    request: Request,
    allowed: set[str],
) -> Optional[JSONResponse]:
    """Return a 400 VALIDATION_ERROR response if unsupported query parameters are present."""
    unsupported = sorted(set(request.query_params.keys()) - allowed)
    if unsupported:
        params_list = ", ".join(unsupported)
        return error_response(
            400,
            "VALIDATION_ERROR",
            f"Unsupported query parameter(s): {params_list}",
        )
    return None


def _validate_symbol(symbol: str) -> Optional[str]:
    """Normalize and validate a CSE stock symbol (e.g. COMB.N0000)."""
    normalized = symbol.strip().upper()
    if CSE_SYMBOL_PATTERN.fullmatch(normalized):
        return normalized
    return None


def _normalize_utc(value: Optional[datetime]) -> Optional[datetime]:
    """Normalize a datetime to timezone-aware UTC, treating naive values as UTC."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _validate_date_range(
    published_from: Optional[datetime],
    published_to: Optional[datetime],
) -> Optional[JSONResponse]:
    """Validate that 'from' is earlier than or equal to 'to' in UTC."""
    from_utc = _normalize_utc(published_from)
    to_utc = _normalize_utc(published_to)
    if from_utc is not None and to_utc is not None and from_utc > to_utc:
        return error_response(
            400,
            "VALIDATION_ERROR",
            "Parameter 'from' must be earlier than or equal to 'to'.",
        )
    return None


def _build_paginated_response(
    items: list[Article],
    page: int,
    page_size: int,
    total_items: int,
) -> ApiResponse[PaginatedArticles]:
    """Wrap paginated articles and metadata in the v1 ApiResponse envelope."""
    total_pages = math.ceil(total_items / page_size) if total_items > 0 else 0
    return ApiResponse[PaginatedArticles](
        success=True,
        data=PaginatedArticles(
            items=items,
            pagination=Pagination(
                page=page,
                page_size=page_size,
                total_items=total_items,
                total_pages=total_pages,
            ),
        ),
        error=None,
    )


@news_router.get("/latest", response_model=ApiResponse[PaginatedArticles])
def get_latest_news(
    request: Request,
    source: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100, alias="pageSize"),
    conn: psycopg.Connection = Depends(get_db),
) -> ApiResponse[PaginatedArticles] | JSONResponse:
    """Retrieve the latest published articles ordered by publishedAt desc, id desc."""
    unsupported_err = _reject_unsupported_params(request, LATEST_ALLOWED_PARAMS)
    if unsupported_err is not None:
        return unsupported_err

    items, total_items = list_articles(
        conn,
        source=source,
        category=category,
        sort_by="publishedAt",
        sort_order="desc",
        page=page,
        page_size=page_size,
    )
    return _build_paginated_response(items, page, page_size, total_items)


@news_router.get("/search", response_model=ApiResponse[PaginatedArticles])
def search_news(
    request: Request,
    keyword: Optional[str] = Query(default=None),
    symbol: Optional[str] = Query(default=None),
    source: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    published_from: Optional[datetime] = Query(default=None, alias="from"),
    published_to: Optional[datetime] = Query(default=None, alias="to"),
    sort_by: Literal["publishedAt", "title"] = Query(
        default="publishedAt",
        alias="sortBy",
    ),
    sort_order: Literal["asc", "desc"] = Query(
        default="desc",
        alias="sortOrder",
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100, alias="pageSize"),
    conn: psycopg.Connection = Depends(get_db),
) -> ApiResponse[PaginatedArticles] | JSONResponse:
    """Search canonical news articles using filters, sorting, and pagination."""
    unsupported_err = _reject_unsupported_params(request, SEARCH_ALLOWED_PARAMS)
    if unsupported_err is not None:
        return unsupported_err

    normalized_symbol: Optional[str] = None
    if symbol is not None:
        normalized_symbol = _validate_symbol(symbol)
        if normalized_symbol is None:
            return error_response(
                400,
                "INVALID_SYMBOL",
                f"Invalid or unsupported company symbol: {symbol}",
            )

    date_err = _validate_date_range(published_from, published_to)
    if date_err is not None:
        return date_err

    items, total_items = list_articles(
        conn,
        keyword=keyword,
        symbol=normalized_symbol,
        source=source,
        category=category,
        published_from=_normalize_utc(published_from),
        published_to=_normalize_utc(published_to),
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    return _build_paginated_response(items, page, page_size, total_items)


@news_router.get("/companies/{symbol}", response_model=ApiResponse[PaginatedArticles])
def get_company_news(
    symbol: str,
    request: Request,
    source: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    published_from: Optional[datetime] = Query(default=None, alias="from"),
    published_to: Optional[datetime] = Query(default=None, alias="to"),
    sort_by: Literal["publishedAt", "title"] = Query(
        default="publishedAt",
        alias="sortBy",
    ),
    sort_order: Literal["asc", "desc"] = Query(
        default="desc",
        alias="sortOrder",
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100, alias="pageSize"),
    conn: psycopg.Connection = Depends(get_db),
) -> ApiResponse[PaginatedArticles] | JSONResponse:
    """Retrieve canonical news articles associated with a specific CSE company symbol."""
    unsupported_err = _reject_unsupported_params(request, COMPANY_NEWS_ALLOWED_PARAMS)
    if unsupported_err is not None:
        return unsupported_err

    normalized_symbol = _validate_symbol(symbol)
    if normalized_symbol is None:
        return error_response(
            400,
            "INVALID_SYMBOL",
            f"Invalid or unsupported company symbol: {symbol}",
        )

    date_err = _validate_date_range(published_from, published_to)
    if date_err is not None:
        return date_err

    items, total_items = list_articles(
        conn,
        symbol=normalized_symbol,
        source=source,
        category=category,
        published_from=_normalize_utc(published_from),
        published_to=_normalize_utc(published_to),
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    return _build_paginated_response(items, page, page_size, total_items)


@news_router.get("/companies/{symbol}/context", response_model=ApiResponse[StockNewsContext])
def get_company_news_context(
    symbol: str,
    request: Request,
    days: int = Query(default=14, ge=1, le=30),
    conn: psycopg.Connection = Depends(get_db),
) -> ApiResponse[StockNewsContext] | JSONResponse:
    """Retrieve deterministic 4-tier news intelligence context for a CSE company symbol."""
    unsupported_err = _reject_unsupported_params(request, COMPANY_CONTEXT_ALLOWED_PARAMS)
    if unsupported_err is not None:
        return unsupported_err

    normalized_symbol = _validate_symbol(symbol)
    if normalized_symbol is None:
        return error_response(
            400,
            "INVALID_SYMBOL",
            f"Invalid or unsupported company symbol: {symbol}",
        )

    context = get_stock_news_context(conn, normalized_symbol, days=days)
    if context is None:
        return error_response(
            404,
            "NOT_FOUND",
            f"Company symbol not found: {normalized_symbol}",
        )

    return ApiResponse[StockNewsContext](
        success=True,
        data=context,
        error=None,
    )


@news_router.post(
    "/bookmarks",
    status_code=201,
    response_model=ApiResponse[NewsBookmark],
)
def create_news_bookmark(
    payload: BookmarkCreateRequest,
    request: Request,
    user_id: str = Depends(get_current_user_id),
    conn: psycopg.Connection = Depends(get_db),
) -> ApiResponse[NewsBookmark] | JSONResponse:
    """Save an article to the current user's bookmarks with optional tag and research note."""
    unsupported_err = _reject_unsupported_params(request, set())
    if unsupported_err is not None:
        return unsupported_err

    try:
        bookmark = create_bookmark(
            conn,
            user_id=user_id,
            article_id=payload.article_id,
            tag=payload.tag,
            note=payload.note,
        )
    except ArticleNotFoundError:
        return error_response(
            404,
            "ARTICLE_NOT_FOUND",
            "The requested article was not found.",
        )
    except AlreadyBookmarkedError:
        return error_response(
            409,
            "ALREADY_BOOKMARKED",
            "This article is already saved in your bookmarks.",
        )

    return ApiResponse[NewsBookmark](
        success=True,
        data=bookmark,
        error=None,
    )


@news_router.get("/bookmarks", response_model=ApiResponse[list[NewsBookmark]])
def list_news_bookmarks(
    request: Request,
    tag: Optional[BookmarkTag] = Query(default=None),
    user_id: str = Depends(get_current_user_id),
    conn: psycopg.Connection = Depends(get_db),
) -> ApiResponse[list[NewsBookmark]] | JSONResponse:
    """Retrieve the current user's saved article bookmarks ordered by updatedAt desc."""
    unsupported_err = _reject_unsupported_params(request, BOOKMARKS_LIST_ALLOWED_PARAMS)
    if unsupported_err is not None:
        return unsupported_err

    bookmarks = list_bookmarks(conn, user_id=user_id, tag=tag)
    return ApiResponse[list[NewsBookmark]](
        success=True,
        data=bookmarks,
        error=None,
    )


@news_router.patch(
    "/bookmarks/{bookmark_id}",
    response_model=ApiResponse[NewsBookmark],
)
def update_news_bookmark(
    payload: BookmarkUpdateRequest,
    request: Request,
    bookmark_id: int = Path(ge=1),
    user_id: str = Depends(get_current_user_id),
    conn: psycopg.Connection = Depends(get_db),
) -> ApiResponse[NewsBookmark] | JSONResponse:
    """Update the tag and/or research note on a bookmark owned by the current user."""
    unsupported_err = _reject_unsupported_params(request, set())
    if unsupported_err is not None:
        return unsupported_err

    bookmark = update_bookmark(
        conn,
        user_id=user_id,
        bookmark_id=bookmark_id,
        tag=payload.tag,
        note=payload.note,
    )
    if bookmark is None:
        return error_response(
            404,
            "BOOKMARK_NOT_FOUND",
            "The requested bookmark was not found.",
        )

    return ApiResponse[NewsBookmark](
        success=True,
        data=bookmark,
        error=None,
    )


@news_router.delete(
    "/bookmarks/{bookmark_id}",
    response_model=ApiResponse[BookmarkDeleteResult],
)
def delete_news_bookmark(
    request: Request,
    bookmark_id: int = Path(ge=1),
    user_id: str = Depends(get_current_user_id),
    conn: psycopg.Connection = Depends(get_db),
) -> ApiResponse[BookmarkDeleteResult] | JSONResponse:
    """Remove a bookmark owned by the current user."""
    unsupported_err = _reject_unsupported_params(request, set())
    if unsupported_err is not None:
        return unsupported_err

    deleted = delete_bookmark(conn, user_id=user_id, bookmark_id=bookmark_id)
    if not deleted:
        return error_response(
            404,
            "BOOKMARK_NOT_FOUND",
            "The requested bookmark was not found.",
        )

    return ApiResponse[BookmarkDeleteResult](
        success=True,
        data=BookmarkDeleteResult(deleted=True, id=bookmark_id),
        error=None,
    )


@news_router.get("/{article_id}", response_model=ApiResponse[Article])
def get_article(
    article_id: UUID,
    request: Request,
    conn: psycopg.Connection = Depends(get_db),
) -> ApiResponse[Article] | JSONResponse:
    """Retrieve a single canonical news article by its UUID."""
    unsupported_err = _reject_unsupported_params(request, set())
    if unsupported_err is not None:
        return unsupported_err

    article = get_article_by_id(conn, article_id)
    if article is None:
        return error_response(
            404,
            "NOT_FOUND",
            "The requested article was not found.",
        )

    return ApiResponse[Article](
        success=True,
        data=article,
        error=None,
    )
