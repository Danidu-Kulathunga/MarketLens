from datetime import datetime
from decimal import Decimal

from app.exceptions import InvalidSymbolError
from app.models import HistoricalPrice, Instrument
from app.providers.normalizer import normalize_symbol
from app.repositories.instrument_repo import InstrumentRepository
from app.repositories.price_repo import HistoricalPriceRepository
from app.schemas.api import (
    InstrumentSummary,
    MarketIndexSnapshot,
    MarketOverviewData,
    QuoteData,
    SearchResultsData,
    StockDetailData,
)


def _to_instrument_summary(inst: Instrument) -> InstrumentSummary:
    """Map a SQLAlchemy Instrument row into a clean API DTO."""
    return InstrumentSummary(
        symbol=inst.symbol,
        ticker=inst.ticker,
        name=inst.name,
        asset_class=inst.asset_class,
        exchange=inst.exchange,
        currency=inst.currency,
        sector=inst.sector,
    )


def _bars_to_quote(inst: Instrument, bars: list[HistoricalPrice]) -> QuoteData | None:
    """
    Build a QuoteData DTO from the latest 1-2 daily bars (newest-first).
    Returns None if the instrument has no price history yet.
    """
    if not bars:
        return None

    latest = bars[0]
    prev_close = bars[1].close if len(bars) >= 2 else None
    change = (latest.close - prev_close) if prev_close is not None else None
    change_pct = (
        ((change / prev_close) * Decimal("100")).quantize(Decimal("0.01"))
        if change is not None and prev_close and prev_close != Decimal("0")
        else None
    )

    return QuoteData(
        symbol=inst.symbol,
        price=latest.close,
        open=latest.open,
        high=latest.high,
        low=latest.low,
        previous_close=prev_close,
        change=change,
        change_percent=change_pct,
        volume=latest.volume,
        turnover=latest.turnover,
        currency=inst.currency,
        exchange=inst.exchange,
        source=latest.source,
        timestamp=latest.timestamp,
    )


class MarketService:
    """
    Business-logic service for market exploration, search, quotes, and overview.
    Enforces Controller -> Service -> Repository layering.
    """

    def __init__(
        self,
        instrument_repo: InstrumentRepository,
        price_repo: HistoricalPriceRepository,
    ) -> None:
        self._instrument_repo = instrument_repo
        self._price_repo = price_repo

    def _resolve_instrument(self, raw_symbol: str) -> Instrument:
        """Normalize symbol and fetch active instrument, or raise InvalidSymbolError."""
        try:
            norm = normalize_symbol(raw_symbol)
            lookup_symbol = norm.symbol
        except ValueError as exc:
            raise InvalidSymbolError(raw_symbol, str(exc)) from exc

        inst = self._instrument_repo.get_by_symbol(lookup_symbol)
        if inst is None:
            raise InvalidSymbolError(raw_symbol)
        return inst

    # --- Public / Cross-Module Internal Methods ---

    def get_quote(self, symbol: str) -> QuoteData:
        """
        Return the latest quote for a symbol (also reusable by Module 2 Portfolio/Alerts).
        Raises InvalidSymbolError if the symbol is unknown or has no price data.
        """
        inst = self._resolve_instrument(symbol)
        bars = self._price_repo.get_history(inst.id, interval="1d", limit=2)
        quote = _bars_to_quote(inst, bars)
        if quote is None:
            raise InvalidSymbolError(
                symbol,
                f"No price data available yet for symbol '{inst.symbol}'.",
            )
        return quote

    def get_latest_price(self, symbol: str) -> Decimal:
        """Convenience internal price-lookup method for Module 2 (portfolio & alert evaluation)."""
        return self.get_quote(symbol).price

    def get_stock_detail(self, symbol: str) -> StockDetailData:
        """Return instrument profile + latest quote (quote may be None if newly listed)."""
        inst = self._resolve_instrument(symbol)
        bars = self._price_repo.get_history(inst.id, interval="1d", limit=2)
        return StockDetailData(
            instrument=_to_instrument_summary(inst),
            quote=_bars_to_quote(inst, bars),
        )

    def search_instruments(
        self,
        query: str,
        *,
        limit: int = 10,
        offset: int = 0,
    ) -> SearchResultsData:
        """Case-insensitive paginated search across symbol, ticker, and company name."""
        cleaned = query.strip()
        items, total = self._instrument_repo.search(cleaned, limit=limit, offset=offset)
        return SearchResultsData(
            query=cleaned,
            total=total,
            limit=limit,
            offset=offset,
            items=[_to_instrument_summary(inst) for inst in items],
        )

    def get_market_overview(self, *, movers_limit: int = 5) -> MarketOverviewData:
        """
        Build a market summary snapshot from stored PostgreSQL/TimescaleDB data:
        - total active instruments
        - index snapshots (ASPI, SPSL20 if present)
        - top movers sorted by absolute % change
        - latest timestamp across observed bars
        """
        active = self._instrument_repo.list_active()
        indices: list[MarketIndexSnapshot] = []
        equity_quotes: list[QuoteData] = []
        latest_ts: datetime | None = None

        for inst in active:
            bars = self._price_repo.get_history(inst.id, interval="1d", limit=2)
            quote = _bars_to_quote(inst, bars)
            if quote is None:
                continue

            if latest_ts is None or quote.timestamp > latest_ts:
                latest_ts = quote.timestamp

            if inst.asset_class.upper() == "INDEX":
                indices.append(
                    MarketIndexSnapshot(
                        symbol=inst.symbol,
                        name=inst.name,
                        value=quote.price,
                        change=quote.change,
                        change_percent=quote.change_percent,
                        timestamp=quote.timestamp,
                    )
                )
            else:
                equity_quotes.append(quote)

        # Sort equities by absolute % change descending so biggest gainers/losers appear first
        equity_quotes.sort(
            key=lambda q: abs(q.change_percent) if q.change_percent is not None else Decimal("0"),
            reverse=True,
        )

        return MarketOverviewData(
            market="CSE",
            total_active_instruments=len(active),
            indices=indices,
            top_movers=equity_quotes[:movers_limit],
            last_updated=latest_ts,
        )