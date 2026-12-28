from datetime import datetime
import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import HistoricalPrice


class HistoricalPriceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_latest_bar(
        self, instrument_id: uuid.UUID, interval: str = "1d"
    ) -> HistoricalPrice | None:
        stmt = (
            select(HistoricalPrice)
            .where(
                HistoricalPrice.instrument_id == instrument_id,
                HistoricalPrice.interval == interval,
            )
            .order_by(HistoricalPrice.timestamp.desc())
            .limit(1)
        )
        return self.db.scalar(stmt)

    def get_history(
        self,
        instrument_id: uuid.UUID,
        interval: str = "1d",
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 100,
    ) -> list[HistoricalPrice]:
        stmt = select(HistoricalPrice).where(
            HistoricalPrice.instrument_id == instrument_id,
            HistoricalPrice.interval == interval,
        )
        if start_date is not None:
            stmt = stmt.where(HistoricalPrice.timestamp >= start_date)
        if end_date is not None:
            stmt = stmt.where(HistoricalPrice.timestamp <= end_date)

        stmt = stmt.order_by(HistoricalPrice.timestamp.desc()).limit(limit)
        return list(self.db.scalars(stmt))

    def upsert_bars(self, bars: list[dict]) -> int:
        if not bars:
            return 0

        stmt = insert(HistoricalPrice).values(bars)
        stmt = stmt.on_conflict_do_update(
            index_elements=["instrument_id", "timestamp", "interval", "source"],
            set_={
                "open": stmt.excluded.open,
                "high": stmt.excluded.high,
                "low": stmt.excluded.low,
                "close": stmt.excluded.close,
                "volume": stmt.excluded.volume,
                "turnover": stmt.excluded.turnover,
            },
        )
        result = self.db.execute(stmt)
        self.db.commit()
        return result.rowcount if result.rowcount is not None else len(bars)

    def get_range_daily(
        self,
        instrument_id: uuid.UUID,
        start_date: datetime,
        end_date: datetime,
    ) -> list[dict]:
        """Fetch daily OHLCV bars in ascending chronological order using the (instrument_id, timestamp) index."""
        stmt = (
            select(HistoricalPrice)
            .where(
                HistoricalPrice.instrument_id == instrument_id,
                HistoricalPrice.interval == "1d",
                HistoricalPrice.timestamp >= start_date,
                HistoricalPrice.timestamp <= end_date,
            )
            .order_by(HistoricalPrice.timestamp.asc())
        )
        rows = list(self.db.scalars(stmt))
        return [
            {
                "timestamp": r.timestamp,
                "open": r.open,
                "high": r.high,
                "low": r.low,
                "close": r.close,
                "volume": r.volume,
                "turnover": r.turnover,
            }
            for r in rows
        ]

    def get_aggregated_history(
        self,
        instrument_id: uuid.UUID,
        bucket_width: str,
        start_date: datetime,
        end_date: datetime,
    ) -> list[dict]:
        """
        Aggregate daily bars into weekly ('1 week') or monthly ('1 month') OHLCV candles
        using TimescaleDB time_bucket(), first(), and last().
        """
        if bucket_width not in ("1 week", "1 month"):
            raise ValueError(f"Unsupported TimescaleDB bucket width: {bucket_width!r}")

        sql = text(
            f"""
            SELECT
                time_bucket('{bucket_width}', timestamp) AS bucket,
                first(open, timestamp)  AS open,
                MAX(high)               AS high,
                MIN(low)                AS low,
                last(close, timestamp)  AS close,
                SUM(volume)             AS volume,
                SUM(turnover)           AS turnover
            FROM historical_prices
            WHERE instrument_id = :instrument_id
              AND interval = '1d'
              AND timestamp >= :start_date
              AND timestamp <= :end_date
            GROUP BY bucket
            ORDER BY bucket ASC
            """
        )
        rows = self.db.execute(
            sql,
            {
                "instrument_id": instrument_id,
                "start_date": start_date,
                "end_date": end_date,
            },
        ).mappings()

        return [
            {
                "timestamp": row["bucket"],
                "open": row["open"],
                "high": row["high"],
                "low": row["low"],
                "close": row["close"],
                "volume": int(row["volume"] or 0),
                "turnover": row["turnover"],
            }
            for row in rows
        ]