import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.repositories.notification_repository import NotificationRepository
from app.schemas.common import PaginationMeta
from app.schemas.notification import (
    MarkAllReadOut,
    NotificationEventIn,
    NotificationListOut,
    NotificationOut,
    UnreadCountOut,
)


class NotificationService:
    """Business logic for alert-trigger ingestion and user-scoped notification management."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = NotificationRepository(db)

    def _raise_missing_or_forbidden(self, notification_id: uuid.UUID) -> None:
        if self.repo.exists_by_id(notification_id):
            raise AppError(
                code="FORBIDDEN",
                message="You do not have access to this notification.",
                status_code=403,
            )
        raise AppError(
            code="NOTIFICATION_NOT_FOUND",
            message="Notification not found.",
            status_code=404,
        )

    def create_from_alert_event(self, event: NotificationEventIn) -> NotificationOut:
        """Internal entry point to persist a notification from an M2-01 alert-trigger event."""
        try:
            notification = self.repo.create_notification(
                user_id=event.user_id,
                notification_type=event.type.value,
                title=event.title,
                message=event.message,
                link=event.link,
                created_at=event.timestamp,
            )
        except IntegrityError as exc:
            self.db.rollback()
            raise AppError(
                code="USER_NOT_FOUND",
                message="Target user for notification does not exist.",
                status_code=404,
            ) from exc
        return NotificationOut.model_validate(notification)

    def list_notifications(
        self,
        user_id: uuid.UUID,
        limit: int = 20,
        offset: int = 0,
        include_archived: bool = False,
    ) -> NotificationListOut:
        items, total = self.repo.list_notifications(
            user_id=user_id,
            limit=limit,
            offset=offset,
            include_archived=include_archived,
        )
        return NotificationListOut(
            items=[NotificationOut.model_validate(item) for item in items],
            pagination=PaginationMeta(
                limit=limit,
                offset=offset,
                total=total,
                has_more=(offset + len(items)) < total,
            ),
        )

    def get_notification(
        self, notification_id: uuid.UUID, user_id: uuid.UUID
    ) -> NotificationOut:
        notification = self.repo.get_notification(notification_id, user_id)
        if notification is None:
            self._raise_missing_or_forbidden(notification_id)
        return NotificationOut.model_validate(notification)

    def get_unread_count(self, user_id: uuid.UUID) -> UnreadCountOut:
        return UnreadCountOut(unread_count=self.repo.count_unread(user_id))

    def mark_read(
        self, notification_id: uuid.UUID, user_id: uuid.UUID
    ) -> NotificationOut:
        notification = self.repo.mark_read(notification_id, user_id)
        if notification is None:
            self._raise_missing_or_forbidden(notification_id)
        return NotificationOut.model_validate(notification)

    def mark_all_read(self, user_id: uuid.UUID) -> MarkAllReadOut:
        return MarkAllReadOut(updated_count=self.repo.mark_all_read(user_id))

    def archive_notification(
        self, notification_id: uuid.UUID, user_id: uuid.UUID
    ) -> NotificationOut:
        notification = self.repo.archive_notification(notification_id, user_id)
        if notification is None:
            self._raise_missing_or_forbidden(notification_id)
        return NotificationOut.model_validate(notification)

    def delete_notification(
        self, notification_id: uuid.UUID, user_id: uuid.UUID
    ) -> None:
        deleted = self.repo.delete_notification(notification_id, user_id)
        if not deleted:
            self._raise_missing_or_forbidden(notification_id)