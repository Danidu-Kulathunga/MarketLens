"""Historical OHLCV retrieval from M1 Market Data API with deterministic CSE fixtures."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import random
from typing import Any, Dict, List, Optional

import httpx

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "config" / "feature_config.v1.json"

# Matches starting prices in backend/market-data-service/scripts/seed.py
FIXTURE_START_PRICES: Dict[str, float] = {
    "JKH.N0000": 190.0,
    "COMB.N0000": 105.0,
    "DIAL.N0000": 11.5,
    "ASPI": 11800.0,
}


@dataclass(frozen=True)
class PriceBar:
    """Canonical OHLCV bar aligned with docs/api/CONTRACT_MARKET_DATA_V1.md."""

    symbol: str
    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: int
    turnover: Optional[float] = None
    source: str = "CSE_FEED"


@dataclass(frozen=True)
class SplitConfig:
    train_ratio: float
    val_ratio: float
    test_ratio: float
    purge_gap: int


@dataclass(frozen=True)
class FeatureConfig:
    config_version: str
    seed: int
    interval: str
    symbols: List[str]
    start_date: str
    end_date: str
    horizon_days: int
    sma_windows: List[int]
    volatility_windows: List[int]
    split: SplitConfig
    future_indicators: List[str]


def load_config(path: Optional[Path | str] = None) -> FeatureConfig:
    """Load the versioned JSON pipeline configuration."""
    config_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    with config_path.open("r", encoding="utf-8") as handle:
        raw: Dict[str, Any] = json.load(handle)

    split_raw = raw["split"]
    return FeatureConfig(
        config_version=str(raw["config_version"]),
        seed=int(raw["seed"]),
        interval=str(raw["interval"]),
        symbols=[str(s) for s in raw["symbols"]],
        start_date=str(raw["start_date"]),
        end_date=str(raw["end_date"]),
        horizon_days=int(raw["horizon_days"]),
        sma_windows=[int(w) for w in raw["sma_windows"]],
        volatility_windows=[int(w) for w in raw["volatility_windows"]],
        split=SplitConfig(
            train_ratio=float(split_raw["train_ratio"]),
            val_ratio=float(split_raw["val_ratio"]),
            test_ratio=float(split_raw["test_ratio"]),
            purge_gap=int(split_raw.get("purge_gap", 0)),
        ),
        future_indicators=[str(name) for name in raw.get("future_indicators", [])],
    )


def _bar_from_dict(symbol: str, item: Dict[str, Any], source: str) -> PriceBar:
    turnover_val = item.get("turnover")
    return PriceBar(
        symbol=str(item.get("symbol") or symbol),
        timestamp=str(item["timestamp"]),
        open=float(item["open"]),
        high=float(item["high"]),
        low=float(item["low"]),
        close=float(item["close"]),
        volume=int(item["volume"]),
        turnover=float(turnover_val) if turnover_val is not None else None,
        source=str(item.get("source") or source),
    )


def _parse_history_envelope(symbol: str, payload: Dict[str, Any]) -> List[PriceBar]:
    if not payload.get("success", False):
        error = payload.get("error") or {}
        message = error.get("message", "Unknown market data error")
        raise RuntimeError(f"M1 history API returned error for {symbol}: {message}")

    data = payload.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("bars"), list):
        raise RuntimeError(f"Malformed M1 history response for {symbol}")

    resolved_symbol = str(data.get("symbol") or symbol)
    return [_bar_from_dict(resolved_symbol, item, source="CSE_FEED") for item in data["bars"]]


def fetch_symbol_history(
    symbol: str,
    start_date: str,
    end_date: str,
    base_url: str,
    interval: str = "1d",
    limit: int = 1000,
    token: Optional[str] = None,
    timeout_seconds: float = 10.0,
    client: Optional[httpx.Client] = None,
) -> List[PriceBar]:
    """Fetch OHLCV history for one symbol from M1's GET /api/v1/market/history/{symbol}."""
    url = f"{base_url.rstrip('/')}/api/v1/market/history/{symbol}"
    params = {
        "interval": interval,
        "start_date": start_date,
        "end_date": end_date,
        "limit": limit,
    }
    headers: Dict[str, str] = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    def _do_request(active_client: httpx.Client) -> httpx.Response:
        return active_client.get(url, params=params, headers=headers)

    if client is not None:
        response = _do_request(client)
    else:
        with httpx.Client(timeout=timeout_seconds) as managed_client:
            response = _do_request(managed_client)

    if response.status_code != 200:
        raise RuntimeError(f"M1 history API HTTP {response.status_code} for {symbol}")

    return _parse_history_envelope(symbol, response.json())


def generate_fixture_bars(
    symbol: str,
    start_date: str,
    end_date: str,
    seed: int = 42,
) -> List[PriceBar]:
    """Generate deterministic weekday-only CSE OHLCV fixture bars for offline development."""
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)
    if start > end:
        raise ValueError("start_date must be on or before end_date")

    rng = random.Random(f"{seed}:{symbol}")
    price = FIXTURE_START_PRICES.get(symbol, 100.0)
    bars: List[PriceBar] = []

    current = start
    while current <= end:
        # Skip Saturday (5) and Sunday (6) to match CSE trading days
        if current.weekday() < 5:
            open_p = round(max(1.0, price * (1.0 + rng.uniform(-0.012, 0.012))), 4)
            close_p = round(max(1.0, open_p * (1.0 + rng.uniform(-0.025, 0.025))), 4)
            high_p = round(max(open_p, close_p) * (1.0 + rng.uniform(0.0, 0.015)), 4)
            low_p = round(max(0.5, min(open_p, close_p) * (1.0 - rng.uniform(0.0, 0.015))), 4)
            volume = rng.randint(25_000, 1_500_000)
            turnover = round(close_p * volume, 4)
            bar_dt = datetime(current.year, current.month, current.day, tzinfo=timezone.utc)
            bars.append(
                PriceBar(
                    symbol=symbol,
                    timestamp=bar_dt.isoformat().replace("+00:00", "Z"),
                    open=open_p,
                    high=high_p,
                    low=low_p,
                    close=close_p,
                    volume=volume,
                    turnover=turnover,
                    source="FIXTURE_SYNTHETIC",
                )
            )
            price = close_p
        current += timedelta(days=1)

    return bars


def load_history_for_symbols(
    symbols: List[str],
    start_date: str,
    end_date: str,
    config: FeatureConfig,
    source: str = "fixture",
    base_url: str = "http://localhost:8001",
    token: Optional[str] = None,
    client: Optional[httpx.Client] = None,
) -> Dict[str, List[PriceBar]]:
    """Retrieve historical OHLCV bars for a list of symbols from either fixture data or M1 API."""
    history: Dict[str, List[PriceBar]] = {}
    for symbol in symbols:
        if source == "fixture":
            history[symbol] = generate_fixture_bars(symbol, start_date, end_date, seed=config.seed)
        elif source == "api":
            history[symbol] = fetch_symbol_history(
                symbol=symbol,
                start_date=start_date,
                end_date=end_date,
                base_url=base_url,
                interval=config.interval,
                token=token,
                client=client,
            )
        else:
            raise ValueError(f"Unsupported data source '{source}'. Expected 'fixture' or 'api'.")
    return history
