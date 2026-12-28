from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
import uuid

from fastapi.testclient import TestClient
import pytest

from app.api.market_router import get_market_service
from app.exceptions import InvalidSymbolError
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


@dataclass
class _FakePriceBar:
    instrument_id: uuid.UUID
    timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    turnover: Decimal | None = None
    source: str = "cse"


class _InMemoryInstrumentRepo:
    def __init__(self, items: list[_FakeInstrument]) -> None:
        self._by_symbol = {item.symbol.upper(): item for item in items}
        self._items = items

    def get_by_symbol(self, symbol: str):
        norm = symbol.strip().upper()
        for item in self._items:
            if item.symbol.upper() == norm or item.ticker.upper() == norm:
                return item
        return None

    def search(self, query: str, limit: int = 10, offset: int = 0):
        q = query.strip().upper()
        matched = [
            item
            for item in self._items
            if q in item.symbol.upper() or q in item.ticker.upper() or q in item.name.upper()
        ]
        return matched[offset : offset + limit], len(matched)

    def list_active(self):
        return list(self._items)


class _InMemoryPriceRepo:
    def __init__(self, bars_by_id: dict[uuid.UUID, list[_FakePriceBar]]) -> None:
        self._bars = bars_by_id

    def get_history(self, instrument_id: uuid.UUID, interval: str = "1d", limit: int = 100):
        return self._bars.get(instrument_id, [])[:limit]


@pytest.fixture
def market_service() -> MarketService:
    comb_id = uuid.uuid4()
    jkh_id = uuid.uuid4()
    aspi_id = uuid.uuid4()

    instruments = [
        _FakeInstrument(comb_id, "COMB.N0000", "COMB", "Commercial Bank of Ceylon PLC", sector="Banks"),
        _FakeInstrument(jkh_id, "JKH.N0000", "JKH", "John Keells Holdings PLC", sector="Capital Goods"),
        _FakeInstrument(aspi_id, "ASPI", "ASPI", "All Share Price Index", asset_class="INDEX", sector=None),
    ]
    bars = {
        comb_id: [
            _FakePriceBar(comb_id, datetime(2026, 11, 20, tzinfo=timezone.utc), Decimal("119.00"), Decimal("124.00"), Decimal("118.50"), Decimal("123.00"), 5000, Decimal("615000.00")),
            _FakePriceBar(comb_id, datetime(2026, 11, 19, tzinfo=timezone.utc), Decimal("118.00"), Decimal("120.50"), Decimal("117.50"), Decimal("120.00"), 4000, Decimal("480000.00")),
        ],
        jkh_id: [
            _FakePriceBar(jkh_id, datetime(2026, 11, 20, tzinfo=timezone.utc), Decimal("21.00"), Decimal("21.50"), Decimal("20.80"), Decimal("21.40"), 12000),
            _FakePriceBar(jkh_id, datetime(2026, 11, 19, tzinfo=timezone.utc), Decimal("21.20"), Decimal("21.40"), Decimal("20.90"), Decimal("21.00"), 10000),
        ],
        aspi_id: [
            _FakePriceBar(aspi_id, datetime(2026, 11, 20, tzinfo=timezone.utc), Decimal("12000"), Decimal("12100"), Decimal("11950"), Decimal("12050"), 0),
        ],
    }
    return MarketService(_InMemoryInstrumentRepo(instruments), _InMemoryPriceRepo(bars))  # type: ignore[arg-type]


@pytest.fixture
def api_client(market_service: MarketService):
    app.dependency_overrides[get_market_service] = lambda: market_service
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


# --- 1. Service Unit Tests ---


def test_service_internal_price_lookup_for_module_2(market_service: MarketService):
    assert market_service.get_latest_price("comb") == Decimal("123.00")
    with pytest.raises(InvalidSymbolError):
        market_service.get_latest_price("MISSING.N0000")


# --- 2. Controller / API Tests (Success + Error Paths) ---


def test_overview_endpoint_returns_standard_envelope(api_client: TestClient):
    resp = api_client.get("/api/v1/market/overview")
    assert resp.status_code == 200
    body = resp.json()

    assert body["status"] == "success"
    assert body["meta"]["version"] == "v1"
    assert body["data"]["total_active_instruments"] == 3
    assert len(body["data"]["indices"]) == 1
    assert body["data"]["indices"][0]["symbol"] == "ASPI"
    # COMB moved +2.50%, JKH moved +1.90% -> COMB appears first in top_movers
    assert body["data"]["top_movers"][0]["symbol"] == "COMB.N0000"
    assert body["data"]["last_updated"] is not None


def test_search_endpoint_paginated_and_case_insensitive(api_client: TestClient):
    resp = api_client.get("/api/v1/market/search?q=keells&limit=5&offset=0")
    assert resp.status_code == 200
    body = resp.json()

    assert body["status"] == "success"
    assert body["data"]["total"] == 1
    assert body["data"]["items"][0]["symbol"] == "JKH.N0000"


def test_search_endpoint_bad_params_returns_400_envelope(api_client: TestClient):
    resp = api_client.get("/api/v1/market/search?q=&limit=-1")
    assert resp.status_code == 400
    body = resp.json()

    assert body["status"] == "error"
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert len(body["error"]["details"]) >= 1


def test_stock_detail_and_quote_endpoints(api_client: TestClient):
    detail_resp = api_client.get("/api/v1/market/stocks/comb")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()["data"]
    assert detail["instrument"]["symbol"] == "COMB.N0000"
    assert Decimal(str(detail["quote"]["price"])) == Decimal("123.00")

    quote_resp = api_client.get("/api/v1/market/stocks/COMB.N0000/quote")
    assert quote_resp.status_code == 200
    quote = quote_resp.json()["data"]
    assert Decimal(str(quote["change"])) == Decimal("3.00")
    assert Decimal(str(quote["change_percent"])) == Decimal("2.50")


def test_unknown_symbol_returns_404_invalid_symbol_envelope(api_client: TestClient):
    for path in ("/api/v1/market/stocks/UNKNOWN.N0000", "/api/v1/market/stocks/UNKNOWN.N0000/quote"):
        resp = api_client.get(path)
        assert resp.status_code == 404
        body = resp.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == "INVALID_SYMBOL"