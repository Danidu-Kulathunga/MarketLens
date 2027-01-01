"""Latest-bar feature builder strictly separated from training target generation."""

from __future__ import annotations

from typing import Any, Dict, Optional, Sequence

from app.prediction.data_source import FeatureConfig, PriceBar
from app.prediction.features import (
    compute_features,
    feature_columns,
    has_valid_features,
    parse_utc,
    validate_and_clean_bars,
)


def build_inference_features(
    bars: Sequence[PriceBar],
    config: FeatureConfig,
    as_of: Optional[str] = None,
) -> Dict[str, Any]:
    """Compute a single causal feature vector for the latest available bar <= as_of."""
    clean_bars, _report = validate_and_clean_bars(bars)
    if as_of is not None:
        cutoff_dt = parse_utc(as_of)
        clean_bars = [bar for bar in clean_bars if parse_utc(bar.timestamp) <= cutoff_dt]

    if not clean_bars:
        raise ValueError("INSUFFICIENT_DATA: No valid historical bars available.")

    feature_rows = compute_features(clean_bars, config)
    latest = feature_rows[-1]
    required_cols = feature_columns(config)

    if not has_valid_features(latest, required_cols):
        raise ValueError(
            f"INSUFFICIENT_DATA: Latest bar for {latest['symbol']} lacks complete causal features."
        )

    return {
        "symbol": latest["symbol"],
        "timestamp": latest["timestamp"],
        "close": latest["close"],
        "volume": latest["volume"],
        "zero_volume_flag": latest["zero_volume_flag"],
        "config_version": config.config_version,
        "features": {col: float(latest[col]) for col in required_cols},
    }
