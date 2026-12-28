from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import time
from typing import Any, Callable, Literal

import httpx

from app.config import Settings, get_settings
from app.exceptions import (
    ProviderError,
    ProviderRateLimitError,
    ProviderSchemaError,
    ProviderUnconfiguredError,
)
from app.providers.base import MarketDataProvider, request_with_retry
from app.providers.normalizer import normalize_symbol
from app.schemas.canonical import (
    CanonicalInstrument,
    CanonicalPriceBar,
    CanonicalQuote,
    ProviderHealthSnapshot,
)

# Maps MarketLens canonical intervals -> Twelve Data API interval names
_TWELVE_INTERVAL_MAP: dict[str, str] = {
    "1m": "1min",
    "5m": "5min",
    "15m": "15min",
    "1h": "1h",
    "1d": "1day",
    "1w": "1week",
    "1mo": "1month",
}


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


def _parse_twelvedata_datetime(raw: Any) -> datetime:
    """Parse Twelve Data timestamps ('2026-11-20' or '2026-11-20 15:30:00' or epoch) into UTC."""
    if isinstance(raw, (int, float)):
        return datetime.fromtimestamp(float(raw), tz=timezone.utc)
    if isinstance(raw, str) and raw.strip():
        text = raw.strip().replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(text)
            return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        except ValueError:
            pass
    return datetime.now(timezone.utc)


