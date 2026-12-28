from datetime import date, datetime, timezone
from decimal import Decimal
import time
from typing import Any, Literal

from app.config import Settings, get_settings
from app.exceptions import ProviderError, ProviderSchemaError, ProviderUnconfiguredError
from app.providers.base import MarketDataProvider
from app.providers.normalizer import normalize_symbol
from app.schemas.canonical import (
    CanonicalInstrument,
    CanonicalPriceBar,
    CanonicalQuote,
    ProviderHealthSnapshot,
)

# Maps our canonical interval strings to TradingView interval attribute names
_INTERVAL_MAP: dict[str, str] = {
    "1m": "in_1_minute",
    "5m": "in_5_minute",
    "15m": "in_15_minute",
    "1h": "in_1_hour",
    "1d": "in_daily",
    "1w": "in_weekly",
    "1mo": "in_monthly",
}


class CseBackupProvider(MarketDataProvider):
    """Backup CSE adapter powered by TradingView (tvDatafeed / CSELK exchange)."""

    code: str = "cse_backup"
    role: Literal["Universal", "Silent Primary", "Backup"] = "Backup"

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        tv_client: Any | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        # If a test passes a mock tv_client, we use it; otherwise we lazy-load TvDatafeed later
        self._tv_client = tv_client

    def _get_client(self) -> Any:
        """Return the tvDatafeed client, importing it only when actually needed."""
        if not self._settings.cse_backup_enabled:
            raise ProviderUnconfiguredError(
                "CSE backup provider is disabled via CSE_BACKUP_ENABLED=false",
                provider=self.code,
            )

        if self._tv_client is not None:
            return self._tv_client

        try:
            from tvDatafeed import TvDatafeed  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ProviderUnconfiguredError(
                "tvDatafeed library is not installed; install it to enable live CSE backup",
                provider=self.code,
            ) from exc

        # Anonymous (no-login) TvDatafeed session works for public CSELK daily bars
        self._tv_client = TvDatafeed()
        return self._tv_client

    def _resolve_interval(self, interval: str) -> Any:
        """Convert our canonical interval ('1d') into a tvDatafeed Interval enum (or string in tests)."""
        attr_name = _INTERVAL_MAP.get(interval)
        if not attr_name:
            raise ProviderError(
                f"Unsupported interval '{interval}' for CSE backup",
                provider=self.code,
                retryable=False,
            )
        try:
            from tvDatafeed import Interval  # type: ignore[import-not-found]
            return getattr(Interval, attr_name)
        except ImportError:
            # In offline unit tests where tvDatafeed isn't installed, pass the string name
            return attr_name

    def _fetch_rows(self, symbol: str, interval: str, n_bars: int) -> list[dict[str, Any]]:
        """
        Call tvDatafeed.get_hist(...) and normalize the returned DataFrame (or list of dicts in tests)
        into a plain Python list of row dictionaries.
        """
        client = self._get_client()
        tv_interval = self._resolve_interval(interval)

        try:
            result = client.get_hist(
                symbol=symbol,
                exchange="CSELK",
                interval=tv_interval,
                n_bars=n_bars,
            )
        except ProviderError:
            raise
        except Exception as exc:
            raise ProviderError(
                f"tvDatafeed request failed for '{symbol}': {exc}",
                provider=self.code,
                retryable=True,
            ) from exc

        if result is None:
            raise ProviderSchemaError(
                f"No data returned by CSE backup for '{symbol}'",
                provider=self.code,
            )

        # Case 1: Real pandas DataFrame returned by tvDatafeed
        if hasattr(result, "iterrows"):
            if getattr(result, "empty", False):
                return []
            rows: list[dict[str, Any]] = []
            for ts, row in result.iterrows():
                rows.append(
                    {
                        "timestamp": ts.to_pydatetime() if hasattr(ts, "to_pydatetime") else ts,
                        "open": row["open"],
                        "high": row["high"],
                        "low": row["low"],
                        "close": row["close"],
                        "volume": row.get("volume", 0),
                    }
                )
            return rows

        # Case 2: Plain list of dicts (handy for lightweight unit-test fixtures)
        if isinstance(result, list):
            return result

        raise ProviderSchemaError(
            f"Unexpected payload type from CSE backup: {type(result).__name__}",
            provider=self.code,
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
        # Estimate how many bars to ask TradingView for (default 100 daily bars)
        n_bars = 100
        if start:
            end_ref = end or date.today()
            n_bars = max(10, min(1000, (end_ref - start).days + 10))

        raw_rows = self._fetch_rows(norm.symbol, interval=interval, n_bars=n_bars)
        bars: list[CanonicalPriceBar] = []

        for row in raw_rows:
            try:
                ts = row["timestamp"]
                if isinstance(ts, str):
                    ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                else:
                    ts = ts.astimezone(timezone.utc)

                if start and ts.date() < start:
                    continue
                if end and ts.date() > end:
                    continue

                bars.append(
                    CanonicalPriceBar(
                        symbol=norm.symbol,
                        timestamp=ts,
                        interval=interval,  # type: ignore[arg-type]
                        source="cse",       # Always canonical "cse" so TimescaleDB has no duplicates
                        open=Decimal(str(row["open"])),
                        high=Decimal(str(row["high"])),
                        low=Decimal(str(row["low"])),
                        close=Decimal(str(row["close"])),
                        volume=max(0, int(float(row.get("volume", 0)))),
                    )
                )
            except (KeyError, TypeError, ValueError) as exc:
                raise ProviderSchemaError(
                    f"Malformed OHLCV row in CSE backup for '{norm.symbol}': {exc}",
                    provider=self.code,
                ) from exc

        return bars

    def get_quote(self, symbol: str) -> CanonicalQuote:
        norm = normalize_symbol(symbol, exchange_hint="CSE")
        # Fetch the 2 most recent daily bars so we can compute change vs previous close
        raw_rows = self._fetch_rows(norm.symbol, interval="1d", n_bars=2)
        if not raw_rows:
            raise ProviderSchemaError(
                f"No quote bars returned by CSE backup for '{norm.symbol}'",
                provider=self.code,
            )

        latest = raw_rows[-1]
        prev_close = Decimal(str(raw_rows[-2]["close"])) if len(raw_rows) >= 2 else None
        price = Decimal(str(latest["close"]))

        change = (price - prev_close) if prev_close is not None else None
        change_pct = (
            ((change / prev_close) * Decimal("100")).quantize(Decimal("0.01"))
            if change is not None and prev_close
            else None
        )

        ts = latest["timestamp"]
        if isinstance(ts, str):
            ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))

        return CanonicalQuote(
            symbol=norm.symbol,
            price=price,
            open=Decimal(str(latest["open"])),
            high=Decimal(str(latest["high"])),
            low=Decimal(str(latest["low"])),
            previous_close=prev_close,
            change=change,
            change_percent=change_pct,
            volume=max(0, int(float(latest.get("volume", 0)))),
            currency="LKR",
            exchange="CSE",
            source="cse",
            provider_code=self.code,
            timestamp=ts,
        )

    def get_batch_quotes(self, symbols: list[str] | None = None) -> list[CanonicalQuote]:
        if not symbols:
            return []
        return [self.get_quote(sym) for sym in symbols]

    def search_symbols(self, query: str) -> list[CanonicalInstrument]:
        # tvDatafeed is a price/history feed without a full symbol directory search
        return []

    def health_check(self) -> ProviderHealthSnapshot:
        started = time.perf_counter()
        now = datetime.now(timezone.utc)
        try:
            self._fetch_rows("ASPI", interval="1d", n_bars=1)
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            return ProviderHealthSnapshot(
                provider_code=self.code,
                role=self.role,
                status="Standby",
                latency_ms=latency_ms,
                consecutive_failures=0,
                has_alert=False,
                message="CSE backup (TradingView CSELK) reachable and on standby",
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