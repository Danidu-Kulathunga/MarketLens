"""
Manual CLI trigger to run the MarketLens ETL pipeline (API sync or local file sync).

Examples (from backend/market-data-service):
    .venv\\Scripts\\python scripts\\run_sync.py --symbols COMB.N0000 JKH.N0000 --mode quotes
    .venv\\Scripts\\python scripts\\run_sync.py --symbols COMB.N0000 --mode history
    .venv\\Scripts\\python scripts\\run_sync.py --file ..\\..\\data\\cse\\prices_daily_clean.csv
"""
import argparse
from datetime import date
from pathlib import Path
import sys

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.db import SessionLocal
from app.etl.pipeline import MarketDataPipeline
from app.providers.router import MarketDataRouter
from app.repositories.instrument_repo import InstrumentRepository
from app.repositories.price_repo import HistoricalPriceRepository
from app.repositories.sync_repo import SyncRepository


def main() -> None:
    parser = argparse.ArgumentParser(description="Manually trigger MarketLens market-data ETL sync.")
    parser.add_argument("--symbols", nargs="*", help="List of symbols to sync (omit for full CSE batch)")
    parser.add_argument("--mode", choices=["quotes", "history"], default="quotes")
    parser.add_argument("--start", type=date.fromisoformat, default=None, help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=date.fromisoformat, default=None, help="End date (YYYY-MM-DD)")
    parser.add_argument("--interval", default="1d")
    parser.add_argument("--file", type=Path, default=None, help="Path to CSV/XLS/XLSX/ZIP file to ingest")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        pipeline = MarketDataPipeline(
            instrument_repo=InstrumentRepository(db),
            price_repo=HistoricalPriceRepository(db),
            sync_repo=SyncRepository(db),
            router=MarketDataRouter(),
        )
        if args.file is not None:
            summary, rejected = pipeline.run_file_sync(args.file, interval=args.interval)
        else:
            summary, rejected = pipeline.run_api_sync(
                symbols=args.symbols or None,
                mode=args.mode,
                start=args.start,
                end=args.end,
                interval=args.interval,
            )
        print(summary.model_dump_json(indent=2))
        if rejected:
            print(f"Rejected sample (first 5 of {len(rejected)}):")
            for item in rejected[:5]:
                print(f"  - [{item.rule}] {item.raw_symbol}: {item.reason}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
