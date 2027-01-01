"""Pure causal OHLCV validation, cleaning, and feature engineering.

Leakage rule: every feature computed at index ``i`` uses strictly bars ``0..i``.
Missing-value rules:
- Invalid OHLCV rows (non-positive prices, NaN/Inf, negative volume, bad OHLC bounds,
  bad timestamp, or duplicate timestamps) are rejected and recorded in ValidationReport.
- Zero-volume bars are flagged (not dropped) so illiquid CSE sessions stay visible.
- ``volume_change_1d`` returns ``None`` when the previous bar has zero volume.
- Warmup rows produce ``None`` values (never backward-filled) and are dropped downstream
  when constructing labeled training datasets.
- Technical indicators ``rsi_14``, ``macd``, and ``signal`` will be joined by timestamp
  once M1 ships real historical indicator series.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.prediction.data_source import FeatureConfig, PriceBar


@dataclass
class ValidationReport:
    """Audit summary of rows accepted, rejected, and flagged during cleaning."""

    raw_count: int = 0
    clean_count: int = 0
    rejected_count: int = 0
    rejected_reasons: Dict[str, int] = field(default_factory=dict)
    zero_volume_count: int = 0
    dropped_warmup_or_missing: int = 0
    dropped_no_target: int = 0

    def record_rejection(self, reason: str) -> None:
        self.rejected_count += 1
        self.rejected_reasons[reason] = self.rejected_reasons.get(reason, 0) + 1


def parse_utc(value: str) -> datetime:
    """Parse an ISO-8601 timestamp string into a timezone-aware UTC datetime."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Empty timestamp")
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _is_finite_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value))


def _validate_single_bar(bar: PriceBar) -> Optional[str]:
    try:
        parse_utc(bar.timestamp)
    except ValueError:
        return "INVALID_TIMESTAMP"

    for price in (bar.open, bar.high, bar.low, bar.close):
        if not _is_finite_number(price) or float(price) <= 0.0:
            return "INVALID_PRICE"

    if bar.high < max(bar.open, bar.close):
        return "HIGH_BELOW_BODY"
    if bar.low > min(bar.open, bar.close):
        return "LOW_ABOVE_BODY"

    if not _is_finite_number(bar.volume) or bar.volume < 0:
        return "INVALID_VOLUME"

    if bar.turnover is not None and (not _is_finite_number(bar.turnover) or bar.turnover < 0):
        return "INVALID_TURNOVER"

    return None


def validate_and_clean_bars(bars: Sequence[PriceBar]) -> Tuple[List[PriceBar], ValidationReport]:
    """Validate OHLCV bars, reject invalid/duplicate entries, and sort ascending by UTC time."""
    report = ValidationReport(raw_count=len(bars))
    valid_with_dt: List[Tuple[datetime, PriceBar]] = []

    for bar in bars:
        reason = _validate_single_bar(bar)
        if reason is not None:
            report.record_rejection(reason)
            continue
        valid_with_dt.append((parse_utc(bar.timestamp), bar))

    valid_with_dt.sort(key=lambda pair: pair[0])

    clean: List[PriceBar] = []
    seen_timestamps: set[datetime] = set()
    for bar_dt, bar in valid_with_dt:
        if bar_dt in seen_timestamps:
            report.record_rejection("DUPLICATE_TIMESTAMP")
            continue
        seen_timestamps.add(bar_dt)
        if bar.volume == 0:
            report.zero_volume_count += 1
        clean.append(bar)

    report.clean_count = len(clean)
    return clean, report


def feature_columns(config: FeatureConfig) -> List[str]:
    """Return the canonical ordered list of engineered feature column names."""
    cols = ["simple_return_1d", "log_return_1d", "pct_change_1d", "volume_change_1d"]
    cols.extend(f"sma_{window}" for window in config.sma_windows)
    cols.extend(f"volatility_{window}" for window in config.volatility_windows)
    return cols


def _trailing_mean(values: Sequence[float], end_index: int, window: int) -> Optional[float]:
    if end_index + 1 < window:
        return None
    slice_vals = values[end_index - window + 1 : end_index + 1]
    return sum(slice_vals) / window


def _trailing_std(values: Sequence[Optional[float]], end_index: int, window: int) -> Optional[float]:
    if end_index + 1 < window:
        return None
    slice_vals = values[end_index - window + 1 : end_index + 1]
    if any(v is None for v in slice_vals):
        return None
    nums = [float(v) for v in slice_vals if v is not None]
    if len(nums) < 2:
        return None
    mean = sum(nums) / len(nums)
    variance = sum((x - mean) ** 2 for x in nums) / (len(nums) - 1)
    return math.sqrt(variance)


def compute_features(bars: Sequence[PriceBar], config: FeatureConfig) -> List[Dict[str, Any]]:
    """Compute strictly causal features for chronologically sorted OHLCV bars."""
    closes = [float(bar.close) for bar in bars]
    volumes = [int(bar.volume) for bar in bars]
    simple_returns: List[Optional[float]] = []
    rows: List[Dict[str, Any]] = []

    for idx, bar in enumerate(bars):
        if idx == 0:
            simple_ret: Optional[float] = None
            log_ret: Optional[float] = None
            pct_chg: Optional[float] = None
            vol_chg: Optional[float] = None
        else:
            prev_close = closes[idx - 1]
            prev_volume = volumes[idx - 1]
            simple_ret = (closes[idx] - prev_close) / prev_close
            log_ret = math.log(closes[idx] / prev_close)
            pct_chg = simple_ret * 100.0
            vol_chg = (volumes[idx] - prev_volume) / prev_volume if prev_volume > 0 else None

        simple_returns.append(simple_ret)

        row: Dict[str, Any] = {
            "symbol": bar.symbol,
            "timestamp": bar.timestamp,
            "close": closes[idx],
            "volume": volumes[idx],
            "zero_volume_flag": volumes[idx] == 0,
            "simple_return_1d": simple_ret,
            "log_return_1d": log_ret,
            "pct_change_1d": pct_chg,
            "volume_change_1d": vol_chg,
        }
        for window in config.sma_windows:
            row[f"sma_{window}"] = _trailing_mean(closes, idx, window)
        for window in config.volatility_windows:
            row[f"volatility_{window}"] = _trailing_std(simple_returns, idx, window)

        rows.append(row)

    return rows


def has_valid_features(row: Dict[str, Any], required_columns: Sequence[str]) -> bool:
    """Return True only when every required feature value is present and finite."""
    for col in required_columns:
        value = row.get(col)
        if value is None or not _is_finite_number(value):
            return False
    return True
