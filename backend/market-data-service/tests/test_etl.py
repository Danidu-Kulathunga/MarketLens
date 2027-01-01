from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import uuid

import pytest

from app.etl.extractor import FileExtractor
from app.etl.pipeline import MarketDataPipeline
from app.etl.schemas import NormalizedPriceRecord, RawPriceRecord
from app.etl.transformer import MarketDataTransformer
from app.etl.validator import MarketDataValidator

FIXED_NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


def _valid_normalized(**overrides) -> NormalizedPriceRecord:
    defaults = {
        "symbol": "COMB.N0000",
        "ticker": "COMB",
        "exchange": "CSE",
        "timestamp": datetime(2026, 11, 20, 0, 0, tzinfo=timezone.utc),
        "interval": "1d",
        "source": "cse",
        "provider_code": "cse_primary",
        "open": Decimal("119.00"),
        "high": Decimal("121.00"),
        "low": Decimal("118.50"),
        "close": Decimal("120.50"),
        "volume": 5000,
        "turnover": Decimal("602500.00"),
    }
    defaults.update(overrides)
    return NormalizedPriceRecord(**defaults)


# --- 1. Unit Tests: Transform & Normalize Stage ---


def test_transform_cse_archive_csv_cleans_headers_symbols_commas_and_dates():
    sample_csv = (
        '"DAILY HIGH, LOW AND CLOSING PRICES 2023",,,,,,,,,,\n'
        ',,,,,,,,,,\n'
        'COMPANY ID,  MAIN TYPE  ,SUB TYPE, SHORT NAME ,TRADING DATE, PRICE HIGH (Rs.), PRICE LOW (Rs.),CLOSE PRICE (Rs.),OPEN PRICE (Rs.),SHARE VOLUME (No.),TURNOVER (Rs.)\n'
        'AAF,N,0,ASIA ASSET,3-Jan-23,7.90,7.50,7.70,7.90,"10,261","78,909.90"\n'
        'COMB,X,0000,COMMERCIAL BANK,02-JAN-26,   103.00,   100.50,   102.00,   101.00,"2,000","204,000.00"\n'
    ).encode("utf-8")

    raw_rows = FileExtractor().extract_csv_bytes(sample_csv, origin_file="2023 Data.csv")
    assert len(raw_rows) == 2

    normalized, rejected = MarketDataTransformer().transform_batch(raw_rows)
    assert rejected == []
    assert len(normalized) == 2

    assert normalized[0].symbol == "AAF.N0000"
    assert normalized[0].timestamp == datetime(2023, 1, 3, 0, 0, tzinfo=timezone.utc)
    assert normalized[0].volume == 10261
    assert normalized[0].turnover == Decimal("78909.90")
    assert normalized[0].source == "cse"

    assert normalized[1].symbol == "COMB.X0000"
    assert normalized[1].close == Decimal("102.00")


def test_transform_rejects_missing_values_and_bad_timestamp():
    raw_rows = [
        RawPriceRecord(raw_symbol=None, timestamp="2026-11-20", open=10, high=11, low=9, close=10, volume=100),
        RawPriceRecord(raw_symbol="COMB.N0000", timestamp="not-a-date", open=10, high=11, low=9, close=10, volume=100),
        RawPriceRecord(raw_symbol="COMB.N0000", timestamp="2026-11-20", open=None, high=11, low=9, close=10, volume=100),
    ]
    normalized, rejected = MarketDataTransformer().transform_batch(raw_rows)
    assert normalized == []
    assert [r.rule for r in rejected] == ["INVALID_SYMBOL", "INVALID_TIMESTAMP", "INVALID_NUMBER"]


# --- 2. Unit Tests: Validate Stage (One Test Per Rule) ---


def test_validator_accepts_clean_bar():
    validator = MarketDataValidator(known_symbols={"COMB.N0000"}, now_utc=FIXED_NOW)
    assert validator.validate_one(_valid_normalized()) is None


def test_validator_rejects_future_and_ancient_timestamps():
    validator = MarketDataValidator(now_utc=FIXED_NOW)
    future_err = validator.validate_one(_valid_normalized(timestamp=FIXED_NOW + timedelta(days=5)))
    ancient_err = validator.validate_one(_valid_normalized(timestamp=datetime(1975, 1, 1, tzinfo=timezone.utc)))
    assert future_err is not None and future_err.rule == "INVALID_TIMESTAMP"
    assert ancient_err is not None and ancient_err.rule == "INVALID_TIMESTAMP"


@pytest.mark.parametrize("field", ["open", "high", "low", "close"])
def test_validator_rejects_zero_or_negative_prices(field: str):
    validator = MarketDataValidator(now_utc=FIXED_NOW)
    err = validator.validate_one(_valid_normalized(**{field: Decimal("-1.00")}))
    assert err is not None and err.rule == "INVALID_PRICE"


def test_validator_rejects_negative_volume():
    validator = MarketDataValidator(now_utc=FIXED_NOW)
    err = validator.validate_one(_valid_normalized(volume=-50))
    assert err is not None and err.rule == "INVALID_VOLUME"


