from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.repositories.instrument_repo import InstrumentRepository
from app.repositories.price_repo import HistoricalPriceRepository
from app.schemas.api import (
    ApiResponse,
    MarketOverviewData,
    QuoteData,
    SearchResultsData,
    StockDetailData,
)
from app.services.market_service import MarketService

router = APIRouter(prefix="/api/v1/market", tags=["Market Exploration"])


def get_market_service(db: Session = Depends(get_db)) -> MarketService:
    """FastAPI dependency that wires Repositories -> MarketService per request."""
    return MarketService(
        instrument_repo=InstrumentRepository(db),
        price_repo=HistoricalPriceRepository(db),
    )


@router.get(
    "/overview",
    response_model=ApiResponse[MarketOverviewData],
    summary="Get market overview snapshot",
)
def get_market_overview(
    movers_limit: int = Query(default=5, ge=1, le=20, description="Max top movers to return"),
    service: MarketService = Depends(get_market_service),
) -> ApiResponse[MarketOverviewData]:
    """Return market summary: active instrument count, indices, top movers, and last_updated."""
    return ApiResponse(data=service.get_market_overview(movers_limit=movers_limit))


@router.get(
    "/search",
    response_model=ApiResponse[SearchResultsData],
    summary="Search market instruments",
)
def search_instruments(
    q: str = Query(..., min_length=1, max_length=64, description="Symbol, ticker, or company name"),
    limit: int = Query(default=10, ge=1, le=50, description="Page size (1-50)"),
    offset: int = Query(default=0, ge=0, description="Pagination offset"),
    service: MarketService = Depends(get_market_service),
) -> ApiResponse[SearchResultsData]:
    """Case-insensitive, paginated instrument search (debounce-friendly for frontend)."""
    return ApiResponse(data=service.search_instruments(q, limit=limit, offset=offset))


@router.get(
    "/stocks/{symbol}",
    response_model=ApiResponse[StockDetailData],
    summary="Get instrument profile and latest quote",
)
def get_stock_detail(
    symbol: str,
    service: MarketService = Depends(get_market_service),
) -> ApiResponse[StockDetailData]:
    """Return full instrument profile + latest daily quote for a normalized symbol."""
    return ApiResponse(data=service.get_stock_detail(symbol))


@router.get(
    "/stocks/{symbol}/quote",
    response_model=ApiResponse[QuoteData],
    summary="Get latest quote for an instrument",
)
def get_stock_quote(
    symbol: str,
    service: MarketService = Depends(get_market_service),
) -> ApiResponse[QuoteData]:
    """Return latest price, change, % change, volume, and timestamp for a symbol."""
    return ApiResponse(data=service.get_quote(symbol))