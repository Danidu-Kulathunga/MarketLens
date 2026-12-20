from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import Instrument


class InstrumentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_symbol(self, symbol: str) -> Instrument | None:
        normalized = symbol.strip().upper()
        stmt = select(Instrument).where(
            Instrument.is_active.is_(True),
            or_(
                func.upper(Instrument.symbol) == normalized,
                func.upper(Instrument.ticker) == normalized,
            ),
        )
        return self.db.scalar(stmt)

    def search(self, query: str, limit: int = 10, offset: int = 0) -> tuple[list[Instrument], int]:
        pattern = f"%{query.strip()}%"
        base_filter = (
            Instrument.is_active.is_(True),
            or_(
                Instrument.symbol.ilike(pattern),
                Instrument.ticker.ilike(pattern),
                Instrument.name.ilike(pattern),
            ),
        )
        total = self.db.scalar(select(func.count()).select_from(Instrument).where(*base_filter)) or 0
        items = list(
            self.db.scalars(
                select(Instrument)
                .where(*base_filter)
                .order_by(Instrument.symbol.asc())
                .limit(limit)
                .offset(offset)
            )
        )
        return items, total

    def list_active(self) -> list[Instrument]:
        stmt = select(Instrument).where(Instrument.is_active.is_(True)).order_by(Instrument.symbol.asc())
        return list(self.db.scalars(stmt))