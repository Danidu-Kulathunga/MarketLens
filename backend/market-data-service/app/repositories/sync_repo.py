from datetime import datetime, timezone
import uuid

from sqlalchemy.orm import Session

from app.models import MarketSyncRecord


class SyncRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create_sync(self, source_code: str) -> MarketSyncRecord:
        record = MarketSyncRecord(source_code=source_code, status="RUNNING")
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

    def finish_sync(
        self,
        sync_id: uuid.UUID,
        status: str,
        fetched: int,
        loaded: int,
        rejected: int,
        error_message: str | None = None,
    ) -> MarketSyncRecord | None:
        record = self.db.get(MarketSyncRecord, sync_id)
        if record is None:
            return None

        record.status = status
        record.records_fetched = fetched
        record.records_loaded = loaded
        record.records_rejected = rejected
        record.completed_at = datetime.now(timezone.utc)
        record.error_message = error_message

        self.db.commit()
        self.db.refresh(record)
        return record