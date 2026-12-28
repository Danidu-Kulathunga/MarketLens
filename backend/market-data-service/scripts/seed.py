"""Idempotent seed script for MarketLens Market Data Service (CSE sample data)."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import random
import sys

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

# Ensure `backend/market-data-service` is on sys.path when run as `python scripts/seed.py`
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import SessionLocal
from app.models import Instrument, MarketDataSource
from app.repositories import HistoricalPriceRepository, SyncRepository

SOURCES = [
    {"code": "CSE_FEED", "name": "Colombo Stock Exchange Feed", "source_type": "API", "is_active": True},
    {"code": "TWELVE_DATA", "name": "Twelve Data Market API", "source_type": "API", "is_active": True},
    {"code": "CSV_IMPORT", "name": "Manual CSV Upload Pipeline", "source_type": "FILE_UPLOAD", "is_active": True},
]

INSTRUMENTS = [
    {"symbol": "ASPI", "ticker": "ASPI", "name": "All Share Price Index", "asset_class": "INDEX", "sector": "Index"},
    {"symbol": "SP_SL20", "ticker": "S&P SL20", "name": "S&P Sri Lanka 20 Index", "asset_class": "INDEX", "sector": "Index"},
    {"symbol": "JKH.N0000", "ticker": "JKH", "name": "John Keells Holdings PLC", "asset_class": "EQUITY", "sector": "Capital Goods"},
    {"symbol": "COMB.N0000", "ticker": "COMB", "name": "Commercial Bank of Ceylon PLC", "asset_class": "EQUITY", "sector": "Banking"},
    {"symbol": "SAMP.N0000", "ticker": "SAMP", "name": "Sampath Bank PLC", "asset_class": "EQUITY", "sector": "Banking"},
    {"symbol": "HNB.N0000", "ticker": "HNB", "name": "Hatton National Bank PLC", "asset_class": "EQUITY", "sector": "Banking"},
    {"symbol": "DIAL.N0000", "ticker": "DIAL", "name": "Dialog Axiata PLC", "asset_class": "EQUITY", "sector": "Telecommunications"},
    {"symbol": "CTC.N0000", "ticker": "CTC", "name": "Ceylon Tobacco Company PLC", "asset_class": "EQUITY", "sector": "Food Beverage & Tobacco"},
    {"symbol": "LOLC.N0000", "ticker": "LOLC", "name": "LOLC Holdings PLC", "asset_class": "EQUITY", "sector": "Diversified Financials"},
    {"symbol": "LOFC.N0000", "ticker": "LOFC", "name": "LOLC Finance PLC", "asset_class": "EQUITY", "sector": "Diversified Financials"},
    {"symbol": "MELS.N0000", "ticker": "MELS", "name": "Melstacorp PLC", "asset_class": "EQUITY", "sector": "Food Beverage & Tobacco"},
    {"symbol": "HHL.N0000", "ticker": "HHL", "name": "Hemas Holdings PLC", "asset_class": "EQUITY", "sector": "Capital Goods"},
    {"symbol": "HAYL.N0000", "ticker": "HAYL", "name": "Hayleys PLC", "asset_class": "EQUITY", "sector": "Capital Goods"},
    {"symbol": "DIST.N0000", "ticker": "DIST", "name": "Distilleries Company of Sri Lanka PLC", "asset_class": "EQUITY", "sector": "Food Beverage & Tobacco"},
    {"symbol": "VONE.N0000", "ticker": "VONE", "name": "Vallibel One PLC", "asset_class": "EQUITY", "sector": "Capital Goods"},
]

# Symbols that receive >= 1 year of daily (1d) OHLCV bars: (symbol, starting_price_lkr)
HISTORY_TARGETS = [
    ("JKH.N0000", 190.0),
    ("COMB.N0000", 105.0),
    ("DIAL.N0000", 11.5),
    ("ASPI", 11800.0),
]


def _money(value: float) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def generate_daily_bars(instrument_id, start_price: float, days: int = 370) -> list[dict]:
    """Generate >= 1 year of deterministic, constraint-valid weekday OHLCV bars."""
    rng = random.Random(f"marketlens-{instrument_id}")
    today_utc = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    start_day = today_utc - timedelta(days=days)

    bars: list[dict] = []
    price = start_price

    for offset in range(days + 1):
        bar_time = start_day + timedelta(days=offset)
        # Skip Saturday (5) and Sunday (6) to mimic real CSE trading days
        if bar_time.weekday() >= 5:
            continue

        open_p = max(1.0, price * (1 + rng.uniform(-0.012, 0.012)))
        close_p = max(1.0, open_p * (1 + rng.uniform(-0.025, 0.025)))
        high_p = max(open_p, close_p) * (1 + rng.uniform(0.0, 0.015))
        low_p = max(0.5, min(open_p, close_p) * (1 - rng.uniform(0.0, 0.015)))
        volume = rng.randint(25_000, 1_500_000)
        turnover = close_p * volume

        bars.append(
            {
                "instrument_id": instrument_id,
                "timestamp": bar_time,
                "interval": "1d",
                "source": "CSE_FEED",
                "open": _money(open_p),
                "high": _money(high_p),
                "low": _money(low_p),
                "close": _money(close_p),
                "volume": volume,
                "turnover": _money(turnover),
            }
        )
        price = close_p

    return bars


def seed() -> None:
    with SessionLocal() as db:
        # 1. Seed market_data_sources (idempotent)
        db.execute(
            insert(MarketDataSource)
            .values(SOURCES)
            .on_conflict_do_nothing(index_elements=["code"])
        )
        # 2. Seed instruments (idempotent)
        db.execute(
            insert(Instrument)
            .values(INSTRUMENTS)
            .on_conflict_do_nothing(index_elements=["symbol"])
        )
        db.commit()

        # 3. Seed >= 1 year of daily bars for HISTORY_TARGETS via repositories
        price_repo = HistoricalPriceRepository(db)
        sync_repo = SyncRepository(db)
        sync_record = sync_repo.create_sync("CSE_FEED")

        total_bars = 0
        try:
            for symbol, start_price in HISTORY_TARGETS:
                inst = db.scalar(select(Instrument).where(Instrument.symbol == symbol))
                if inst is None:
                    continue
                bars = generate_daily_bars(inst.id, start_price)
                price_repo.upsert_bars(bars)
                total_bars += len(bars)

            sync_repo.finish_sync(
                sync_id=sync_record.id,
                status="COMPLETED",
                fetched=total_bars,
                loaded=total_bars,
                rejected=0,
            )
            print(f"Seed complete: {len(SOURCES)} sources, {len(INSTRUMENTS)} instruments, {total_bars} daily bars.")
        except Exception as exc:
            sync_repo.finish_sync(
                sync_id=sync_record.id,
                status="FAILED",
                fetched=total_bars,
                loaded=0,
                rejected=total_bars,
                error_message=str(exc),
            )
            raise


if __name__ == "__main__":
    seed()