import time
import uuid
from datetime import datetime, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import JWT_ALGORITHM, JWT_ISSUER
from app.core.errors import AppError
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import User
from app.schemas.notification import NotificationEventIn, NotificationType
from app.services.notification_service import NotificationService

TEST_JWT_SECRET = "test_secret_key_at_least_32_characters_long_1234"
TEST_INTERNAL_KEY = "test-internal-service-key"


def _make_token(
    user: User,
    *,
    expired: bool = False,
    issuer: str = JWT_ISSUER,
    secret: str = TEST_JWT_SECRET,
) -> str:
    now = int(time.time())
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
        "iss": issuer,
        "iat": now - 60,
        "exp": now - 10 if expired else now + 900,
    }
    return jwt.encode(payload, secret, algorithm=JWT_ALGORITHM)


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def api_context(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", TEST_JWT_SECRET)
    monkeypatch.setenv("AUTH_STUB_ENABLED", "false")
    monkeypatch.setenv("INTERNAL_API_KEY", TEST_INTERNAL_KEY)

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def enable_sqlite_fks(dbapi_connection, _connection_record):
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

    app.dependency_overrides[get_db] = override_get_db

    db: Session = TestingSessionLocal()
    user_a = User(
        email="alex@marketlens.io",
        password_hash="mock",
        full_name="Alex Silva",
        role="ROLE_ANALYST",
    )
    user_b = User(
        email="nimal@marketlens.io",
        password_hash="mock",
        full_name="Nimal Perera",
        role="ROLE_DATA_MANAGER",
    )
    db.add_all([user_a, user_b])
    db.commit()
    db.refresh(user_a)
    db.refresh(user_b)

    client = TestClient(app)
    try:
        yield {"client": client, "db": db, "user_a": user_a, "user_b": user_b}
    finally:
        db.close()
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def _sample_event(user_id: uuid.UUID, title: str = "AAPL Price Alert") -> dict:
    return {
        "user_id": str(user_id),
        "type": "PRICE_ALERT",
        "title": title,
        "message": "AAPL crossed target price $230.",
        "link": "/markets/AAPL",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def test_service_creates_notification_from_alert_event(api_context):
    db = api_context["db"]
    user_a = api_context["user_a"]
    service = NotificationService(db)

    event_in = NotificationEventIn(
        user_id=user_a.id,
        type=NotificationType.PRICE_ALERT,
        title="MSFT Alert",
        message="MSFT rose above $420.",
        link="/markets/MSFT",
        timestamp=datetime.now(timezone.utc),
    )
    created = service.create_from_alert_event(event_in)
    assert created.title == "MSFT Alert"
    assert created.is_read is False

    # Unknown user returns clean 404 AppError instead of raw DB error
    bad_event = NotificationEventIn(
        user_id=uuid.uuid4(),
        type=NotificationType.SYSTEM_ALERT,
        title="Orphan",
        message="Missing user",
        timestamp=datetime.now(timezone.utc),
    )
    with pytest.raises(AppError) as exc_info:
        service.create_from_alert_event(bad_event)
    assert exc_info.value.status_code == 404
    assert exc_info.value.code == "USER_NOT_FOUND"


def test_internal_event_endpoint_auth_and_creation(api_context):
    client = api_context["client"]
    user_a = api_context["user_a"]
    payload = _sample_event(user_a.id)

    # Missing or wrong internal key -> 403 FORBIDDEN
    res_missing = client.post("/api/v1/notifications/internal/events", json=payload)
    assert res_missing.status_code == 403
    assert res_missing.json()["error"]["code"] == "FORBIDDEN"

    # Valid internal key -> 201 Created in canonical envelope
    res = client.post(
        "/api/v1/notifications/internal/events",
        json=payload,
        headers={"X-Internal-Service-Key": TEST_INTERNAL_KEY},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "success"
    assert body["data"]["title"] == "AAPL Price Alert"
    assert body["data"]["is_read"] is False
    assert body["meta"]["version"] == "v1"


def test_internal_event_validation_errors(api_context):
    client = api_context["client"]
    user_a = api_context["user_a"]
    bad_payload = _sample_event(user_a.id)
    bad_payload["link"] = "https://evil.example.com"
    bad_payload["title"] = ""

    res = client.post(
        "/api/v1/notifications/internal/events",
        json=bad_payload,
        headers={"X-Internal-Service-Key": TEST_INTERNAL_KEY},
    )
    assert res.status_code == 422
    body = res.json()
    assert body["status"] == "error"
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert len(body["error"]["details"]) >= 2


def test_auth_rejects_missing_expired_and_invalid_tokens(api_context):
    client = api_context["client"]
    user_a = api_context["user_a"]

    res_no_token = client.get("/api/v1/notifications")
    assert res_no_token.status_code == 401
    assert res_no_token.json()["error"]["code"] == "UNAUTHENTICATED"

    expired_token = _make_token(user_a, expired=True)
    res_expired = client.get("/api/v1/notifications", headers=_auth_header(expired_token))
    assert res_expired.status_code == 401
    assert res_expired.json()["error"]["code"] == "TOKEN_EXPIRED"

    wrong_issuer = _make_token(user_a, issuer="fake-issuer")
    res_bad_iss = client.get("/api/v1/notifications", headers=_auth_header(wrong_issuer))
    assert res_bad_iss.status_code == 401
    assert res_bad_iss.json()["error"]["code"] == "UNAUTHENTICATED"


def test_paginated_list_unread_count_mark_read_and_mark_all_read(api_context):
    client = api_context["client"]
    user_a = api_context["user_a"]
    headers_a = _auth_header(_make_token(user_a))
    internal_headers = {"X-Internal-Service-Key": TEST_INTERNAL_KEY}

    created_ids = []
    for idx in range(3):
        r = client.post(
            "/api/v1/notifications/internal/events",
            json=_sample_event(user_a.id, title=f"Alert {idx + 1}"),
            headers=internal_headers,
        )
        assert r.status_code == 201
        created_ids.append(r.json()["data"]["id"])

    # Unread count == 3
    unread = client.get("/api/v1/notifications/unread-count", headers=headers_a)
    assert unread.status_code == 200
    assert unread.json()["data"]["unread_count"] == 3

    # Page 1 (limit=2, offset=0) -> has_more=True
    p1 = client.get("/api/v1/notifications?limit=2&offset=0", headers=headers_a)
    assert p1.status_code == 200
    p1_data = p1.json()["data"]
    assert len(p1_data["items"]) == 2
    assert p1_data["pagination"]["total"] == 3
    assert p1_data["pagination"]["has_more"] is True

    # Page 2 (limit=2, offset=2) -> has_more=False
    p2 = client.get("/api/v1/notifications?limit=2&offset=2", headers=headers_a)
    assert len(p2.json()["data"]["items"]) == 1
    assert p2.json()["data"]["pagination"]["has_more"] is False

    # Mark one read
    m1 = client.patch(f"/api/v1/notifications/{created_ids[0]}/read", headers=headers_a)
    assert m1.status_code == 200
    assert m1.json()["data"]["is_read"] is True
    assert client.get("/api/v1/notifications/unread-count", headers=headers_a).json()["data"]["unread_count"] == 2

    # Mark all remaining read
    mall = client.patch("/api/v1/notifications/read-all", headers=headers_a)
    assert mall.status_code == 200
    assert mall.json()["data"]["updated_count"] == 2
    assert client.get("/api/v1/notifications/unread-count", headers=headers_a).json()["data"]["unread_count"] == 0


def test_archive_delete_and_not_found(api_context):
    client = api_context["client"]
    user_a = api_context["user_a"]
    headers_a = _auth_header(_make_token(user_a))
    internal_headers = {"X-Internal-Service-Key": TEST_INTERNAL_KEY}

    r1 = client.post(
        "/api/v1/notifications/internal/events",
        json=_sample_event(user_a.id, title="To Archive"),
        headers=internal_headers,
    )
    n1_id = r1.json()["data"]["id"]

    # Archive hides from default list but shows with include_archived=true
    arc = client.patch(f"/api/v1/notifications/{n1_id}/archive", headers=headers_a)
    assert arc.status_code == 200
    assert arc.json()["data"]["archived_at"] is not None

    default_list = client.get("/api/v1/notifications", headers=headers_a).json()["data"]
    assert default_list["pagination"]["total"] == 0
    with_archived = client.get("/api/v1/notifications?include_archived=true", headers=headers_a).json()["data"]
    assert with_archived["pagination"]["total"] == 1

    # Delete permanently -> subsequent GET returns 404 NOTIFICATION_NOT_FOUND
    deleted = client.delete(f"/api/v1/notifications/{n1_id}", headers=headers_a)
    assert deleted.status_code == 200
    assert deleted.json()["data"]["deleted"] is True

    missing = client.get(f"/api/v1/notifications/{n1_id}", headers=headers_a)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOTIFICATION_NOT_FOUND"


def test_cross_user_access_attempts_return_403_forbidden(api_context):
    client = api_context["client"]
    user_a = api_context["user_a"]
    user_b = api_context["user_b"]
    headers_a = _auth_header(_make_token(user_a))
    headers_b = _auth_header(_make_token(user_b))

    created = client.post(
        "/api/v1/notifications/internal/events",
        json=_sample_event(user_a.id, title="User A Private Alert"),
        headers={"X-Internal-Service-Key": TEST_INTERNAL_KEY},
    )
    notif_id = created.json()["data"]["id"]

    # User B sees 0 notifications and 0 unread
    assert client.get("/api/v1/notifications", headers=headers_b).json()["data"]["pagination"]["total"] == 0
    assert client.get("/api/v1/notifications/unread-count", headers=headers_b).json()["data"]["unread_count"] == 0

    # Every direct cross-user attempt must return 403 FORBIDDEN
    for method, url in [
        ("get", f"/api/v1/notifications/{notif_id}"),
        ("patch", f"/api/v1/notifications/{notif_id}/read"),
        ("patch", f"/api/v1/notifications/{notif_id}/archive"),
        ("delete", f"/api/v1/notifications/{notif_id}"),
    ]:
        res = getattr(client, method)(url, headers=headers_b)
        assert res.status_code == 403
        assert res.json()["status"] == "error"
        assert res.json()["error"]["code"] == "FORBIDDEN"

    # User A's notification is completely untouched and still unread
    res_a = client.get(f"/api/v1/notifications/{notif_id}", headers=headers_a)
    assert res_a.status_code == 200
    assert res_a.json()["data"]["is_read"] is False


def test_openapi_documents_notifications_and_bearer_auth(api_context):
    client = api_context["client"]
    spec = client.get("/openapi.json").json()
    paths = spec["paths"]
    assert "/api/v1/notifications" in paths
    assert "/api/v1/notifications/unread-count" in paths
    assert "/api/v1/notifications/read-all" in paths
    assert "/api/v1/notifications/{notification_id}/read" in paths
    assert "/api/v1/notifications/{notification_id}/archive" in paths
    assert "/api/v1/notifications/{notification_id}" in paths
    assert "/api/v1/notifications/internal/events" in paths
    assert "HTTPBearer" in spec["components"]["securitySchemes"]