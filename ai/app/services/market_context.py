import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

import httpx

from app.core.errors import AppError

CASHTAG_PATTERN = re.compile(r"\$([A-Za-z]{1,5}(?:\.[A-Za-z])?)\b")
UPPER_TOKEN_PATTERN = re.compile(r"\b([A-Z]{2,5})\b")
WORD_PATTERN = re.compile(r"\b([A-Za-z]{2,5})\b")

KNOWN_SYMBOLS = {
    "AAPL", "MSFT", "NVDA", "GOOGL", "GOOG", "AMZN", "META", "TSLA",
    "SPY", "QQQ", "JPM", "NFLX", "AMD", "INTC", "ORCL", "IBM", "V",
}

NON_SYMBOL_WORDS = {
    "AI", "API", "USD", "LKR", "EUR", "GBP", "THE", "AND", "FOR", "HOW", "WHAT",
    "WHY", "WHO", "ARE", "CAN", "YOU", "HAS", "WAS", "ITS", "NOT", "BUT", "ALL",
    "ANY", "NEW", "NOW", "OUR", "OUT", "GET", "SET", "TOP", "LOW", "HIGH", "BUY",
    "SELL", "HOLD", "RSI", "SMA", "EMA", "MACD", "ETF", "IPO", "EPS", "GDP",
    "FED", "SEC", "CEO", "CFO", "YTD", "QOQ", "YOY", "OHLC", "OHLCV", "PRICE",
    "STOCK", "TREND", "DATA", "NEWS", "TODAY", "WEEK", "MONTH", "YEAR", "ABOUT",
    "SHOW", "TELL", "GIVE", "CHECK", "LAST", "NEXT", "PAST", "DAYS", "FROM",
}


@dataclass(frozen=True)
class MarketContextBundle:
    """Grounded market facts, deterministic calculations, and provenance sources."""

    symbol: str
    actual_data: dict[str, Any]
    calculated_values: dict[str, Any]
    context_sources: list[dict[str, Any]]


def extract_symbol(question: str) -> Optional[str]:
    """Detect a stock ticker symbol from an analyst question."""
    cashtag = CASHTAG_PATTERN.search(question)
    if cashtag:
        return cashtag.group(1).upper()

    for match in UPPER_TOKEN_PATTERN.findall(question):
        if match not in NON_SYMBOL_WORDS:
            return match

    for word in WORD_PATTERN.findall(question):
        upper = word.upper()
        if upper in KNOWN_SYMBOLS:
            return upper

    return None


def _unwrap_data(payload: Any) -> Any:
    if isinstance(payload, dict) and "data" in payload and isinstance(payload["data"], (dict, list)):
        return payload["data"]
    return payload