class TwelveDataProvider(MarketDataProvider):
    """Universal multi-market adapter for global securities via Twelve Data API."""

    code: str = "twelvedata"
    role: Literal["Universal", "Silent Primary", "Backup"] = "Universal"

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        client: httpx.Client | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._settings = settings or get_settings()
        self._base_url = self._settings.twelve_data_base_url.rstrip("/")
        self._sleep_fn = sleep_fn
        self._owns_client = client is None
        self._client = client or httpx.Client(
            timeout=self._settings.provider_timeout_seconds,
            headers={"Accept": "application/json", "User-Agent": "MarketLens/1.0"},
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _require_api_key(self) -> str:
        """Fail fast if TWELVE_DATA_API_KEY is not configured."""
        api_key = (self._settings.twelve_data_api_key or "").strip()
        if not api_key:
            raise ProviderUnconfiguredError(
                "TWELVE_DATA_API_KEY is not configured; global market requests are unavailable",
                provider=self.code,
            )
        return api_key

    def _get_json(self, endpoint: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Send an authenticated GET request and inspect Twelve Data's JSON error envelope."""
        api_key = self._require_api_key()
        url = f"{self._base_url}/{endpoint.lstrip('/')}"

        # Passing the key in the Authorization header keeps it out of URL query logs
        response = request_with_retry(
            self._client,
            "GET",
            url,
            provider=self.code,
            max_retries=self._settings.provider_max_retries,
            backoff_base=self._settings.provider_backoff_base_seconds,
            sleep_fn=self._sleep_fn,
            params=params or {},
            headers={"Authorization": f"apikey {api_key}"},
        )

        try:
            payload = response.json()
        except ValueError as exc:
            raise ProviderSchemaError(
                f"Invalid JSON from Twelve Data endpoint '{endpoint}'",
                provider=self.code,
                status_code=response.status_code,
            ) from exc

        if not isinstance(payload, dict):
            raise ProviderSchemaError(
                f"Expected JSON object from '{endpoint}', got {type(payload).__name__}",
                provider=self.code,
                status_code=response.status_code,
            )

        # Twelve Data often returns HTTP 200 with {"status": "error", "code": 429, "message": "..."}
        if payload.get("status") == "error":
            err_code = payload.get("code")
            err_msg = str(payload.get("message") or "Twelve Data API error")
            if err_code == 429:
                raise ProviderRateLimitError(err_msg, provider=self.code, status_code=429)
            raise ProviderError(
                err_msg,
                provider=self.code,
                retryable=False,
                status_code=int(err_code) if isinstance(err_code, int) else None,
            )

        return payload

    def get_quote(self, symbol: str) -> CanonicalQuote:
        norm = normalize_symbol(symbol)
        payload = self._get_json("quote", params={"symbol": norm.symbol})

        price = _to_decimal(payload.get("close"), field="close", provider=self.code, required=True)
        assert price is not None

        ts_raw = payload.get("timestamp") or payload.get("datetime")
        return CanonicalQuote(
            symbol=norm.symbol,
            price=price,
            open=_to_decimal(payload.get("open"), field="open", provider=self.code),
            high=_to_decimal(payload.get("high"), field="high", provider=self.code),
            low=_to_decimal(payload.get("low"), field="low", provider=self.code),
            previous_close=_to_decimal(payload.get("previous_close"), field="previous_close", provider=self.code),
            change=_to_decimal(payload.get("change"), field="change", provider=self.code),
            change_percent=_to_decimal(payload.get("percent_change"), field="percent_change", provider=self.code),
            volume=_to_int(payload.get("volume")),
            currency=str(payload.get("currency") or "USD"),
            exchange=str(payload.get("exchange") or norm.exchange),
            source="global",
            provider_code=self.code,
            timestamp=_parse_twelvedata_datetime(ts_raw),
        )

    def get_batch_quotes(self, symbols: list[str] | None = None) -> list[CanonicalQuote]:
        if not symbols:
            return []
        return [self.get_quote(sym) for sym in symbols]

    def get_historical_bars(
        self,
        symbol: str,
        *,
        start: date | None = None,
        end: date | None = None,
        interval: str = "1d",
    ) -> list[CanonicalPriceBar]:
        norm = normalize_symbol(symbol)
        td_interval = _TWELVE_INTERVAL_MAP.get(interval)
        if not td_interval:
            raise ProviderError(
                f"Unsupported interval '{interval}' for Twelve Data",
                provider=self.code,
                retryable=False,
            )

        params: dict[str, Any] = {
            "symbol": norm.symbol,
            "interval": td_interval,
            "outputsize": 100,
        }
        if start:
            params["start_date"] = start.isoformat()
        if end:
            params["end_date"] = end.isoformat()

        payload = self._get_json("time_series", params=params)
        values = payload.get("values")
        if not isinstance(values, list):
            raise ProviderSchemaError(
                f"Missing 'values' list in Twelve Data time_series for '{norm.symbol}'",
                provider=self.code,
            )

        bars: list[CanonicalPriceBar] = []
        for row in values:
            open_p = _to_decimal(row.get("open"), field="open", provider=self.code, required=True)
            high_p = _to_decimal(row.get("high"), field="high", provider=self.code, required=True)
            low_p = _to_decimal(row.get("low"), field="low", provider=self.code, required=True)
            close_p = _to_decimal(row.get("close"), field="close", provider=self.code, required=True)
            assert open_p is not None and high_p is not None and low_p is not None and close_p is not None

            bars.append(
                CanonicalPriceBar(
                    symbol=norm.symbol,
                    timestamp=_parse_twelvedata_datetime(row.get("datetime")),
                    interval=interval,  # type: ignore[arg-type]
                    source="global",
                    open=open_p,
                    high=high_p,
                    low=low_p,
                    close=close_p,
                    volume=_to_int(row.get("volume")),
                )
            )

        # Twelve Data returns newest-first; sort oldest-first for consistent charting & ETL
        bars.sort(key=lambda b: b.timestamp)
        return bars

    def search_symbols(self, query: str) -> list[CanonicalInstrument]:
        q = query.strip()
        if not q:
            return []

        payload = self._get_json("symbol_search", params={"symbol": q})
        rows = payload.get("data")
        if not isinstance(rows, list):
            raise ProviderSchemaError(
                "Missing 'data' list in Twelve Data symbol_search response",
                provider=self.code,
            )

        results: list[CanonicalInstrument] = []
        for row in rows:
            raw_sym = str(row.get("symbol") or "").strip()
            name = str(row.get("instrument_name") or raw_sym).strip()
            if not raw_sym:
                continue
            norm = normalize_symbol(raw_sym, exchange_hint=row.get("exchange"))
            results.append(
                CanonicalInstrument(
                    symbol=norm.symbol,
                    ticker=norm.ticker,
                    name=name,
                    asset_class=str(row.get("instrument_type") or "EQUITY").upper()[:20],
                    exchange=str(row.get("exchange") or norm.exchange)[:20],
                    currency=str(row.get("currency") or "USD")[:10],
                )
            )
        return results

    def health_check(self) -> ProviderHealthSnapshot:
        started = time.perf_counter()
        now = datetime.now(timezone.utc)
        try:
            usage = self._get_json("api_usage")
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            used = usage.get("current_usage", "?")
            limit = usage.get("plan_limit", "?")
            return ProviderHealthSnapshot(
                provider_code=self.code,
                role=self.role,
                status="Healthy",
                latency_ms=latency_ms,
                consecutive_failures=0,
                has_alert=False,
                message=f"Twelve Data reachable (usage: {used}/{limit})",
                checked_at=now,
            )
        except ProviderUnconfiguredError as exc:
            return ProviderHealthSnapshot(
                provider_code=self.code,
                role=self.role,
                status="Unconfigured",
                latency_ms=None,
                consecutive_failures=0,
                has_alert=False,
                message=str(exc),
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