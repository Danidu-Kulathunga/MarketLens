from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import time
from typing import Any, Callable, Literal

import httpx

from app.config import Settings, get_settings
from app.exceptions import ProviderError, ProviderSchemaError
from app.providers.base import MarketDataProvider, request_with_retry
from app.providers.normalizer import normalize_symbol
from app.schemas.canonical import (
    CanonicalInstrument,
    CanonicalPriceBar,
    CanonicalQuote,
    ProviderHealthSnapshot,
)


def _to_decimal(value: Any, *, field: str, provider: str, required: bool = False) -> Decimal | None:
    if value is None or value == "":
        if required:
            raise ProviderSchemaError(f"Missing required decimal field '{field}'", provider=provider)
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ProviderSchemaError(f"Invalid decimal for '{field}': {value!r}", provider=provider) from exc


def _to_int(value: Any, default: int = 0) -> int:
    if value is None or value == "":
        return default
    try:
        return max(0, int(float(value)))
    except (TypeError, ValueError):
        return default


def _parse_cse_timestamp(raw: Any) -> datetime:
    """Parse epoch milliseconds/seconds or ISO string into UTC datetime."""
    if isinstance(raw, (int, float)):
        ts = raw / 1000.0 if raw > 1e12 else float(raw)
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    if isinstance(raw, str) and raw.strip():
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc)
        except ValueError:
            pass
    return datetime.now(timezone.utc)


