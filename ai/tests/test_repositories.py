import uuid

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.models import Notification, User
from app.repositories import AIRepository, NotificationRepository


@pytest.fixture()
def db_session():
    """Provide an isolated in-memory SQLite DB with Foreign Keys enabled per test."""
    engine = create_engine("sqlite:///:memory:", future=True)

    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def _create_user(db: Session, email: str, full_name: str) -> User:
    user = User(
        email=email,
        password_hash="$2a$10$mockhash",
        full_name=full_name,
        role="ROLE_ANALYST",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_conversation_and_message_lifecycle(db_session: Session):
    user = _create_user(db_session, "alex@marketlens.io", "Alex Silva")
    repo = AIRepository(db_session)

    conv = repo.create_conversation(user_id=user.id, title="AAPL Outlook")
    assert conv.user_id == user.id
    assert len(repo.list_conversations(user.id)) == 1

    user_msg = repo.add_message(
        conversation_id=conv.id,
        user_id=user.id,
        role="user",
        content="Analyze AAPL recent movement.",
    )
    ai_msg = repo.add_message(
        conversation_id=conv.id,
        user_id=user.id,
        role="assistant",
        content="AAPL rose 2.27%.",
        actual_data={"symbol": "AAPL", "current_price": 225.0, "previous_close": 220.0},
        calculated_values={"percentage_change": 2.27},
        ai_interpretation={"message": "Positive short-term momentum.", "disclaimer": "Decision support only."},
        context_sources=[{"service": "market-service", "type": "stock_quote", "symbol": "AAPL"}],
    )

    messages = repo.list_messages(conv.id, user.id)
    assert [m.id for m in messages] == [user_msg.id, ai_msg.id]
    assert messages[1].actual_data["symbol"] == "AAPL"
    assert messages[1].calculated_values["percentage_change"] == 2.27

    assert repo.delete_conversation(conv.id, user.id) is True
    assert repo.get_conversation(conv.id, user.id) is None
    assert repo.list_messages(conv.id, user.id) == []


def test_conversation_and_message_ownership_enforced(db_session: Session):
    user_a = _create_user(db_session, "usera@marketlens.io", "User A")
    user_b = _create_user(db_session, "userb@marketlens.io", "User B")
    repo = AIRepository(db_session)

    conv = repo.create_conversation(user_id=user_a.id, title="Private Research")
    repo.add_message(conv.id, user_a.id, role="user", content="Secret thesis")

    assert repo.get_conversation(conv.id, user_b.id) is None
    assert repo.list_conversations(user_b.id) == []
    assert repo.list_messages(conv.id, user_b.id) == []
    assert repo.delete_conversation(conv.id, user_b.id) is False

    with pytest.raises(PermissionError):
        repo.add_message(conv.id, user_b.id, role="user", content="Unauthorized hijack")

    assert repo.get_conversation(conv.id, user_a.id) is not None
    assert len(repo.list_messages(conv.id, user_a.id)) == 1


def test_foreign_key_constraint_rejects_unknown_user(db_session: Session):
    fake_user_id = uuid.uuid4()
    ai_repo = AIRepository(db_session)
    notif_repo = NotificationRepository(db_session)

    with pytest.raises(IntegrityError):
        ai_repo.create_conversation(user_id=fake_user_id, title="Orphan Chat")
    db_session.rollback()

    with pytest.raises(IntegrityError):
        notif_repo.create_notification(
            user_id=fake_user_id,
            notification_type="PRICE_ALERT",
            title="Invalid",
            message="No user exists",
        )
    db_session.rollback()


def test_analysis_and_request_history_survive_conversation_delete(db_session: Session):
    user = _create_user(db_session, "analyst@marketlens.io", "Analyst")
    repo = AIRepository(db_session)

    conv = repo.create_conversation(user.id, title="NVDA check")
    msg = repo.add_message(conv.id, user.id, role="assistant", content="Summary")

    analysis = repo.create_analysis(
        user_id=user.id,
        symbol="nvda",
        message_id=msg.id,
        actual_data={"price": 135.0},
        calculated_values={"change_pct": 1.5},
        ai_interpretation={"summary": "Moderate upward drift."},
        disclaimer="Decision support only; not financial advice.",
    )
    log_entry = repo.log_request_history(
        user_id=user.id,
        conversation_id=conv.id,
        provider="openai",
        model="gpt-4o-mini",
        status="success",
        latency_ms=420,
        prompt_tokens=150,
        completion_tokens=90,
    )

    assert analysis.symbol == "NVDA"
    assert len(repo.list_analyses(user.id, symbol="NVDA")) == 1
    assert log_entry.latency_ms == 420

    assert repo.delete_conversation(conv.id, user.id) is True
    db_session.expire_all()

    saved_logs = repo.list_request_history(user.id)
    assert len(saved_logs) == 1
    assert saved_logs[0].conversation_id is None

    saved_analyses = repo.list_analyses(user.id, symbol="nvda")
    assert len(saved_analyses) == 1
    assert saved_analyses[0].message_id is None


def test_notification_crud_unread_and_archive(db_session: Session):
    user = _create_user(db_session, "trader@marketlens.io", "Trader")
    repo = NotificationRepository(db_session)

    n1 = repo.create_notification(
        user_id=user.id,
        notification_type="PRICE_ALERT",
        title="AAPL Price Alert",
        message="AAPL crossed $230.",
        link="/markets/AAPL",
    )
    n2 = repo.create_notification(
        user_id=user.id,
        notification_type="SYSTEM_ALERT",
        title="Welcome",
        message="Alerts are active.",
    )

    assert repo.count_unread(user.id) == 2

    page, total = repo.list_notifications(user.id, limit=1, offset=0)
    assert len(page) == 1
    assert total == 2

    marked = repo.mark_read(n1.id, user.id)
    assert marked is not None and marked.read_at is not None
    first_read_at = marked.read_at
    marked_again = repo.mark_read(n1.id, user.id)
    assert marked_again is not None and marked_again.read_at == first_read_at
    assert repo.count_unread(user.id) == 1

    updated_count = repo.mark_all_read(user.id)
    assert updated_count == 1
    assert repo.count_unread(user.id) == 0

    archived = repo.archive_notification(n1.id, user.id)
    assert archived is not None and archived.archived_at is not None
    active_items, active_total = repo.list_notifications(user.id)
    assert active_total == 1
    assert [n.id for n in active_items] == [n2.id]

    all_items, all_total = repo.list_notifications(user.id, include_archived=True)
    assert all_total == 2

    assert repo.delete_notification(n2.id, user.id) is True
    assert repo.get_notification(n2.id, user.id) is None


def test_notification_cross_user_access_blocked(db_session: Session):
    user_a = _create_user(db_session, "owner@marketlens.io", "Owner")
    user_b = _create_user(db_session, "intruder@marketlens.io", "Intruder")
    repo = NotificationRepository(db_session)

    notif = repo.create_notification(
        user_id=user_a.id,
        notification_type="PRICE_ALERT",
        title="Private Alert",
        message="MSFT hit target.",
        link="/markets/MSFT",
    )

    assert repo.get_notification(notif.id, user_b.id) is None
    assert repo.list_notifications(user_b.id) == ([], 0)
    assert repo.count_unread(user_b.id) == 0
    assert repo.mark_read(notif.id, user_b.id) is None
    assert repo.mark_all_read(user_b.id) == 0
    assert repo.archive_notification(notif.id, user_b.id) is None
    assert repo.delete_notification(notif.id, user_b.id) is False

    assert repo.count_unread(user_a.id) == 1


def test_notifications_composite_index_defined():
    index_map = {
        idx.name: [col.name for col in idx.columns]
        for idx in Notification.__table__.indexes
    }
    assert "idx_notifications_user_read" in index_map
    assert index_map["idx_notifications_user_read"] == ["user_id", "read_at"]