def _summarize_candles(candles: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    valid = [c for c in candles if isinstance(c, dict) and "close" in c]
    if not valid:
        return None
    closes = [float(c["close"]) for c in valid]
    highs = [float(c.get("high", c["close"])) for c in valid]
    lows = [float(c.get("low", c["close"])) for c in valid]
    return {
        "candle_count": len(valid),
        "first_close": closes[0],
        "latest_close": closes[-1],
        "period_high": max(highs),
        "period_low": min(lows),
    }


def _compute_calculated_values(
    quote: dict[str, Any],
    indicators: Optional[dict[str, Any]],
    history_summary: Optional[dict[str, Any]],
) -> dict[str, Any]:
    calculated: dict[str, Any] = {}
    price = quote.get("price")
    change = quote.get("change")
    change_pct = quote.get("change_percent")
    high_24h = quote.get("high_24h")
    low_24h = quote.get("low_24h")

    if isinstance(price, (int, float)) and isinstance(change, (int, float)):
        prev_close = round(float(price) - float(change), 4)
        calculated["previous_close"] = prev_close
        if isinstance(change_pct, (int, float)):
            calculated["percentage_change"] = round(float(change_pct), 2)
        elif prev_close > 0:
            calculated["percentage_change"] = round((float(change) / prev_close) * 100, 2)

    if isinstance(high_24h, (int, float)) and isinstance(low_24h, (int, float)):
        calculated["intraday_range"] = round(float(high_24h) - float(low_24h), 4)
        if float(low_24h) > 0:
            calculated["intraday_range_pct"] = round(
                ((float(high_24h) - float(low_24h)) / float(low_24h)) * 100, 2
            )

    if indicators and isinstance(price, (int, float)):
        sma_50 = indicators.get("sma_50")
        sma_200 = indicators.get("sma_200")
        if isinstance(sma_50, (int, float)) and float(sma_50) > 0:
            calculated["price_vs_sma_50_pct"] = round(((float(price) - float(sma_50)) / float(sma_50)) * 100, 2)
        if isinstance(sma_200, (int, float)) and float(sma_200) > 0:
            calculated["price_vs_sma_200_pct"] = round(((float(price) - float(sma_200)) / float(sma_200)) * 100, 2)

    if history_summary:
        first_close = history_summary["first_close"]
        latest_close = history_summary["latest_close"]
        if first_close > 0:
            calculated["history_period_return_pct"] = round(((latest_close - first_close) / first_close) * 100, 2)

    return calculated


class MarketContextClient:
    """Context Retrieval v1 client calling Member 1's market-data-service."""

    def __init__(
        self,
        *,
        base_url: Optional[str] = None,
        timeout_seconds: float = 5.0,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self._base_url = (base_url or os.getenv("MARKET_SERVICE_URL", "http://market-service:8001")).rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._transport = transport

    def _get_json(
        self, client: httpx.Client, path: str, headers: dict[str, str]
    ) -> Optional[Any]:
        try:
            response = client.get(f"{self._base_url}{path}", headers=headers)
        except httpx.HTTPError:
            return None
        if response.status_code != 200:
            return None
        try:
            return _unwrap_data(response.json())
        except ValueError:
            return None

    def retrieve_context(
        self, question: str, *, authorization_header: Optional[str] = None
    ) -> MarketContextBundle:
        symbol = extract_symbol(question)
        if not symbol:
            raise AppError(
                code="AI_MISSING_CONTEXT",
                message=(
                    "Could not detect a stock symbol in your question. "
                    "Please specify a ticker (e.g., AAPL, MSFT, NVDA)."
                ),
                status_code=422,
            )

        headers: dict[str, str] = {}
        if authorization_header:
            headers["Authorization"] = authorization_header

        now_iso = datetime.now(timezone.utc).isoformat()
        with httpx.Client(timeout=self._timeout_seconds, transport=self._transport) as client:
            quote = self._get_json(client, f"/api/v1/market/quote/{symbol}", headers)
            if not isinstance(quote, dict) or "price" not in quote:
                raise AppError(
                    code="AI_MISSING_CONTEXT",
                    message=f"Required market quote context for '{symbol}' is currently unavailable.",
                    status_code=422,
                )

            indicators = self._get_json(client, f"/api/v1/market/indicators/{symbol}", headers)
            raw_history = self._get_json(client, f"/api/v1/market/history/{symbol}", headers)

        actual_data: dict[str, Any] = {"symbol": symbol, "quote": quote}
        sources: list[dict[str, Any]] = [
            {
                "service": "market-service",
                "type": "stock_quote",
                "symbol": symbol,
                "retrieved_at": now_iso,
            }
        ]

        indicators_dict = indicators if isinstance(indicators, dict) else None
        if indicators_dict:
            actual_data["indicators"] = indicators_dict
            sources.append(
                {
                    "service": "market-service",
                    "type": "technical_indicators",
                    "symbol": symbol,
                    "retrieved_at": now_iso,
                }
            )

        history_summary = _summarize_candles(raw_history) if isinstance(raw_history, list) else None
        if history_summary:
            actual_data["history_summary"] = history_summary
            sources.append(
                {
                    "service": "market-service",
                    "type": "historical_summary",
                    "symbol": symbol,
                    "retrieved_at": now_iso,
                }
            )

        calculated_values = _compute_calculated_values(quote, indicators_dict, history_summary)
        return MarketContextBundle(
            symbol=symbol,
            actual_data=actual_data,
            calculated_values=calculated_values,
            context_sources=sources,
        )