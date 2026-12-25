from datetime import date, datetime, timezone
import time
from typing import Callable, TypeVar

from app.config import Settings, get_settings
from app.exceptions import ProviderError
from app.providers.base import MarketDataProvider
from app.providers.cse_backup import CseBackupProvider
from app.providers.cse_portal import CsePortalProvider
from app.providers.normalizer import normalize_symbol
from app.schemas.canonical import (
    CanonicalInstrument,
    CanonicalPriceBar,
    CanonicalQuote,
    ProviderHealthSnapshot,
)
from app.providers.twelvedata import TwelveDataProvider

T = TypeVar("T")


class MarketDataRouter:
    """
    Routes market-data calls by normalized exchange and manages automatic
    CSE failover + circuit-breaker recovery between cse_primary and cse_backup.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        cse_primary: MarketDataProvider | None = None,
        cse_backup: MarketDataProvider | None = None,
        twelvedata: MarketDataProvider | None = None,
        clock_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self._settings = settings or get_settings()
        self._cse_primary = cse_primary or CsePortalProvider(self._settings)
        self._cse_backup = cse_backup or CseBackupProvider(self._settings)
        self._twelvedata = twelvedata or TwelveDataProvider(self._settings)
        self._clock_fn = clock_fn

        # Circuit-breaker state for cse_primary
        self._cse_consecutive_failures: int = 0
        self._failover_active: bool = False
        self._failover_started_at: float | None = None
        self._last_primary_error: str | None = None

    @property
    def failover_active(self) -> bool:
        return self._failover_active

    @property
    def cse_consecutive_failures(self) -> int:
        return self._cse_consecutive_failures

    def _record_primary_success(self) -> None:
        """Reset failure counters and return routing to cse_primary."""
        self._cse_consecutive_failures = 0
        self._failover_active = False
        self._failover_started_at = None
        self._last_primary_error = None

    def _record_primary_failure(self, exc: ProviderError) -> None:
        """Increment failure count and trip the circuit breaker once threshold is reached."""
        self._cse_consecutive_failures += 1
        self._last_primary_error = str(exc)
        if self._cse_consecutive_failures >= self._settings.cse_failover_threshold:
            if not self._failover_active:
                self._failover_active = True
                self._failover_started_at = self._clock_fn()

    def _cooldown_elapsed(self) -> bool:
        """Return True if enough time has passed since failover started to probe primary again."""
        if not self._failover_active or self._failover_started_at is None:
            return False
        elapsed = self._clock_fn() - self._failover_started_at
        return elapsed >= self._settings.cse_recovery_cooldown_seconds

    def _maybe_recover_primary(self) -> None:
        """After cooldown, probe cse_primary.health_check(); close breaker if Healthy."""
        if not self._cooldown_elapsed():
            return
        probe = self._cse_primary.health_check()
        if probe.status == "Healthy":
            self._record_primary_success()
        else:
            # Still down — restart the cooldown timer before the next probe
            self._failover_started_at = self._clock_fn()
            self._last_primary_error = probe.message

    def reset_circuit_breaker(self) -> None:
        """Manual reset (called by Admin POST /providers/cse_primary/sync on success)."""
        self._record_primary_success()

    def _execute_cse(self, operation: Callable[[MarketDataProvider], T]) -> T:
        """
        Run any CSE provider operation with automatic failover and circuit-breaker handling.
        Example: self._execute_cse(lambda p: p.get_quote("COMB.N0000"))
        """
        # 1. If breaker is open, check if cooldown elapsed and primary recovered
        if self._failover_active:
            self._maybe_recover_primary()

        # 2. If breaker is still open and backup is enabled, go straight to cse_backup
        if self._failover_active and self._settings.cse_backup_enabled:
            return operation(self._cse_backup)

        # 3. Normal path: try cse_primary first
        try:
            result = operation(self._cse_primary)
            self._record_primary_success()
            return result
        except ProviderError as primary_exc:
            self._record_primary_failure(primary_exc)
            if not self._settings.cse_backup_enabled:
                raise
            # Transparent fallback to cse_backup for this request
            return operation(self._cse_backup)

    # --- Public Market Data Methods ---

    def get_quote(self, symbol: str, exchange_hint: str | None = None) -> CanonicalQuote:
        norm = normalize_symbol(symbol, exchange_hint=exchange_hint)
        if norm.is_cse:
            return self._execute_cse(lambda p: p.get_quote(norm.symbol))
        return self._twelvedata.get_quote(norm.symbol)

    def get_batch_quotes(
        self,
        symbols: list[str] | None = None,
        *,
        exchange_hint: str | None = None,
    ) -> list[CanonicalQuote]:
        # None means "fetch full CSE daily snapshot" (used by EOD scheduler)
        if symbols is None:
            return self._execute_cse(lambda p: p.get_batch_quotes(None))

        cse_syms: list[str] = []
        global_syms: list[str] = []
        for raw in symbols:
            norm = normalize_symbol(raw, exchange_hint=exchange_hint)
            if norm.is_cse:
                cse_syms.append(norm.symbol)
            else:
                global_syms.append(norm.symbol)

        results: list[CanonicalQuote] = []
        if cse_syms:
            results.extend(self._execute_cse(lambda p: p.get_batch_quotes(cse_syms)))
        if global_syms:
            results.extend(self._twelvedata.get_batch_quotes(global_syms))
        return results

    def get_historical_bars(
        self,
        symbol: str,
        *,
        start: date | None = None,
        end: date | None = None,
        interval: str = "1d",
        exchange_hint: str | None = None,
    ) -> list[CanonicalPriceBar]:
        norm = normalize_symbol(symbol, exchange_hint=exchange_hint)
        if norm.is_cse:
            return self._execute_cse(
                lambda p: p.get_historical_bars(norm.symbol, start=start, end=end, interval=interval)
            )
        return self._twelvedata.get_historical_bars(
            norm.symbol, start=start, end=end, interval=interval
        )

    def search_symbols(self, query: str) -> list[CanonicalInstrument]:
        """Search CSE first (keyless), then merge Twelve Data results if configured."""
        results: list[CanonicalInstrument] = []
        try:
            results.extend(self._execute_cse(lambda p: p.search_symbols(query)))
        except ProviderError:
            pass

        try:
            results.extend(self._twelvedata.search_symbols(query))
        except ProviderError:
            # Global search is optional when TWELVE_DATA_API_KEY is unset
            pass
        return results

    # --- Admin Health & Test Controls ---

    def test_provider(self, provider_code: str) -> ProviderHealthSnapshot:
        """Run a live health_check() for one specific provider (Admin 'Test Connection')."""
        providers: dict[str, MarketDataProvider] = {
            "cse_primary": self._cse_primary,
            "cse_backup": self._cse_backup,
            "twelvedata": self._twelvedata,
        }
        provider = providers.get(provider_code)
        if provider is None:
            raise ValueError(f"Unknown provider code: {provider_code!r}")
        return provider.health_check()

    def get_health_snapshots(self) -> list[ProviderHealthSnapshot]:
        """
        Return live health + failover telemetry for all three providers
        (powers GET /api/v1/market/providers/health).
        """
        now = datetime.now(timezone.utc)

        primary_health = self._cse_primary.health_check()
        if self._failover_active:
            primary_health = ProviderHealthSnapshot(
                provider_code=self._cse_primary.code,
                role=self._cse_primary.role,
                status="Degraded",
                latency_ms=primary_health.latency_ms,
                consecutive_failures=self._cse_consecutive_failures,
                has_alert=True,
                message=self._last_primary_error or primary_health.message,
                checked_at=now,
            )

        backup_health = self._cse_backup.health_check()
        if self._failover_active and backup_health.status in ("Standby", "Healthy"):
            backup_health = ProviderHealthSnapshot(
                provider_code=self._cse_backup.code,
                role=self._cse_backup.role,
                status="Failover Active",
                latency_ms=backup_health.latency_ms,
                consecutive_failures=0,
                has_alert=True,
                message="Serving CSE traffic while cse_primary is degraded",
                checked_at=now,
            )

        twelvedata_health = self._twelvedata.health_check()
        return [twelvedata_health, primary_health, backup_health]