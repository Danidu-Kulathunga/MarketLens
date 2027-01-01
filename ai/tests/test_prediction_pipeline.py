"""Unit, validation, leakage, split, API-client, and reproducibility tests for M5-07."""

from __future__ import annotations

from dataclasses import replace
import math

import httpx
import pytest

from app.prediction.data_source import (
    FeatureConfig,
    PriceBar,
    SplitConfig,
    fetch_symbol_history,
    generate_fixture_bars,
    load_config,
)
from app.prediction.features import compute_features, feature_columns, validate_and_clean_bars
from app.prediction.inference.features import build_inference_features
from app.prediction.run_pipeline import run_pipeline
from app.prediction.training.dataset import build_training_dataset, time_based_split


def _make_config(**overrides) -> FeatureConfig:
    base = FeatureConfig(
        config_version="1.0.0",
        seed=42,
        interval="1d",
        symbols=["JKH.N0000"],
        start_date="2025-11-01",
        end_date="2026-04-30",
        horizon_days=1,
        sma_windows=[3, 5],
        volatility_windows=[3, 5],
        split=SplitConfig(train_ratio=0.70, val_ratio=0.15, test_ratio=0.15, purge_gap=0),
        future_indicators=["rsi_14", "macd", "signal"],
    )
    return replace(base, **overrides)


def _bar(day: int, close: float, volume: int = 1000, open_p: float | None = None) -> PriceBar:
    o = close if open_p is None else open_p
    hi = max(o, close) + 1.0
    lo = max(0.1, min(o, close) - 1.0)
    return PriceBar(
        symbol="JKH.N0000",
        timestamp=f"2026-01-{day:02d}T00:00:00Z",
        open=o,
        high=hi,
        low=lo,
        close=close,
        volume=volume,
        turnover=close * volume,
    )


def test_feature_calculations_exact_values():
    bars = [
        _bar(1, 100.0, volume=1000),
        _bar(2, 110.0, volume=1500),
        _bar(3, 121.0, volume=1200),
        _bar(4, 121.0, volume=0),
        _bar(5, 133.1, volume=600),
    ]
    cfg = _make_config(sma_windows=[3], volatility_windows=[3])
    rows = compute_features(bars, cfg)

    assert rows[0]["simple_return_1d"] is None
    assert rows[0]["volume_change_1d"] is None
    assert rows[0]["sma_3"] is None
    assert rows[0]["volatility_3"] is None

    assert rows[1]["simple_return_1d"] == pytest.approx(0.10)
    assert rows[1]["log_return_1d"] == pytest.approx(math.log(1.10))
    assert rows[1]["pct_change_1d"] == pytest.approx(10.0)
    assert rows[1]["volume_change_1d"] == pytest.approx(0.50)

    assert rows[2]["sma_3"] == pytest.approx((100.0 + 110.0 + 121.0) / 3.0)
    assert rows[2]["volatility_3"] is None  # only 2 returns so far

    expected_rets = [0.10, 0.10, 0.0]
    mean_r = sum(expected_rets) / 3.0
    expected_std = math.sqrt(sum((r - mean_r) ** 2 for r in expected_rets) / 2.0)
    assert rows[3]["volatility_3"] == pytest.approx(expected_std)
    assert rows[3]["zero_volume_flag"] is True

    # Previous volume was 0 -> volume_change_1d must safely be None (no division by zero)
    assert rows[4]["volume_change_1d"] is None


def test_validation_rejects_bad_and_duplicate_rows():
    bars = [
        _bar(2, 102.0),
        _bar(1, 100.0),  # out of order -> should sort first
        _bar(1, 101.0),  # duplicate timestamp
        PriceBar("JKH.N0000", "2026-01-03T00:00:00Z", 10, 12, 9, -5, 100),  # negative close
        PriceBar("JKH.N0000", "2026-01-04T00:00:00Z", 10, 9, 8, 10, 100),  # high < close
        PriceBar("JKH.N0000", "2026-01-05T00:00:00Z", 10, 12, 11, 10, 100),  # low > open
        PriceBar("JKH.N0000", "2026-01-06T00:00:00Z", 10, 12, 9, 10, -1),  # negative volume
        PriceBar("JKH.N0000", "not-a-date", 10, 12, 9, 10, 100),  # bad timestamp
        PriceBar("JKH.N0000", "2026-01-07T00:00:00Z", float("nan"), 12, 9, 10, 100),  # NaN
        _bar(8, 105.0, volume=0),  # zero volume -> flagged, not rejected
    ]

    clean, report = validate_and_clean_bars(bars)

    assert len(clean) == 3
    assert [b.timestamp for b in clean] == [
        "2026-01-01T00:00:00Z",
        "2026-01-02T00:00:00Z",
        "2026-01-08T00:00:00Z",
    ]
    assert report.rejected_count == 7
    assert report.rejected_reasons["DUPLICATE_TIMESTAMP"] == 1
    assert report.rejected_reasons["INVALID_PRICE"] == 2
    assert report.rejected_reasons["HIGH_BELOW_BODY"] == 1
    assert report.rejected_reasons["LOW_ABOVE_BODY"] == 1
    assert report.rejected_reasons["INVALID_VOLUME"] == 1
    assert report.rejected_reasons["INVALID_TIMESTAMP"] == 1
    assert report.zero_volume_count == 1


