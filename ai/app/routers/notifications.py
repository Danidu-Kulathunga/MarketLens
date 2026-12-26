import hmac
import os
import uuid
from typing import Any, Optional

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.orm import Session

from app.auth import AuthUser, get_current_user
from app.core.errors import AppError
from app.core.responses import success_response
from app.db.session import get_db
from app.schemas.common import ErrorEnvelope, SuccessEnvelope
from app.schemas.notification import (
    MarkAllReadOut,
    NotificationEventIn,
    NotificationListOut,
    NotificationOut,
    UnreadCountOut,
)
from app.services.notification_service import NotificationService

COMMON_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorEnvelope, "description": "Missing, invalid, or expired access token"},
    403: {"model": ErrorEnvelope, "description": "Access forbidden (wrong owner or role)"},
    404: {"model": ErrorEnvelope, "description": "Notification not found"},
    422: {"model": ErrorEnvelope, "description": "Validation error"},
}

router = APIRouter(prefix="/api/v1/notifications", tags=["Notifications"])


def get_notification_service(db: Session = Depends(get_db)) -> NotificationService:
    return NotificationService(db)


def verify_internal_service_key(
    x_internal_service_key: Optional[str] = Header(default=None, alias="X-Internal-Service-Key"),
) -> None:
    expected = os.getenv("INTERNAL_API_KEY", "marketlens-internal-dev-key")
    if not x_internal_service_key or not hmac.compare_digest(x_internal_service_key, expected):
        raise AppError("FORBIDDEN", "Invalid or missing internal service key.", status_code=403)


@router.post(
    "/internal/events",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessEnvelope[NotificationOut],
    responses={403: COMMON_ERROR_RESPONSES[403], 404: COMMON_ERROR_RESPONSES[404], 422: COMMON_ERROR_RESPONSES[422]},
    summary="Ingest alert-trigger event (internal service-to-service)",
    tags=["Internal Notifications"],
)
def ingest_alert_event(
    payload: NotificationEventIn,
    _: None = Depends(verify_internal_service_key),
    service: NotificationService = Depends(get_notification_service),
) -> dict[str, Any]:
    created = service.create_from_alert_event(payload)
    return success_response(created)


@router.get(
    "",
    response_model=SuccessEnvelope[NotificationListOut],
    responses={401: COMMON_ERROR_RESPONSES[401], 422: COMMON_ERROR_RESPONSES[422]},
    summary="List current user's notifications (paginated)",
)
def list_notifications(
    limit: int = Query(default=20, ge=1, le=100, description="Max notifications to return (1-100)"),
    offset: int = Query(default=0, ge=0, description="Pagination offset"),
    include_archived: bool = Query(default=False, description="Include archived notifications"),
    user: AuthUser = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
) -> dict[str, Any]:
    result = service.list_notifications(
        user_id=user.id,
        limit=limit,
        offset=offset,
        include_archived=include_archived,
    )
    return success_response(result)


@router.get(
    "/unread-count",
    response_model=SuccessEnvelope[UnreadCountOut],
    responses={401: COMMON_ERROR_RESPONSES[401]},
    summary="Get unread notification count for current user",
)
def get_unread_count(
    user: AuthUser = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
) -> dict[str, Any]:
    return success_response(service.get_unread_count(user.id))


@router.patch(
    "/read-all",
    response_model=SuccessEnvelope[MarkAllReadOut],
    responses={401: COMMON_ERROR_RESPONSES[401]},
    summary="Mark all unread notifications as read for current user",
)
def mark_all_notifications_read(
    user: AuthUser = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
) -> dict[str, Any]:
    return success_response(service.mark_all_read(user.id))


@router.get(
    "/{notification_id}",
    response_model=SuccessEnvelope[NotificationOut],
    responses=COMMON_ERROR_RESPONSES,
    summary="Get a single notification owned by current user",
)
def get_notification(
    notification_id: uuid.UUID,
    user: AuthUser = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
) -> dict[str, Any]:
    return success_response(service.get_notification(notification_id, user.id))


@router.patch(
    "/{notification_id}/read",
    response_model=SuccessEnvelope[NotificationOut],
    responses=COMMON_ERROR_RESPONSES,
    summary="Mark a single notification as read",
)
def mark_notification_read(
    notification_id: uuid.UUID,
    user: AuthUser = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
) -> dict[str, Any]:
    return success_response(service.mark_read(notification_id, user.id))


@router.patch(
    "/{notification_id}/archive",
    response_model=SuccessEnvelope[NotificationOut],
    responses=COMMON_ERROR_RESPONSES,
    summary="Archive (soft-hide) a notification",
)
def archive_notification(
    notification_id: uuid.UUID,
    user: AuthUser = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
) -> dict[str, Any]:
    return success_response(service.archive_notification(notification_id, user.id))


@router.delete(
    "/{notification_id}",
    response_model=SuccessEnvelope[dict[str, Any]],
    responses=COMMON_ERROR_RESPONSES,
    summary="Permanently delete a notification",
)
def delete_notification(
    notification_id: uuid.UUID,
    user: AuthUser = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
) -> dict[str, Any]:
    service.delete_notification(notification_id, user.id)
    return success_response({"deleted": True, "id": str(notification_id)})