import logging
import uuid

from app.etl.schemas import NormalizedPriceRecord, RejectedRecord
from app.repositories.instrument_repo import InstrumentRepository
from app.repositories.price_repo import HistoricalPriceRepository

logger = logging.getLogger(__name__)


class MarketDataLoader:
    """
    Load stage: resolves canonical symbols -> instrument_id, logs rejected records,
    deduplicates within each batch, and upserts idempotently into TimescaleDB.
    """

    def __init__(
        self,
        instrument_repo: InstrumentRepository,
        price_repo: HistoricalPriceRepository,
        *,
        batch_size: int = 1000,
    ) -> None:
        self._instrument_repo = instrument_repo
        self._price_repo = price_repo
        self._batch_size = batch_size

    def log_rejections(self, rejected: list[RejectedRecord]) -> None:
        """Log every rejected row with its rule and reason (never reaches analytics tables)."""
        for item in rejected:
            logger.warning(
                "ETL rejected [%s/%s] symbol=%s ts=%s file=%s row=%s reason=%s",
                item.stage,
                item.rule,
                item.raw_symbol,
                item.timestamp,
                item.origin_file,
                item.row_number,
                item.reason,
            )

    def load(
        self, valid_records: list[NormalizedPriceRecord]
    ) -> tuple[int, list[RejectedRecord]]:
        """
        Upsert valid normalized candles into historical_prices.
        Returns (loaded_count, extra_rejected_for_unknown_symbols).
        """
        if not valid_records:
            return 0, []

        # Build an in-memory symbol -> instrument_id cache for fast lookup
        symbol_to_id: dict[str, uuid.UUID] = {
            inst.symbol.upper(): inst.id for inst in self._instrument_repo.list_active()
        }

        extra_rejected: list[RejectedRecord] = []
        # Deduplicate by composite PK (instrument_id, timestamp, interval, source) so
        # PostgreSQL INSERT ... ON CONFLICT DO UPDATE never hits a duplicate key inside one batch
        deduped_rows: dict[tuple[uuid.UUID, object, str, str], dict] = {}

        for rec in valid_records:
            inst_id = symbol_to_id.get(rec.symbol.upper())
            if inst_id is None:
                inst = self._instrument_repo.get_by_symbol(rec.symbol)
                if inst is not None:
                    inst_id = inst.id
                    symbol_to_id[rec.symbol.upper()] = inst_id

            if inst_id is None:
                extra_rejected.append(
                    RejectedRecord(
                        stage="validate",
                        rule="UNKNOWN_SYMBOL",
                        reason=f"Symbol '{rec.symbol}' not found in instruments table",
                        raw_symbol=rec.symbol,
                        timestamp=rec.timestamp.isoformat(),
                        raw_payload=rec.model_dump(mode="json"),
                    )
                )
                continue

            pk = (inst_id, rec.timestamp, rec.interval, rec.source)
            deduped_rows[pk] = {
                "instrument_id": inst_id,
                "timestamp": rec.timestamp,
                "interval": rec.interval,
                "source": rec.source,
                "open": rec.open,
                "high": rec.high,
                "low": rec.low,
                "close": rec.close,
                "volume": rec.volume,
                "turnover": rec.turnover,
            }

        if extra_rejected:
            self.log_rejections(extra_rejected)

        rows_to_upsert = list(deduped_rows.values())
        total_loaded = 0
        for i in range(0, len(rows_to_upsert), self._batch_size):
            chunk = rows_to_upsert[i : i + self._batch_size]
            total_loaded += self._price_repo.upsert_bars(chunk)

        return total_loaded, extra_rejected
