import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import desc, func, select, update
from sqlalchemy.orm import Session

from app.models.notification import Notification


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class NotificationRepository:
    """Data-access layer for per-user notifications with strict user_id ownership checks."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_notification(
        self,
        user_id: uuid.UUID,
        notification_type: str,
        title: str,
        message: str,
        link: Optional[str] = None,
        created_at: Optional[datetime] = None,
    ) -> Notification:
        notification = Notification(
            user_id=user_id,
            type=notification_type,
            title=title,
            message=message,
            link=link,
        )
        if created_at is not None:
            notification.created_at = created_at
        self.db.add(notification)
        self.db.commit()
        self.db.refresh(notification)
        return notification

    def get_notification(
        self, notification_id: uuid.UUID, user_id: uuid.UUID
    ) -> Optional[Notification]:
        stmt = select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        )
        return self.db.scalars(stmt).first()

    def exists_by_id(self, notification_id: uuid.UUID) -> bool:
        stmt = select(Notification.id).where(Notification.id == notification_id)
        return self.db.scalar(stmt) is not None

    def list_notifications(
        self,
        user_id: uuid.UUID,
        limit: int = 20,
        offset: int = 0,
        include_archived: bool = False,
    ) -> tuple[list[Notification], int]:
        base_filter = [Notification.user_id == user_id]
        if not include_archived:
            base_filter.append(Notification.archived_at.is_(None))

        total_stmt = select(func.count(Notification.id)).where(*base_filter)
        total = int(self.db.scalar(total_stmt) or 0)

        items_stmt = (
            select(Notification)
            .where(*base_filter)
            .order_by(desc(Notification.created_at))
            .limit(limit)
            .offset(offset)
        )
        items = list(self.db.scalars(items_stmt).all())
        return items, total

    def count_unread(self, user_id: uuid.UUID) -> int:
        stmt = select(func.count(Notification.id)).where(
            Notification.user_id == user_id,
            Notification.read_at.is_(None),
            Notification.archived_at.is_(None),
        )
        return int(self.db.scalar(stmt) or 0)

    def mark_read(
        self, notification_id: uuid.UUID, user_id: uuid.UUID
    ) -> Optional[Notification]:
        notification = self.get_notification(notification_id, user_id)
        if notification is None:
            return None
        if notification.read_at is None:
            notification.read_at = utcnow()
            self.db.commit()
            self.db.refresh(notification)
        return notification

    def mark_all_read(self, user_id: uuid.UUID) -> int:
        stmt = (
            update(Notification)
            .where(
                Notification.user_id == user_id,
                Notification.read_at.is_(None),
                Notification.archived_at.is_(None),
            )
            .values(read_at=utcnow())
        )
        result = self.db.execute(stmt)
        self.db.commit()
        return int(result.rowcount or 0)

    def archive_notification(
        self, notification_id: uuid.UUID, user_id: uuid.UUID
    ) -> Optional[Notification]:
        notification = self.get_notification(notification_id, user_id)
        if notification is None:
            return None
        if notification.archived_at is None:
            notification.archived_at = utcnow()
            self.db.commit()
            self.db.refresh(notification)
        return notification

    def delete_notification(
        self, notification_id: uuid.UUID, user_id: uuid.UUID
    ) -> bool:
        notification = self.get_notification(notification_id, user_id)
        if notification is None:
            return False
        self.db.delete(notification)
        self.db.commit()
        return True
