from decimal import Decimal
import json
from pathlib import Path

import httpx
import pytest
import respx

from app.config import Settings
from app.exceptions import (
    ProviderError,
    ProviderRateLimitError,
    ProviderSchemaError,
    ProviderUnconfiguredError,
)
from app.providers.cse_backup import CseBackupProvider
from app.providers.cse_portal import CsePortalProvider
from app.providers.normalizer import NormalizedSymbol, normalize_symbol
from app.providers.router import MarketDataRouter
from app.providers.twelvedata import TwelveDataProvider

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def _load_fixture(filename: str) -> dict:
    return json.loads((FIXTURES_DIR / filename).read_text(encoding="utf-8"))


class _FixtureTvClient:
    """Offline stand-in for tvDatafeed backed by cse_backup_fixtures.json."""

    def __init__(self, data: dict) -> None:
        self._data = data

    def get_hist(self, symbol: str, exchange: str, interval: str, n_bars: int):
        assert exchange == "CSELK"
        return self._data.get(symbol, self._data["COMB.N0000"])[-n_bars:]


# --- 1. Symbol Normalization Tests ---


@pytest.mark.parametrize(
    ("raw", "hint", "expected"),
    [
        (" comb.n0000 ", None, NormalizedSymbol("COMB.N0000", "COMB", "CSE", True)),
        ("CSELK:COMB.X0000", None, NormalizedSymbol("COMB.X0000", "COMB", "CSE", True)),
        ("COMB.N0000:CSE", None, NormalizedSymbol("COMB.N0000", "COMB", "CSE", True)),
        ("comb.cm", None, NormalizedSymbol("COMB.N0000", "COMB", "CSE", True)),
        ("jkh", None, NormalizedSymbol("JKH.N0000", "JKH", "CSE", True)),
        ("S&P SL20", None, NormalizedSymbol("SPSL20", "SPSL20", "CSE", True)),
        ("TKYO", "CSE", NormalizedSymbol("TKYO.N0000", "TKYO", "CSE", True)),
        ("NASDAQ:aapl", None, NormalizedSymbol("AAPL", "AAPL", "NASDAQ", False)),
        ("msft", None, NormalizedSymbol("MSFT", "MSFT", "GLOBAL", False)),
    ],
)
def test_symbol_normalization(raw: str, hint: str | None, expected: NormalizedSymbol):
    assert normalize_symbol(raw, exchange_hint=hint) == expected


@pytest.mark.parametrize("bad", ["", "   ", "INVALID SYMBOL!"])
def test_symbol_normalization_rejects_invalid(bad: str):
    with pytest.raises(ValueError):
        normalize_symbol(bad)


# --- 2. Adapter Mapping, Retry & Error Handling Tests ---


def test_cse_portal_adapter_maps_recorded_fixtures():
    fx = _load_fixture("cse_portal_fixtures.json")
    with respx.mock:
        respx.post("https://www.cse.lk/api/tradeSummary").mock(return_value=httpx.Response(200, json=fx["tradeSummary"]))
        respx.post("https://www.cse.lk/api/companyInfoSummery").mock(return_value=httpx.Response(200, json=fx["companyInfoSummery"]))
        respx.post("https://www.cse.lk/api/chartData").mock(return_value=httpx.Response(200, json=fx["chartData"]))
        respx.post("https://www.cse.lk/api/marketStatus").mock(return_value=httpx.Response(200, json=fx["marketStatus"]))

        provider = CsePortalProvider(sleep_fn=lambda _: None)
        quote = provider.get_quote("comb")
        assert quote.symbol == "COMB.N0000"
        assert quote.price == Decimal("120.5")
        assert quote.source == "cse"
        assert quote.provider_code == "cse_primary"

        batch = provider.get_batch_quotes()
        assert {q.symbol for q in batch} == {"COMB.N0000", "COMB.X0000"}

        bars = provider.get_historical_bars("COMB.N0000")
        assert len(bars) == 2 and bars[-1].close == Decimal("120.5")

        health = provider.health_check()
        assert health.status == "Healthy" and health.has_alert is False


def test_cse_portal_retries_on_503_and_raises_provider_error_on_exhaustion():
    cfg = Settings(provider_max_retries=2, provider_backoff_base_seconds=0.1)
    sleeps: list[float] = []
    with respx.mock:
        route = respx.post("https://www.cse.lk/api/marketStatus").mock(return_value=httpx.Response(503))
        provider = CsePortalProvider(cfg, sleep_fn=sleeps.append)
        with pytest.raises(ProviderError) as exc_info:
            provider.get_market_status()
        assert exc_info.value.code == "PROVIDER_ERROR"
        assert len(route.calls) == 3  # 1 initial + 2 retries
        assert sleeps == [0.1, 0.2]


