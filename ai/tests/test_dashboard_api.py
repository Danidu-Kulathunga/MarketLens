import time
from datetime import datetime, timezone

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import JWT_ALGORITHM, JWT_ISSUER
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import User
from app.routers.dashboard import get_dashboard_service
from app.schemas.notification import NotificationEventIn, NotificationType
from app.services.dashboard_service import DashboardService
from app.services.notification_service import NotificationService

TEST_JWT_SECRET = "test_secret_key_at_least_32_characters_long_1234"


def _make_token(user: User) -> str:
    now = int(time.time())
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
        "iss": JWT_ISSUER,
        "iat": now - 60,
        "exp": now + 900,
    }
    return jwt.encode(payload, TEST_JWT_SECRET, algorithm=JWT_ALGORITHM)


def _auth_header(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {_make_token(user)}"}


def _healthy_market_transport(captured_auth: list[str] | None = None) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if captured_auth is not None and "authorization" in request.headers:
            captured_auth.append(request.headers["authorization"])
        symbol = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(
            200,
            json={
                "symbol": symbol,
                "price": 225.50 if symbol == "AAPL" else 150.00,
                "change": 1.25,
                "change_percent": 0.56,
                "high_24h": 226.0,
                "low_24h": 223.0,
                "volume": 1000000,
                "timestamp": "2026-12-22T00:00:00Z",
            },
        )

    return httpx.MockTransport(handler)


@pytest.fixture()
def dash_ctx(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", TEST_JWT_SECRET)
    monkeypatch.setenv("AUTH_STUB_ENABLED", "false")

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def enable_fks(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    captured_auth: list[str] = []
    state = {
        "market_transport": _healthy_market_transport(captured_auth),
        "timeout": 2.0,
        "notification_service": None,
    }

    def override_dashboard_service():
        db = TestingSessionLocal()
        try:
            yield DashboardService(
                db,
                market_base_url="http://market-service:8001",
                widget_timeout_seconds=state["timeout"],
                market_transport=state["market_transport"],
                notification_service=state["notification_service"],
            )
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_dashboard_service] = override_dashboard_service

    db: Session = TestingSessionLocal()
    user_a = User(email="alex@marketlens.io", password_hash="x", full_name="Alex", role="ROLE_ANALYST")
    user_b = User(email="nimal@marketlens.io", password_hash="x", full_name="Nimal", role="ROLE_DATA_MANAGER")
    db.add_all([user_a, user_b])
    db.commit()
    db.refresh(user_a)
    db.refresh(user_b)

    notif_service = NotificationService(db)
    for idx in range(2):
        notif_service.create_from_alert_event(
            NotificationEventIn(
                user_id=user_a.id,
                type=NotificationType.PRICE_ALERT,
                title=f"AAPL Alert {idx + 1}",
                message="AAPL crossed target.",
                link="/markets/AAPL",
                timestamp=datetime.now(timezone.utc),
            )
        )

    client = TestClient(app)
    try:
        yield {
            "client": client,
            "db": db,
            "user_a": user_a,
            "user_b": user_b,
            "state": state,
            "captured_auth": captured_auth,
        }
    finally:
        db.close()
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_dashboard_happy_path_returns_live_widgets_and_unavailable_placeholders(dash_ctx):
    client = dash_ctx["client"]
    res = client.get("/api/v1/dashboard?symbols=AAPL,MSFT", headers=_auth_header(dash_ctx["user_a"]))
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "success"
    data = body["data"]

    # Live widgets
    assert data["market_overview"]["status"] == "success"
    assert data["market_overview"]["data"]["count"] == 2
    assert data["market_overview"]["error"] is None
    assert len(dash_ctx["captured_auth"]) == 2

    assert data["notifications_summary"]["status"] == "success"
    assert data["notifications_summary"]["data"]["unread_count"] == 2
    assert len(data["notifications_summary"]["data"]["recent"]) == 2

    # Sprint 2 unavailable placeholders
    for placeholder in ("portfolio_summary", "watchlist_summary", "news_sentiment", "ai_insights"):
        assert data[placeholder] == {"status": "unavailable", "data": None, "error": None}


def test_dashboard_isolates_market_service_failure_without_failing_response(dash_ctx):
    def failing_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "upstream down"})

    dash_ctx["state"]["market_transport"] = httpx.MockTransport(failing_handler)

    res = dash_ctx["client"].get("/api/v1/dashboard", headers=_auth_header(dash_ctx["user_a"]))
    assert res.status_code == 200
    data = res.json()["data"]

    assert data["market_overview"]["status"] == "error"
    assert data["market_overview"]["data"] is None
    assert data["market_overview"]["error"]["code"] == "SERVICE_UNAVAILABLE"

    # Notifications widget still succeeds cleanly!
    assert data["notifications_summary"]["status"] == "success"
    assert data["notifications_summary"]["data"]["unread_count"] == 2


def test_dashboard_isolates_market_service_timeout_per_widget(dash_ctx):
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("market service timed out", request=request)

    dash_ctx["state"]["market_transport"] = httpx.MockTransport(timeout_handler)

    res = dash_ctx["client"].get("/api/v1/dashboard", headers=_auth_header(dash_ctx["user_a"]))
    assert res.status_code == 200
    data = res.json()["data"]

    assert data["market_overview"]["status"] == "error"
    assert data["market_overview"]["error"]["code"] == "SERVICE_TIMEOUT"
    assert data["notifications_summary"]["status"] == "success"


def test_dashboard_isolates_notification_service_failure_without_failing_response(dash_ctx):
    class BrokenNotificationService:
        def get_unread_count(self, _user_id):
            raise RuntimeError("sensitive internal DB traceback")

    dash_ctx["state"]["notification_service"] = BrokenNotificationService()

    res = dash_ctx["client"].get("/api/v1/dashboard", headers=_auth_header(dash_ctx["user_a"]))
    assert res.status_code == 200
    data = res.json()["data"]

    assert data["notifications_summary"]["status"] == "error"
    assert data["notifications_summary"]["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert "sensitive internal DB traceback" not in res.text
    assert data["market_overview"]["status"] == "success"


def test_dashboard_enforces_auth_and_per_user_scoping(dash_ctx):
    client = dash_ctx["client"]

    # Unauthenticated -> 401 UNAUTHENTICATED
    unauth = client.get("/api/v1/dashboard")
    assert unauth.status_code == 401
    assert unauth.json()["error"]["code"] == "UNAUTHENTICATED"

    # User B (ROLE_DATA_MANAGER) gets 200 OK with their own 0 notifications (not User A's 2!)
    res_b = client.get("/api/v1/dashboard", headers=_auth_header(dash_ctx["user_b"]))
    assert res_b.status_code == 200
    notif_b = res_b.json()["data"]["notifications_summary"]
    assert notif_b["status"] == "success"
    assert notif_b["data"]["unread_count"] == 0
    assert notif_b["data"]["recent"] == []


def test_dashboard_service_enforces_hard_per_widget_wall_clock_timeout(dash_ctx):
    service = DashboardService(dash_ctx["db"], widget_timeout_seconds=0.05)

    def slow_widget():
        time.sleep(0.5)
        return {"ok": True}

    started = time.perf_counter()
    widget = service._run_widget_safely("Slow widget", slow_widget)
    elapsed = time.perf_counter() - started

    assert widget.status == "error"
    assert widget.error is not None and widget.error.code == "SERVICE_TIMEOUT"
    assert elapsed < 0.35