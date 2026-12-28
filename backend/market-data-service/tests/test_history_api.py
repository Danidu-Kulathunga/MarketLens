from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import time
import uuid

from fastapi.testclient import TestClient
import pytest

from app.api.market_router import get_market_service
from app.main import app
from app.services.market_service import MarketService


@dataclass
class _FakeInstrument:
    id: uuid.UUID
    symbol: str
    ticker: str
    name: str
    asset_class: str = "EQUITY"
    exchange: str = "CSE"
    currency: str = "LKR"
    sector: str | None = "Banks"


class _FakeHistoryInstrumentRepo:
    def __init__(self, inst: _FakeInstrument) -> None:
        self._inst = inst

    def get_by_symbol(self, symbol: str):
        if symbol.strip().upper() in (self._inst.symbol, self._inst.ticker):
            return self._inst
        return None


class _FakeHistoryPriceRepo:
    """In-memory stand-in simulating 1 year of daily bars + weekly/monthly buckets."""

    def __init__(self, inst_id: uuid.UUID) -> None:
        base = datetime(2025, 11, 20, tzinfo=timezone.utc)
        # Generate 365 days with intentional weekend gaps (Mon-Fri only)
        self._daily: list[dict] = []
        for offset in range(365):
            dt = base + timedelta(days=offset)
            if dt.weekday() >= 5:
                continue
            price = Decimal("100.00") + Decimal(offset) * Decimal("0.10")
            self._daily.append(
                {
                    "timestamp": dt,
                    "open": price,
                    "high": price + Decimal("2.00"),
                    "low": price - Decimal("1.00"),
                    "close": price + Decimal("1.00"),
                    "volume": 5000 + offset,
                    "turnover": None,
                }
            )
        self._inst_id = inst_id

    def get_range_daily(self, instrument_id: uuid.UUID, start_date: datetime, end_date: datetime) -> list[dict]:
        return [b for b in self._daily if start_date <= b["timestamp"] <= end_date]

    def get_aggregated_history(
        self, instrument_id: uuid.UUID, bucket_width: str, start_date: datetime, end_date: datetime
    ) -> list[dict]:
        filtered = self.get_range_daily(instrument_id, start_date, end_date)
        if not filtered:
            return []

        buckets: dict[tuple[int, int], list[dict]] = {}
        for bar in filtered:
            ts = bar["timestamp"]
            key = ts.isocalendar()[:2] if bucket_width == "1 week" else (ts.year, ts.month)
            buckets.setdefault(key, []).append(bar)

        aggregated: list[dict] = []
        for _key, group in sorted(buckets.items()):
            aggregated.append(
                {
                    "timestamp": group[0]["timestamp"],
                    "open": group[0]["open"],               # first(open, timestamp)
                    "high": max(b["high"] for b in group),  # MAX(high)
                    "low": min(b["low"] for b in group),    # MIN(low)
                    "close": group[-1]["close"],            # last(close, timestamp)
                    "volume": sum(b["volume"] for b in group),
                    "turnover": None,
                }
            )
        return aggregated


@pytest.fixture
def history_client():
    inst_id = uuid.uuid4()
    inst = _FakeInstrument(inst_id, "COMB.N0000", "COMB", "Commercial Bank of Ceylon PLC")
    svc = MarketService(_FakeHistoryInstrumentRepo(inst), _FakeHistoryPriceRepo(inst_id))  # type: ignore[arg-type]
    app.dependency_overrides[get_market_service] = lambda: svc
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_history_daily_boundaries_and_1year_performance(history_client: TestClient):
    started = time.perf_counter()
    resp = history_client.get("/api/v1/market/stocks/comb/history?from=2025-11-20&to=2026-11-19&interval=1d")
    elapsed_ms = (time.perf_counter() - started) * 1000

    assert resp.status_code == 200
    assert elapsed_ms < 500  # Acceptance criteria: 1-year daily query < 500 ms
    body = resp.json()
    assert body["status"] == "success"
    assert body["data"]["symbol"] == "COMB.N0000"
    assert body["data"]["interval"] == "1d"
    assert body["data"]["count"] > 200
    # Verify ascending chronological order
    timestamps = [b["timestamp"] for b in body["data"]["bars"]]
    assert timestamps == sorted(timestamps)


def test_history_weekly_and_monthly_aggregation(history_client: TestClient):
    w_resp = history_client.get("/api/v1/market/stocks/COMB.N0000/history?from=2025-11-20&to=2026-02-20&interval=1w")
    assert w_resp.status_code == 200
    assert 10 <= w_resp.json()["data"]["count"] <= 15

    m_resp = history_client.get("/api/v1/market/stocks/COMB.N0000/history?from=2025-11-20&to=2026-02-20&interval=1mo")
    assert m_resp.status_code == 200
    assert m_resp.json()["data"]["count"] == 4  # Nov, Dec, Jan, Feb


def test_history_empty_range_returns_empty_list(history_client: TestClient):
    resp = history_client.get("/api/v1/market/stocks/COMB.N0000/history?from=2020-01-01&to=2020-01-31&interval=1d")
    assert resp.status_code == 200
    assert resp.json()["data"]["count"] == 0
    assert resp.json()["data"]["bars"] == []


def test_history_validation_errors_return_400(history_client: TestClient):
    # 1. from > to
    r1 = history_client.get("/api/v1/market/stocks/COMB.N0000/history?from=2026-05-01&to=2026-01-01")
    assert r1.status_code == 400
    assert r1.json()["error"]["code"] == "VALIDATION_ERROR"

    # 2. Exceeds 10-year max range guard
    r2 = history_client.get("/api/v1/market/stocks/COMB.N0000/history?from=2010-01-01&to=2026-01-01")
    assert r2.status_code == 400
    assert r2.json()["error"]["code"] == "VALIDATION_ERROR"

    # 3. Unsupported interval enum
    r3 = history_client.get("/api/v1/market/stocks/COMB.N0000/history?interval=1h")
    assert r3.status_code == 400
    assert r3.json()["error"]["code"] == "VALIDATION_ERROR"


def test_history_unknown_symbol_returns_404(history_client: TestClient):
    resp = history_client.get("/api/v1/market/stocks/UNKNOWN.N0000/history")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "INVALID_SYMBOL"