def test_twelvedata_rate_limit_and_canonical_mapping():
    fx = _load_fixture("twelvedata_fixtures.json")
    cfg = Settings(twelve_data_api_key="ci-test-key", provider_max_retries=1)
    with respx.mock:
        respx.get("https://api.twelvedata.com/quote").mock(return_value=httpx.Response(200, json=fx["quote"]))
        respx.get("https://api.twelvedata.com/time_series").mock(return_value=httpx.Response(200, json=fx["time_series"]))
        respx.get("https://api.twelvedata.com/symbol_search").mock(return_value=httpx.Response(200, json=fx["symbol_search"]))

        provider = TwelveDataProvider(cfg, sleep_fn=lambda _: None)
        quote = provider.get_quote("AAPL")
        assert quote.price == Decimal("224.23") and quote.source == "global"

        bars = provider.get_historical_bars("AAPL")
        assert len(bars) == 2 and bars[0].timestamp < bars[1].timestamp

    with respx.mock:
        respx.get("https://api.twelvedata.com/quote").mock(
            return_value=httpx.Response(200, json={"status": "error", "code": 429, "message": "Quota exceeded"})
        )
        provider = TwelveDataProvider(cfg, sleep_fn=lambda _: None)
        with pytest.raises(ProviderRateLimitError) as exc_info:
            provider.get_quote("AAPL")
        assert exc_info.value.code == "PROVIDER_ERROR"


# --- 3. Router: Exchange Routing, Keyless CSE, Failover & Cooldown Recovery ---


def test_router_keyless_cse_works_without_twelvedata_key():
    cse_fx = _load_fixture("cse_portal_fixtures.json")
    backup_fx = _load_fixture("cse_backup_fixtures.json")
    cfg = Settings(twelve_data_api_key=None)

    with respx.mock:
        respx.post("https://www.cse.lk/api/companyInfoSummery").mock(
            return_value=httpx.Response(200, json=cse_fx["companyInfoSummery"])
        )
        router = MarketDataRouter(
            cfg,
            cse_primary=CsePortalProvider(cfg, sleep_fn=lambda _: None),
            cse_backup=CseBackupProvider(cfg, tv_client=_FixtureTvClient(backup_fx)),
            twelvedata=TwelveDataProvider(cfg, sleep_fn=lambda _: None),
        )

        # CSE works keyless
        quote = router.get_quote("COMB.N0000")
        assert quote.provider_code == "cse_primary" and quote.source == "cse"

        # Global symbol fails cleanly with ProviderUnconfiguredError
        with pytest.raises(ProviderUnconfiguredError):
            router.get_quote("AAPL")


def test_router_failover_and_circuit_breaker_recovery():
    cse_fx = _load_fixture("cse_portal_fixtures.json")
    backup_fx = _load_fixture("cse_backup_fixtures.json")
    cfg = Settings(
        twelve_data_api_key=None,
        cse_failover_threshold=3,
        cse_recovery_cooldown_seconds=300,
        provider_max_retries=0,
    )
    fake_clock = [0.0]

    with respx.mock:
        # Simulate CSE primary schema break (missing reqSymbolInfo)
        quote_route = respx.post("https://www.cse.lk/api/companyInfoSummery").mock(
            return_value=httpx.Response(200, json={"broken": True})
        )
        status_route = respx.post("https://www.cse.lk/api/marketStatus").mock(
            return_value=httpx.Response(503)
        )

        router = MarketDataRouter(
            cfg,
            cse_primary=CsePortalProvider(cfg, sleep_fn=lambda _: None),
            cse_backup=CseBackupProvider(cfg, tv_client=_FixtureTvClient(backup_fx)),
            twelvedata=TwelveDataProvider(cfg, sleep_fn=lambda _: None),
            clock_fn=lambda: fake_clock[0],
        )

        # 3 primary failures -> each falls back transparently to cse_backup, and 3rd trips breaker
        for _ in range(3):
            q = router.get_quote("COMB.N0000")
            assert q.provider_code == "cse_backup" and q.source == "cse"

        assert router.failover_active is True
        assert router.cse_consecutive_failures == 3

        # Health telemetry reports Degraded primary + Failover Active backup
        snapshots = {s.provider_code: s for s in router.get_health_snapshots()}
        assert snapshots["cse_primary"].status == "Degraded"
        assert snapshots["cse_primary"].has_alert is True
        assert snapshots["cse_backup"].status == "Failover Active"
        assert snapshots["cse_backup"].has_alert is True

        # 4th call while breaker is open skips cse_primary completely
        calls_before = len(quote_route.calls)
        router.get_quote("COMB.N0000")
        assert len(quote_route.calls) == calls_before

        # Fast-forward past 300s cooldown and restore primary endpoints
        fake_clock[0] += 301.0
        status_route.mock(return_value=httpx.Response(200, json=cse_fx["marketStatus"]))
        quote_route.mock(return_value=httpx.Response(200, json=cse_fx["companyInfoSummery"]))

        recovered = router.get_quote("COMB.N0000")
        assert recovered.provider_code == "cse_primary"
        assert router.failover_active is False
        assert router.cse_consecutive_failures == 0