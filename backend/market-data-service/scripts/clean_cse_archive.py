"""
Phase 1 CSE Archive Cleaner & Organizer (Bronze -> Silver).

Reads the raw untouched files in `2026 Q2 Data/`, runs them through the exact same
MarketLens ETL stages (FileExtractor -> MarketDataTransformer -> MarketDataValidator),
and outputs clean, organized canonical CSVs into `data/cse/`:
  - data/cse/instruments_clean.csv
  - data/cse/prices_daily_clean.csv
  - data/cse/rejected_rows.csv

Usage (from backend/market-data-service):
    .venv\\Scripts\\python scripts\\clean_cse_archive.py
    .venv\\Scripts\\python scripts\\clean_cse_archive.py --only-recent   # 2021-2026 only (fast)
"""
import argparse
from collections import Counter
import csv
from pathlib import Path
import sys

import xlrd

# Ensure `app` package is importable when invoked as a script
SERVICE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = SERVICE_ROOT.parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.etl.extractor import FileExtractor
from app.etl.schemas import NormalizedPriceRecord, RejectedRecord
from app.etl.transformer import MarketDataTransformer, _DASH_SYMBOL_RE
from app.etl.validator import MarketDataValidator
from app.providers.normalizer import normalize_symbol


def clean_instruments(raw_dir: Path, out_path: Path) -> set[str]:
    """Extract and normalize quoted CSE securities into data/cse/instruments_clean.csv."""
    src = raw_dir / "16 List of Quoted Securities And Issued Quantity.xls"
    if not src.exists():
        print(f"[WARN] Instruments file not found: {src}")
        return set()

    wb = xlrd.open_workbook(str(src))
    sheet = wb.sheet_by_index(0)

    instruments: dict[str, dict[str, str]] = {}
    header_found = False

    for r in range(sheet.nrows):
        cells = [str(sheet.cell_value(r, c)).strip() for c in range(min(4, sheet.ncols))]
        if not header_found:
            if cells and cells[0].upper() == "SECURITY ID":
                header_found = True
            continue

        sec_id, name, _qty, isin = (cells + ["", "", "", ""])[:4]
        if not sec_id:
            continue

        m = _DASH_SYMBOL_RE.match(sec_id.upper())
        canonical_raw = f"{m.group(1)}.{m.group(2)}{m.group(3).zfill(4)}" if m else sec_id
        try:
            norm = normalize_symbol(canonical_raw, exchange_hint="CSE")
        except ValueError:
            continue

        instruments[norm.symbol] = {
            "symbol": norm.symbol,
            "ticker": norm.ticker,
            "name": " ".join(name.split()) or norm.symbol,
            "asset_class": "EQUITY",
            "exchange": "CSE",
            "currency": "LKR",
            "isin": isin,
        }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["symbol", "ticker", "name", "asset_class", "exchange", "currency", "isin"]
        )
        writer.writeheader()
        for sym in sorted(instruments):
            writer.writerow(instruments[sym])

    print(f"[OK] Wrote {len(instruments):,} clean instruments -> {out_path}")
    return set(instruments.keys())


def clean_daily_prices(raw_dir: Path, out_dir: Path, *, only_recent: bool = False) -> None:
    """Clean historical daily price archives using the MarketLens ETL stages."""
    extractor = FileExtractor()
    transformer = MarketDataTransformer()
    validator = MarketDataValidator(known_symbols=None)

    archive_files: list[Path] = []
    if not only_recent:
        for name in (
            "30Daily Shares Price List - 1991-2000.zip",
            "31Daily Shares Price List -2001-2010.zip",
            "32Daily Shares Price List -2011-2020.zip",
        ):
            p = raw_dir / name
            if p.exists():
                archive_files.append(p)

    # Note: 33Daily...2021-2025.zip and 40Daily...2021-2025.zip are duplicates; use 33Daily + 32 2026 Data.xls
    for name in ("33Daily Shares Price List -2021-2025.zip", "32 2026 Data.xls"):
        p = raw_dir / name
        if p.exists():
            archive_files.append(p)

    deduped_bars: dict[tuple[str, str], NormalizedPriceRecord] = {}
    all_rejected: list[RejectedRecord] = []
    total_raw = 0

    for path in archive_files:
        print(f"Processing {path.name}...")
        raw_rows = extractor.extract_file(path, source="cse", provider_code="csv_upload", exchange_hint="CSE")
        total_raw += len(raw_rows)

        normalized, transform_rej = transformer.transform_batch(raw_rows)
        valid, validate_rej = validator.validate_batch(normalized)

        all_rejected.extend(transform_rej)
        all_rejected.extend(validate_rej)

        for bar in valid:
            key = (bar.symbol, bar.timestamp.isoformat())
            deduped_bars[key] = bar

    out_dir.mkdir(parents=True, exist_ok=True)
    prices_out = out_dir / "prices_daily_clean.csv"
    with prices_out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["symbol", "timestamp", "interval", "source", "open", "high", "low", "close", "volume", "turnover"])
        for key in sorted(deduped_bars):
            b = deduped_bars[key]
            writer.writerow([
                b.symbol,
                b.timestamp.isoformat(),
                b.interval,
                b.source,
                str(b.open),
                str(b.high),
                str(b.low),
                str(b.close),
                b.volume,
                str(b.turnover) if b.turnover is not None else "",
            ])

    rejected_out = out_dir / "rejected_rows.csv"
    with rejected_out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["stage", "rule", "raw_symbol", "timestamp", "origin_file", "row_number", "reason"])
        for r in all_rejected:
            writer.writerow([r.stage, r.rule, r.raw_symbol or "", r.timestamp or "", r.origin_file or "", r.row_number or "", r.reason])

    rule_counts = Counter(r.rule for r in all_rejected)
    print("\n=== CSE Archive Cleaning Summary ===")
    print(f"  Raw rows extracted : {total_raw:,}")
    print(f"  Clean unique bars  : {len(deduped_bars):,} -> {prices_out}")
    print(f"  Rejected rows      : {len(all_rejected):,} -> {rejected_out}")
    if rule_counts:
        print("  Rejections by rule :")
        for rule, count in rule_counts.most_common():
            print(f"    - {rule}: {count:,}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean and organize raw CSE 2026 Q2 Data into canonical CSVs.")
    parser.add_argument("--raw-dir", type=Path, default=REPO_ROOT / "2026 Q2 Data")
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "data" / "cse")
    parser.add_argument("--only-recent", action="store_true", help="Process 2021-2026 files only (faster)")
    args = parser.parse_args()

    clean_instruments(args.raw_dir, args.out_dir / "instruments_clean.csv")
    clean_daily_prices(args.raw_dir, args.out_dir, only_recent=args.only_recent)


if __name__ == "__main__":
    main()