class CsePortalProvider(MarketDataProvider):
    """Primary silent adapter for Colombo Stock Exchange public API (https://www.cse.lk/api)."""

    code: str = "cse_primary"
    role: Literal["Universal", "Silent Primary", "Backup"] = "Silent Primary"

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        client: httpx.Client | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._settings = settings or get_settings()
        self._base_url = self._settings.cse_base_url.rstrip("/")
        self._sleep_fn = sleep_fn
        self._owns_client = client is None
        self._client = client or httpx.Client(
            timeout=self._settings.provider_timeout_seconds,
            headers={"Accept": "application/json", "User-Agent": "MarketLens/1.0"},
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _post_json(self, endpoint: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self._base_url}/{endpoint.lstrip('/')}"
        response = request_with_retry(
            self._client,
            "POST",
            url,
            provider=self.code,
            max_retries=self._settings.provider_max_retries,
            backoff_base=self._settings.provider_backoff_base_seconds,
            sleep_fn=self._sleep_fn,
            data=data or {},
        )
        try:
            payload = response.json()
        except ValueError as exc:
            raise ProviderSchemaError(
                f"Invalid JSON from CSE endpoint '{endpoint}'",
                provider=self.code,
                status_code=response.status_code,
            ) from exc

        if not isinstance(payload, dict):
            raise ProviderSchemaError(
                f"Expected JSON object from '{endpoint}', got {type(payload).__name__}",
                provider=self.code,
                status_code=response.status_code,
            )
        return payload

    def get_market_status(self) -> dict[str, Any]:
        """Return CSE market open/close status (used by EOD scheduler to skip holidays)."""
        return self._post_json("marketStatus")

    def get_batch_quotes(self, symbols: list[str] | None = None) -> list[CanonicalQuote]:
        payload = self._post_json("tradeSummary")
        rows = payload.get("reqTradeSummery")
        if not isinstance(rows, list):
            raise ProviderSchemaError(
                "Missing 'reqTradeSummery' list in CSE tradeSummary response",
                provider=self.code,
            )

        wanted = {normalize_symbol(s, exchange_hint="CSE").symbol for s in symbols} if symbols else None
        now = datetime.now(timezone.utc)
        quotes: list[CanonicalQuote] = []

        for row in rows:
            raw_sym = row.get("symbol")
            if not raw_sym:
                continue
            norm = normalize_symbol(raw_sym, exchange_hint="CSE")
            if wanted is not None and norm.symbol not in wanted:
                continue

            price = _to_decimal(row.get("price"), field="price", provider=self.code, required=True)
            assert price is not None

            quotes.append(
                CanonicalQuote(
                    symbol=norm.symbol,
                    price=price,
                    open=_to_decimal(row.get("openingPrice"), field="openingPrice", provider=self.code),
                    high=_to_decimal(row.get("high"), field="high", provider=self.code),
                    low=_to_decimal(row.get("low"), field="low", provider=self.code),
                    previous_close=_to_decimal(row.get("previousClose"), field="previousClose", provider=self.code),
                    change=_to_decimal(row.get("change"), field="change", provider=self.code),
                    change_percent=_to_decimal(row.get("percentageChange"), field="percentageChange", provider=self.code),
                    volume=_to_int(row.get("sharevolume")),
                    turnover=_to_decimal(row.get("turnover"), field="turnover", provider=self.code),
                    currency="LKR",
                    exchange="CSE",
                    source="cse",
                    provider_code=self.code,
                    timestamp=now,
                )
            )
        return quotes

    def get_quote(self, symbol: str) -> CanonicalQuote:
        norm = normalize_symbol(symbol, exchange_hint="CSE")
        payload = self._post_json("companyInfoSummery", data={"symbol": norm.symbol})
        info = payload.get("reqSymbolInfo")
        if not isinstance(info, dict) or not info:
            raise ProviderSchemaError(
                f"Missing 'reqSymbolInfo' for symbol '{norm.symbol}'",
                provider=self.code,
            )

        price = _to_decimal(
            info.get("lastTradedPrice") if info.get("lastTradedPrice") is not None else info.get("closingPrice"),
            field="lastTradedPrice",
            provider=self.code,
            required=True,
        )
        assert price is not None

        return CanonicalQuote(
            symbol=norm.symbol,
            price=price,
            open=_to_decimal(info.get("openingPrice"), field="openingPrice", provider=self.code),
            high=_to_decimal(info.get("hiTrade"), field="hiTrade", provider=self.code),
            low=_to_decimal(info.get("lowTrade"), field="lowTrade", provider=self.code),
            previous_close=_to_decimal(info.get("previousClose"), field="previousClose", provider=self.code),
            change=_to_decimal(info.get("change"), field="change", provider=self.code),
            change_percent=_to_decimal(info.get("changePercentage"), field="changePercentage", provider=self.code),
            volume=_to_int(info.get("tdyShareVolume")),
            turnover=_to_decimal(info.get("tdyTurnover"), field="tdyTurnover", provider=self.code),
            currency="LKR",
            exchange="CSE",
            source="cse",
            provider_code=self.code,
            timestamp=_parse_cse_timestamp(info.get("lastTradedTime")),
        )

    def get_historical_bars(
        self,
        symbol: str,
        *,
        start: date | None = None,
        end: date | None = None,
        interval: str = "1d",
    ) -> list[CanonicalPriceBar]:
        norm = normalize_symbol(symbol, exchange_hint="CSE")
        payload = self._post_json("chartData", data={"symbol": norm.symbol, "chartId": "1", "period": "5"})
        points = payload.get("chartData")
        if not isinstance(points, list):
            raise ProviderSchemaError(
                f"Missing 'chartData' list for symbol '{norm.symbol}'",
                provider=self.code,
            )

        bars: list[CanonicalPriceBar] = []
        for point in points:
            close_price = _to_decimal(point.get("p"), field="p", provider=self.code, required=True)
            assert close_price is not None
            ts = _parse_cse_timestamp(point.get("t"))

            if start and ts.date() < start:
                continue
            if end and ts.date() > end:
                continue

            bars.append(
                CanonicalPriceBar(
                    symbol=norm.symbol,
                    timestamp=ts,
                    interval="1d",
                    source="cse",
                    open=_to_decimal(point.get("o"), field="o", provider=self.code) or close_price,
                    high=_to_decimal(point.get("h"), field="h", provider=self.code) or close_price,
                    low=_to_decimal(point.get("l"), field="l", provider=self.code) or close_price,
                    close=close_price,
                    volume=_to_int(point.get("q")),
                )
            )
        return bars

    def search_symbols(self, query: str) -> list[CanonicalInstrument]:
        q = query.strip().upper()
        if not q:
            return []

        payload = self._post_json("tradeSummary")
        rows = payload.get("reqTradeSummery")
        if not isinstance(rows, list):
            raise ProviderSchemaError(
                "Missing 'reqTradeSummery' list in CSE tradeSummary response",
                provider=self.code,
            )

        results: list[CanonicalInstrument] = []
        for row in rows:
            raw_sym = str(row.get("symbol") or "").strip()
            name = str(row.get("name") or raw_sym).strip()
            if not raw_sym:
                continue
            if q in raw_sym.upper() or q in name.upper():
                norm = normalize_symbol(raw_sym, exchange_hint="CSE")
                results.append(
                    CanonicalInstrument(
                        symbol=norm.symbol,
                        ticker=norm.ticker,
                        name=name,
                        asset_class="EQUITY",
                        exchange="CSE",
                        currency="LKR",
                    )
                )
        return results

    def health_check(self) -> ProviderHealthSnapshot:
        started = time.perf_counter()
        now = datetime.now(timezone.utc)
        try:
            status_payload = self.get_market_status()
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            market_state = status_payload.get("status", "OK")
            return ProviderHealthSnapshot(
                provider_code=self.code,
                role=self.role,
                status="Healthy",
                latency_ms=latency_ms,
                consecutive_failures=0,
                has_alert=False,
                message=f"CSE API reachable (market status: {market_state})",
                checked_at=now,
            )
        except ProviderError as exc:
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            return ProviderHealthSnapshot(
                provider_code=self.code,
                role=self.role,
                status="Down",
                latency_ms=latency_ms,
                consecutive_failures=1,
                has_alert=True,
                message=str(exc),
                checked_at=now,
            )