from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_audit_service, require_permission
from app.api.v1.admin._helpers import current_tenant_id
from app.core.errors import ApplicationError
from app.domains.audit.actions import AuditActionCode
from app.domains.rbac.permissions import PermissionCode
from app.schemas.audit import AuditEventPage, AuditEventRead
from app.services.audit import AuditNotFound, AuditService, AuditValidation
from app.services.authorization import CurrentActor

router = APIRouter(tags=["Administration - Audit"])


def _event_read(event) -> AuditEventRead:
    return AuditEventRead(
        id=event.id,
        tenant_id=event.tenant_id,
        actor_user_id=event.actor_user_id,
        action_code=event.action_code,
        target_type=event.target_type,
        target_id=event.target_id,
        request_id=event.request_id,
        occurred_at=event.occurred_at,
        metadata=event.event_metadata,
    )


def _raise_audit_error(exc: Exception) -> None:
    if isinstance(exc, AuditNotFound):
        raise ApplicationError(
            code="not_found",
            message="Resource not found",
            status_code=404,
        ) from exc
    if isinstance(exc, AuditValidation):
        raise ApplicationError(
            code="validation_error",
            message=str(exc),
            status_code=422,
        ) from exc
    raise exc


@router.get("/audit-events", response_model=AuditEventPage)
async def list_audit_events(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.AUDIT_READ))],
    service: Annotated[AuditService, Depends(get_audit_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    action_code: AuditActionCode | None = None,
    actor_user_id: UUID | None = None,
    target_type: str | None = Query(default=None, min_length=1, max_length=64),
    occurred_from: datetime | None = None,
    occurred_to: datetime | None = None,
) -> AuditEventPage:
    try:
        result = await service.list_tenant_events(
            current_tenant_id(actor),
            page=page,
            page_size=page_size,
            action_code=action_code,
            actor_user_id=actor_user_id,
            target_type=target_type,
            occurred_from=occurred_from,
            occurred_to=occurred_to,
        )
    except Exception as exc:
        _raise_audit_error(exc)
    return AuditEventPage(
        items=[_event_read(event) for event in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.get("/audit-events/{event_id}", response_model=AuditEventRead)
async def get_audit_event(
    event_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.AUDIT_READ))],
    service: Annotated[AuditService, Depends(get_audit_service)],
) -> AuditEventRead:
    try:
        event = await service.get_tenant_event(current_tenant_id(actor), event_id)
    except Exception as exc:
        _raise_audit_error(exc)
    return _event_read(event)
