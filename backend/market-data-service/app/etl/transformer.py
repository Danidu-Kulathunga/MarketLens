from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import re
from typing import Any

from app.etl.schemas import NormalizedPriceRecord, RawPriceRecord, RejectedRecord
from app.providers.normalizer import normalize_symbol

# Common date string formats seen in CSE archives and CSV uploads
_DATE_FORMATS: tuple[str, ...] = (
    "%d-%b-%y",    # e.g. "2-Jan-23", "02-JAN-26"
    "%d-%b-%Y",    # e.g. "02-Jan-2026"
    "%Y-%m-%d",    # e.g. "2026-01-02"
    "%d/%m/%Y",    # e.g. "02/01/2026"
    "%m/%d/%Y",    # e.g. "01/02/2026"
    "%Y/%m/%d",    # e.g. "2026/01/02"
)

# Matches CSE quoted-securities dash format: "AAF-N-0000" -> "AAF.N0000"
_DASH_SYMBOL_RE = re.compile(r"^([A-Z0-9&-]+)-([A-Z])-(\d{1,4})$")


def _build_symbol_string(raw: RawPriceRecord) -> str:
    """Reconstruct canonical symbol string from raw_symbol + optional CSE main_type/sub_type."""
    if raw.raw_symbol is None or not str(raw.raw_symbol).strip():
        raise ValueError("Missing symbol")

    base = str(raw.raw_symbol).strip().upper()

    # Handle dash format like "AAF-N-0000" -> "AAF.N0000"
    dash_match = _DASH_SYMBOL_RE.match(base)
    if dash_match:
        company, main_t, sub_t = dash_match.groups()
        return f"{company}.{main_t}{sub_t.zfill(4)}"

    # Handle split CSE archive columns: COMPANY ID="AAF", MAIN TYPE="N", SUB TYPE="0" -> "AAF.N0000"
    if "." not in base and raw.main_type is not None and str(raw.main_type).strip():
        main_t = str(raw.main_type).strip().upper()
        sub_raw = "0" if raw.sub_type is None or str(raw.sub_type).strip() == "" else str(raw.sub_type).strip()
        # Excel often reads 0 as float 0.0 -> convert to int first
        try:
            sub_digits = str(int(float(sub_raw))).zfill(4)
        except ValueError:
            sub_digits = sub_raw.zfill(4)
        return f"{base}.{main_t}{sub_digits}"

    return base


def _parse_decimal(value: Any, field: str) -> Decimal:
    if value is None or str(value).strip() == "":
        raise ValueError(f"Missing required numeric field '{field}'")
    cleaned = str(value).strip().replace(",", "")
    try:
        return Decimal(cleaned)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid decimal for '{field}': {value!r}") from exc


def _parse_optional_decimal(value: Any, field: str) -> Decimal | None:
    if value is None or str(value).strip() == "":
        return None
    return _parse_decimal(value, field)


def _parse_int(value: Any, field: str) -> int:
    if value is None or str(value).strip() == "":
        return 0
    cleaned = str(value).strip().replace(",", "")
    try:
        dec = Decimal(cleaned)
        if dec != dec.to_integral_value():
            raise ValueError(f"Non-integer value for '{field}': {value!r}")
        return int(dec)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid integer for '{field}': {value!r}") from exc


def _parse_timestamp_utc(value: Any) -> datetime:
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ValueError("Missing timestamp")

    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=timezone.utc)

    if isinstance(value, (int, float)):
        ts = value / 1000.0 if value > 1e12 else float(value)
        return datetime.fromtimestamp(ts, tz=timezone.utc)

    text = str(value).strip()
    # Try ISO 8601 first
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    except ValueError:
        pass

    # Try known CSE / spreadsheet date formats
    for fmt in _DATE_FORMATS:
        try:
            dt = datetime.strptime(text, fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    raise ValueError(f"Unparseable timestamp: {value!r}")


class MarketDataTransformer:
    """
    Transform & Normalize stage: converts RawPriceRecord items into clean
    NormalizedPriceRecord items, capturing any parsing failures as RejectedRecord.
    """

    def transform_one(self, raw: RawPriceRecord) -> tuple[NormalizedPriceRecord | None, RejectedRecord | None]:
        try:
            symbol_str = _build_symbol_string(raw)
            norm = normalize_symbol(symbol_str, exchange_hint=raw.exchange_hint)
        except ValueError as exc:
            return None, self._reject(raw, "INVALID_SYMBOL", str(exc))

        try:
            ts = _parse_timestamp_utc(raw.timestamp)
        except ValueError as exc:
            return None, self._reject(raw, "INVALID_TIMESTAMP", str(exc))

        try:
            open_p = _parse_decimal(raw.open, "open")
            high_p = _parse_decimal(raw.high, "high")
            low_p = _parse_decimal(raw.low, "low")
            close_p = _parse_decimal(raw.close, "close")
            volume = _parse_int(raw.volume, "volume")
            turnover = _parse_optional_decimal(raw.turnover, "turnover")
        except ValueError as exc:
            return None, self._reject(raw, "INVALID_NUMBER", str(exc))

        # Enforce canonical TimescaleDB source provenance rule ("cse" vs "global")
        canonical_source = "cse" if norm.is_cse else (raw.source or "global")

        record = NormalizedPriceRecord(
            symbol=norm.symbol,
            ticker=norm.ticker,
            exchange=norm.exchange,
            timestamp=ts,
            interval=raw.interval or "1d",
            source=canonical_source,
            provider_code=raw.provider_code,
            open=open_p,
            high=high_p,
            low=low_p,
            close=close_p,
            volume=volume,
            turnover=turnover,
        )
        return record, None

    def transform_batch(
        self, raw_records: list[RawPriceRecord]
    ) -> tuple[list[NormalizedPriceRecord], list[RejectedRecord]]:
        transformed: list[NormalizedPriceRecord] = []
        rejected: list[RejectedRecord] = []
        for raw in raw_records:
            rec, err = self.transform_one(raw)
            if err is not None:
                rejected.append(err)
            elif rec is not None:
                transformed.append(rec)
        return transformed, rejected

    @staticmethod
    def _reject(raw: RawPriceRecord, rule: str, reason: str) -> RejectedRecord:
        return RejectedRecord(
            stage="transform",
            rule=rule,
            reason=reason,
            raw_symbol=str(raw.raw_symbol) if raw.raw_symbol is not None else None,
            timestamp=str(raw.timestamp) if raw.timestamp is not None else None,
            origin_file=raw.origin_file,
            row_number=raw.row_number,
            raw_payload=raw.model_dump(mode="json"),
        )
