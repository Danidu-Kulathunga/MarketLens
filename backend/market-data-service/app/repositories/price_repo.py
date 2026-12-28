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