@pytest.mark.parametrize(
    "bad_ohlc",
    [
        {"open": Decimal("10"), "high": Decimal("9"), "low": Decimal("11"), "close": Decimal("10")},  # high < low
        {"open": Decimal("12"), "high": Decimal("11"), "low": Decimal("9"), "close": Decimal("10")},  # high < open
        {"open": Decimal("8.00"), "high": Decimal("8.00"), "low": Decimal("8.00"), "close": Decimal("7.70")},  # close < low (real CSE quirk!)
    ],
)
def test_validator_rejects_invalid_ohlc_relationships(bad_ohlc: dict):
    validator = MarketDataValidator(now_utc=FIXED_NOW)
    err = validator.validate_one(_valid_normalized(**bad_ohlc))
    assert err is not None and err.rule == "INVALID_OHLC"


def test_validator_rejects_unknown_symbol():
    validator = MarketDataValidator(known_symbols={"COMB.N0000"}, now_utc=FIXED_NOW)
    err = validator.validate_one(_valid_normalized(symbol="FAKE.N0000", ticker="FAKE"))
    assert err is not None and err.rule == "UNKNOWN_SYMBOL"


# --- 3. Integration Test: Fixture -> Pipeline -> In-Memory DB Repos (Counts + Idempotency) ---


@dataclass
class _FakeInstrument:
    id: uuid.UUID
    symbol: str


class _InMemoryInstrumentRepo:
    def __init__(self, symbols: list[str]) -> None:
        self._items = {s.upper(): _FakeInstrument(id=uuid.uuid4(), symbol=s.upper()) for s in symbols}

    def list_active(self):
        return list(self._items.values())

    def get_by_symbol(self, symbol: str):
        return self._items.get(symbol.strip().upper())


class _InMemoryPriceRepo:
    """Simulates PostgreSQL composite PK (instrument_id, timestamp, interval, source) upsert."""

    def __init__(self) -> None:
        self.rows: dict[tuple, dict] = {}

    def upsert_bars(self, bars: list[dict]) -> int:
        for bar in bars:
            pk = (bar["instrument_id"], bar["timestamp"], bar["interval"], bar["source"])
            self.rows[pk] = bar
        return len(bars)


@dataclass
class _FakeSyncRow:
    id: uuid.UUID
    source_code: str
    status: str = "RUNNING"
    records_fetched: int = 0
    records_loaded: int = 0
    records_rejected: int = 0
    error_message: str | None = None


class _InMemorySyncRepo:
    def __init__(self) -> None:
        self.records: list[_FakeSyncRow] = []

    def create_sync(self, source_code: str) -> _FakeSyncRow:
        row = _FakeSyncRow(id=uuid.uuid4(), source_code=source_code)
        self.records.append(row)
        return row

    def finish_sync(self, sync_id, status, fetched, loaded, rejected, error_message=None):
        for row in self.records:
            if row.id == sync_id:
                row.status = status
                row.records_fetched = fetched
                row.records_loaded = loaded
                row.records_rejected = rejected
                row.error_message = error_message
                return row
        return None


def test_pipeline_integration_counts_idempotency_and_sync_audit():
    inst_repo = _InMemoryInstrumentRepo(["COMB.N0000", "AAF.N0000"])
    price_repo = _InMemoryPriceRepo()
    sync_repo = _InMemorySyncRepo()

    pipeline = MarketDataPipeline(
        instrument_repo=inst_repo,  # type: ignore[arg-type]
        price_repo=price_repo,      # type: ignore[arg-type]
        sync_repo=sync_repo,        # type: ignore[arg-type]
        now_utc=FIXED_NOW,
    )

    fixture_rows = [
        # 2 valid rows (including one duplicate in the same batch to verify dedup)
        RawPriceRecord(raw_symbol="COMB.N0000", timestamp="2026-11-20", open="119", high="121", low="118.5", close="120.5", volume="5,000", provider_code="cse_primary"),
        RawPriceRecord(raw_symbol="AAF", main_type="N", sub_type="0", timestamp="20-Nov-26", open="53.0", high="54.0", low="52.5", close="53.5", volume="10,000", provider_code="cse_primary"),
        # 1 bad OHLC row (close < low) -> rejected
        RawPriceRecord(raw_symbol="AAF", main_type="N", sub_type="0", timestamp="2-Jan-23", open="8.00", high="8.00", low="8.00", close="7.70", volume="1", provider_code="cse_primary"),
        # 1 unknown symbol -> rejected
        RawPriceRecord(raw_symbol="UNKNOWN.N0000", timestamp="2026-11-20", open="10", high="11", low="9", close="10", volume="100", provider_code="cse_primary"),
    ]

    # Run 1
    summary1, rejected1 = pipeline.run_records(fixture_rows, source_code="cse_primary")
    assert summary1.status == "PARTIAL"
    assert summary1.records_fetched == 4
    assert summary1.records_loaded == 2
    assert summary1.records_rejected == 2
    assert {r.rule for r in rejected1} == {"INVALID_OHLC", "UNKNOWN_SYMBOL"}
    assert len(price_repo.rows) == 2
    assert len(sync_repo.records) == 1
    assert sync_repo.records[0].status == "PARTIAL"

    # Run 2 (idempotent re-run of exact same batch -> still only 2 rows in DB!)
    summary2, _ = pipeline.run_records(fixture_rows, source_code="cse_primary")
    assert summary2.records_loaded == 2
    assert len(price_repo.rows) == 2
    assert len(sync_repo.records) == 2
