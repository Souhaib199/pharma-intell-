from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_notification_service, require_csrf_token, require_permission
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.domains.notifications.schemas import (
    NotificationPage,
    NotificationRead,
    NotificationUnreadCount,
)
from app.domains.notifications.service import NotificationService
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor

router = APIRouter(prefix="/notifications", tags=["Notifications"])


def _read(item) -> NotificationRead:
    return NotificationRead.model_validate(item)


@router.get("", response_model=NotificationPage)
async def list_notifications(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.NOTIFICATIONS_READ))],
    service: Annotated[NotificationService, Depends(get_notification_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    unread_only: bool = False,
) -> NotificationPage:
    result = await service.list_notifications(
        current_tenant_id(actor),
        actor.permissions,
        page=page,
        page_size=page_size,
        unread_only=unread_only,
    )
    return NotificationPage(
        items=[_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
        unread_count=result.unread_count,
    )


@router.get("/unread-count", response_model=NotificationUnreadCount)
async def unread_count(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.NOTIFICATIONS_READ))],
    service: Annotated[NotificationService, Depends(get_notification_service)],
) -> NotificationUnreadCount:
    return NotificationUnreadCount(
        unread_count=await service.unread_count(current_tenant_id(actor), actor.permissions)
    )


@router.post("/{notification_id}/read", response_model=NotificationUnreadCount)
async def mark_read(
    notification_id: UUID,
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.NOTIFICATIONS_MANAGE))
    ],
    service: Annotated[NotificationService, Depends(get_notification_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> NotificationUnreadCount:
    await service.mark_read(current_tenant_id(actor), notification_id, actor.permissions)
    await commit_or_raise(service.session)
    return NotificationUnreadCount(
        unread_count=await service.unread_count(current_tenant_id(actor), actor.permissions)
    )


@router.post("/read-all", response_model=NotificationUnreadCount)
async def mark_all_read(
    actor: Annotated[
        CurrentActor, Depends(require_permission(PermissionCode.NOTIFICATIONS_MANAGE))
    ],
    service: Annotated[NotificationService, Depends(get_notification_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> NotificationUnreadCount:
    await service.mark_all_read(current_tenant_id(actor), actor.permissions)
    await commit_or_raise(service.session)
    return NotificationUnreadCount(
        unread_count=await service.unread_count(current_tenant_id(actor), actor.permissions)
    )
