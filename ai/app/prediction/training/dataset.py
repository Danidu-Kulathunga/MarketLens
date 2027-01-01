"""Training dataset builder (target alignment + warmup drop) and time-based splitter."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Dict, List, Sequence, Tuple

from app.prediction.data_source import FeatureConfig, PriceBar
from app.prediction.features import (
    ValidationReport,
    compute_features,
    feature_columns,
    has_valid_features,
    parse_utc,
    validate_and_clean_bars,
)


@dataclass(frozen=True)
class DatasetSplit:
    """Chronological train / validation / test partition with zero shuffling."""

    train: List[Dict[str, Any]]
    val: List[Dict[str, Any]]
    test: List[Dict[str, Any]]
    purge_gap: int


def build_training_dataset(
    bars: Sequence[PriceBar],
    config: FeatureConfig,
) -> Tuple[List[Dict[str, Any]], ValidationReport]:
    """Build labeled training rows where features at t pair with target at t + horizon."""
    horizon = config.horizon_days
    if horizon < 1:
        raise ValueError("horizon_days must be >= 1")

    clean_bars, report = validate_and_clean_bars(bars)
    feature_rows = compute_features(clean_bars, config)
    required_cols = feature_columns(config)

    labeled_rows: List[Dict[str, Any]] = []
    total = len(feature_rows)

    for idx, row in enumerate(feature_rows):
        if idx + horizon >= total:
            report.dropped_no_target += 1
            continue
        if not has_valid_features(row, required_cols):
            report.dropped_warmup_or_missing += 1
            continue

        current_close = float(row["close"])
        future_close = float(feature_rows[idx + horizon]["close"])
        target_simple_return = (future_close - current_close) / current_close
        target_log_return = math.log(future_close / current_close)

        labeled = dict(row)
        labeled["target_simple_return"] = target_simple_return
        labeled["target_log_return"] = target_log_return
        labeled["target_direction"] = 1 if target_simple_return > 0.0 else 0
        labeled_rows.append(labeled)

    return labeled_rows, report


def _validate_split_params(
    train_ratio: float,
    val_ratio: float,
    test_ratio: float,
    purge_gap: int,
) -> None:
    if train_ratio <= 0 or val_ratio <= 0 or test_ratio <= 0:
        raise ValueError("Split ratios must all be strictly positive")
    if abs((train_ratio + val_ratio + test_ratio) - 1.0) > 1e-6:
        raise ValueError("Split ratios must sum to 1.0")
    if purge_gap < 0:
        raise ValueError("purge_gap must be >= 0")


def _assert_chronological_order(rows: Sequence[Dict[str, Any]]) -> None:
    for idx in range(1, len(rows)):
        prev_ts = parse_utc(rows[idx - 1]["timestamp"])
        curr_ts = parse_utc(rows[idx]["timestamp"])
        if curr_ts < prev_ts:
            raise ValueError("Rows must be sorted chronologically before splitting")


def time_based_split(
    rows: Sequence[Dict[str, Any]],
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    purge_gap: int = 0,
) -> DatasetSplit:
    """Split rows into train/validation/test strictly by timestamp with optional purge gap."""
    _validate_split_params(train_ratio, val_ratio, test_ratio, purge_gap)
    _assert_chronological_order(rows)

    n = len(rows)
    train_end = int(n * train_ratio)
    val_start = train_end + purge_gap
    val_end = val_start + int(n * val_ratio)
    test_start = val_end + purge_gap

    if train_end < 1 or val_end <= val_start or test_start >= n:
        raise ValueError("Insufficient rows for requested split ratios and purge_gap")

    train = list(rows[:train_end])
    val = list(rows[val_start:val_end])
    test = list(rows[test_start:])

    if parse_utc(train[-1]["timestamp"]) > parse_utc(val[0]["timestamp"]):
        raise ValueError("Temporal overlap detected between train and validation splits")
    if parse_utc(val[-1]["timestamp"]) > parse_utc(test[0]["timestamp"]):
        raise ValueError("Temporal overlap detected between validation and test splits")

    return DatasetSplit(train=train, val=val, test=test, purge_gap=purge_gap)
