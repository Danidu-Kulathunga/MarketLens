from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.etl.schemas import NormalizedPriceRecord, RejectedRecord

_MIN_VALID_TIMESTAMP = datetime(1980, 1, 1, tzinfo=timezone.utc)


class MarketDataValidator:
    """
    Validate stage: enforces financial data-quality rules on NormalizedPriceRecord items
    before any row is allowed to reach TimescaleDB analytics tables.

    Rules checked:
      1. Timestamp bounds (not before 1980 and not in the future)
      2. Positive OHLC prices (open, high, low, close > 0)
      3. Non-negative volume and turnover (volume >= 0, turnover >= 0)
      4. Valid OHLC relationships (low <= open/close <= high and low <= high)
      5. Known symbol check (when known_symbols catalog is provided)
    """

    def __init__(
        self,
        *,
        known_symbols: set[str] | None = None,
        now_utc: datetime | None = None,
    ) -> None:
        self._known_symbols = {s.upper() for s in known_symbols} if known_symbols is not None else None
        self._now_utc = now_utc

    def validate_one(self, record: NormalizedPriceRecord) -> RejectedRecord | None:
        now = self._now_utc or datetime.now(timezone.utc)
        max_allowed_ts = now + timedelta(days=1)

        # 1. Timestamp sanity
        if record.timestamp < _MIN_VALID_TIMESTAMP or record.timestamp > max_allowed_ts:
            return self._reject(
                record,
                "INVALID_TIMESTAMP",
                f"Timestamp {record.timestamp.isoformat()} is out of valid range",
            )

        # 2. Positive prices
        if (
            record.open <= Decimal("0")
            or record.high <= Decimal("0")
            or record.low <= Decimal("0")
            or record.close <= Decimal("0")
        ):
            return self._reject(
                record,
                "INVALID_PRICE",
                f"All OHLC prices must be > 0 (got O={record.open}, H={record.high}, L={record.low}, C={record.close})",
            )

        # 3. Non-negative volume & turnover
        if record.volume < 0:
            return self._reject(
                record,
                "INVALID_VOLUME",
                f"Volume must be >= 0 (got {record.volume})",
            )
        if record.turnover is not None and record.turnover < Decimal("0"):
            return self._reject(
                record,
                "INVALID_TURNOVER",
                f"Turnover must be >= 0 (got {record.turnover})",
            )

        # 4. OHLC structural integrity
        if record.high < record.low:
            return self._reject(
                record,
                "INVALID_OHLC",
                f"High ({record.high}) is less than Low ({record.low})",
            )
        if record.high < record.open or record.high < record.close:
            return self._reject(
                record,
                "INVALID_OHLC",
                f"High ({record.high}) must be >= Open ({record.open}) and Close ({record.close})",
            )
        if record.low > record.open or record.low > record.close:
            return self._reject(
                record,
                "INVALID_OHLC",
                f"Low ({record.low}) must be <= Open ({record.open}) and Close ({record.close})",
            )

        # 5. Catalog / unknown symbol check
        if self._known_symbols is not None and record.symbol.upper() not in self._known_symbols:
            return self._reject(
                record,
                "UNKNOWN_SYMBOL",
                f"Symbol '{record.symbol}' is not registered in the instruments catalog",
            )

        return None

    def validate_batch(
        self, records: list[NormalizedPriceRecord]
    ) -> tuple[list[NormalizedPriceRecord], list[RejectedRecord]]:
        valid: list[NormalizedPriceRecord] = []
        rejected: list[RejectedRecord] = []
        for rec in records:
            err = self.validate_one(rec)
            if err is not None:
                rejected.append(err)
            else:
                valid.append(rec)
        return valid, rejected

    @staticmethod
    def _reject(record: NormalizedPriceRecord, rule: str, reason: str) -> RejectedRecord:
        return RejectedRecord(
            stage="validate",
            rule=rule,
            reason=reason,
            raw_symbol=record.symbol,
            timestamp=record.timestamp.isoformat(),
            raw_payload=record.model_dump(mode="json"),
        )