def test_no_future_data_leakage():
    cfg = load_config()
    bars = generate_fixture_bars("JKH.N0000", "2025-11-01", "2026-05-01", seed=cfg.seed)
    cutoff = 45

    baseline = compute_features(bars, cfg)

    perturbed = list(bars)
    for idx in range(cutoff + 1, len(perturbed)):
        b = perturbed[idx]
        perturbed[idx] = PriceBar(
            symbol=b.symbol,
            timestamp=b.timestamp,
            open=b.open * 4.2,
            high=b.high * 4.5,
            low=b.low * 3.9,
            close=b.close * 4.3,
            volume=b.volume * 9,
            turnover=(b.turnover or 0.0) * 15.0,
            source=b.source,
        )

    after = compute_features(perturbed, cfg)
    assert baseline[: cutoff + 1] == after[: cutoff + 1]

    inf_before = build_inference_features(bars, cfg, as_of=bars[cutoff].timestamp)
    inf_after = build_inference_features(perturbed, cfg, as_of=bars[cutoff].timestamp)
    assert inf_before == inf_after


def test_time_based_split_chronological_and_purge_gap():
    cfg = load_config()
    bars = generate_fixture_bars("JKH.N0000", "2025-01-01", "2026-01-01", seed=42)
    labeled, report = build_training_dataset(bars, cfg)

    assert report.dropped_warmup_or_missing >= 20
    assert report.dropped_no_target == cfg.horizon_days
    assert len(labeled) > 100

    split = time_based_split(labeled, train_ratio=0.70, val_ratio=0.15, test_ratio=0.15, purge_gap=3)

    assert len(split.train) + len(split.val) + len(split.test) + 6 == len(labeled)
    assert split.train[-1]["timestamp"] < split.val[0]["timestamp"]
    assert split.val[-1]["timestamp"] < split.test[0]["timestamp"]

    # Shuffled input must be rejected
    shuffled = list(reversed(labeled))
    with pytest.raises(ValueError, match="chronologically"):
        time_based_split(shuffled)


def test_training_and_inference_separation_and_parity():
    cfg = load_config()
    bars = generate_fixture_bars("COMB.N0000", "2025-06-01", "2026-01-01", seed=cfg.seed)
    labeled, _ = build_training_dataset(bars, cfg)
    last_labeled = labeled[-1]

    # Build inference vector strictly up to the last labeled timestamp
    inference = build_inference_features(bars, cfg, as_of=last_labeled["timestamp"])

    assert not any(key.startswith("target_") for key in inference)
    assert not any(key.startswith("target_") for key in inference["features"])

    for col in feature_columns(cfg):
        assert inference["features"][col] == pytest.approx(last_labeled[col])


def test_fetch_symbol_history_from_m1_envelope():
    captured_auth = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_auth["header"] = request.headers.get("Authorization")
        assert request.url.path == "/api/v1/market/history/JKH.N0000"
        assert request.url.params["interval"] == "1d"
        assert request.url.params["start_date"] == "2026-01-01"
        assert request.url.params["end_date"] == "2026-01-10"
        return httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "symbol": "JKH.N0000",
                    "interval": "1d",
                    "count": 1,
                    "bars": [
                        {
                            "timestamp": "2026-01-02T00:00:00Z",
                            "open": 190.0,
                            "high": 195.0,
                            "low": 189.0,
                            "close": 194.0,
                            "volume": 500000,
                            "turnover": 97000000.0,
                        }
                    ],
                },
                "error": None,
                "timestamp": "2026-01-10T00:00:00Z",
            },
        )

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        bars = fetch_symbol_history(
            symbol="JKH.N0000",
            start_date="2026-01-01",
            end_date="2026-01-10",
            base_url="http://market-data-service:8001",
            token="test-jwt-token",
            client=client,
        )

    assert captured_auth["header"] == "Bearer test-jwt-token"
    assert len(bars) == 1
    assert bars[0].symbol == "JKH.N0000"
    assert bars[0].close == 194.0


def test_pipeline_is_reproducible():
    cfg = load_config()
    run_one = run_pipeline(cfg, source="fixture")
    run_two = run_pipeline(cfg, source="fixture")

    assert run_one == run_two
    assert set(run_one["symbols"].keys()) == set(cfg.symbols)
    for symbol in cfg.symbols:
        assert run_one["symbols"][symbol]["inference_ready"] is True
