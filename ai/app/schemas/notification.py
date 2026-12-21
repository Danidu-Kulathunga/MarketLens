import uuid
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from app.schemas.common import PaginationMeta


class NotificationType(str, Enum):
    PRICE_ALERT = "PRICE_ALERT"
    SYSTEM_ALERT = "SYSTEM_ALERT"


class NotificationEventIn(BaseModel):
    """Alert-trigger event sent by Member 2's alert engine (M4-01 / M2-01 contract)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    user_id: uuid.UUID
    type: NotificationType
    title: str = Field(min_length=1, max_length=255)
    message: str = Field(min_length=1, max_length=2000)
    link: Optional[str] = Field(default=None, max_length=500)
    timestamp: datetime

    @field_validator("link")
    @classmethod
    def link_must_be_relative_route(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        if not value.startswith("/") or value.startswith("//"):
            raise ValueError("link must be a relative frontend route starting with a single '/'")
        return value


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    type: str
    title: str
    message: str
    link: Optional[str] = None
    read_at: Optional[datetime] = None
    archived_at: Optional[datetime] = None
    created_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_read(self) -> bool:
        return self.read_at is not None


class NotificationListOut(BaseModel):
    items: list[NotificationOut]
    pagination: PaginationMeta


class UnreadCountOut(BaseModel):
    unread_count: int


class MarkAllReadOut(BaseModel):
    updated_count: int