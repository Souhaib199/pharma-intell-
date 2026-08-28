from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.domains.notifications.models import NotificationAudience, NotificationSeverity


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    notification_type: str
    title: str
    message: str
    severity: NotificationSeverity
    audience: NotificationAudience
    entity_type: str | None
    entity_id: UUID | None
    read_at: datetime | None
    created_at: datetime


class NotificationPage(BaseModel):
    items: list[NotificationRead]
    page: int
    page_size: int
    total: int
    unread_count: int


class NotificationUnreadCount(BaseModel):
    unread_count: int
