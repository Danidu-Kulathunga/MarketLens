"""Single-command reproducible runner for the M5-07 feature & split pipeline.

Example:
    python -m app.prediction.run_pipeline --source fixture
    python -m app.prediction.run_pipeline --source api --base-url http://localhost:8001
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

from app.prediction.data_source import FeatureConfig, load_config, load_history_for_symbols
from app.prediction.features import feature_columns
from app.prediction.inference.features import build_inference_features
from app.prediction.training.dataset import build_training_dataset, time_based_split


def _date_range(rows: list[dict[str, Any]]) -> Dict[str, Optional[str]]:
    if not rows:
        return {"start": None, "end": None}
    return {"start": rows[0]["timestamp"], "end": rows[-1]["timestamp"]}


def run_pipeline(
    config: FeatureConfig,
    source: str = "fixture",
    base_url: str = "http://localhost:8001",
    token: Optional[str] = None,
) -> Dict[str, Any]:
    """Run data loading, validation, feature generation, split, and inference check."""
    history_by_symbol = load_history_for_symbols(
        symbols=config.symbols,
        start_date=config.start_date,
        end_date=config.end_date,
        config=config,
        source=source,
        base_url=base_url,
        token=token,
    )

    symbols_summary: Dict[str, Any] = {}
    for symbol, bars in history_by_symbol.items():
        labeled_rows, report = build_training_dataset(bars, config)
        split = time_based_split(
            labeled_rows,
            train_ratio=config.split.train_ratio,
            val_ratio=config.split.val_ratio,
            test_ratio=config.split.test_ratio,
            purge_gap=config.split.purge_gap,
        )
        inference_payload = build_inference_features(bars, config)
        symbols_summary[symbol] = {
            "validation": asdict(report),
            "labeled_rows": len(labeled_rows),
            "splits": {
                "train": {"count": len(split.train), **_date_range(split.train)},
                "val": {"count": len(split.val), **_date_range(split.val)},
                "test": {"count": len(split.test), **_date_range(split.test)},
                "purge_gap": split.purge_gap,
            },
            "inference_ready": True,
            "inference_as_of": inference_payload["timestamp"],
        }

    return {
        "config_version": config.config_version,
        "seed": config.seed,
        "source": source,
        "interval": config.interval,
        "horizon_days": config.horizon_days,
        "feature_columns": feature_columns(config),
        "future_indicators_pending_m1": config.future_indicators,
        "symbols": symbols_summary,
    }


def _parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="MarketLens M5-07 feature engineering pipeline")
    parser.add_argument("--config", default=None, help="Path to versioned feature config JSON")
    parser.add_argument("--source", choices=["fixture", "api"], default="fixture")
    parser.add_argument(
        "--base-url",
        default=os.getenv("MARKET_SERVICE_URL", "http://localhost:8001"),
        help="Base URL of Member 1 market-data-service",
    )
    parser.add_argument(
        "--token",
        default=os.getenv("MARKETLENS_API_TOKEN"),
        help="Bearer JWT for M1 API (never logged or saved)",
    )
    parser.add_argument("--output", default=None, help="Optional output path for JSON summary")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = _parse_args(argv)
    config = load_config(args.config)
    summary = run_pipeline(
        config=config,
        source=args.source,
        base_url=args.base_url,
        token=args.token,
    )
    rendered = json.dumps(summary, indent=2)
    if args.output:
        Path(args.output).write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
