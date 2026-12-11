"""Destruction of depot stock: request, sign-off, proof."""

from datetime import date
from http import HTTPStatus
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_actor, require_csrf_token, require_permission
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.core.errors import ApplicationError
from app.db.session import get_db_session
from app.domains.inventory.destruction import (
    DestructionConflict,
    DestructionNotFound,
    DestructionService,
    list_destructions,
)
from app.domains.inventory.models import DestructionStatus
from app.domains.inventory.schemas import (
    DestructionCancel,
    DestructionRead,
    DestructionRecordCreate,
    DestructionRequestCreate,
)
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor

router = APIRouter(tags=["Inventory"])


def get_destruction_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> DestructionService:
    return DestructionService(
        session, actor_user_id=actor.user_id, request_id=request.state.request_id
    )


def _raise(exc: Exception) -> NoReturn:
    if isinstance(exc, DestructionConflict):
        raise ApplicationError(
            code="conflict", message=str(exc), status_code=HTTPStatus.CONFLICT
        ) from exc
    raise ApplicationError(
        code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
    ) from exc


async def _read(service: DestructionService, tenant_id: UUID, record_id: UUID) -> DestructionRead:
    rows = await list_destructions(service.session, tenant_id, destruction_id=record_id)
    return DestructionRead.model_validate(rows[0])


@router.get("/inventory/destructions", response_model=list[DestructionRead])
async def list_stock_destructions(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_READ))],
    service: Annotated[DestructionService, Depends(get_destruction_service)],
    status: DestructionStatus | None = None,
    warehouse_id: UUID | None = None,
) -> list[DestructionRead]:
    rows = await list_destructions(
        service.session,
        current_tenant_id(actor),
        status=status.value if status else None,
        warehouse_id=warehouse_id,
    )
    return [DestructionRead.model_validate(row) for row in rows]


@router.post("/inventory/destructions", response_model=DestructionRead, status_code=201)
async def request_stock_destruction(
    data: DestructionRequestCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_ADJUST))],
    service: Annotated[DestructionService, Depends(get_destruction_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> DestructionRead:
    tenant_id = current_tenant_id(actor)
    try:
        record = await service.request(
            tenant_id,
            location_id=data.location_id,
            batch_id=data.batch_id,
            quantity=data.quantity,
            reason=data.reason,
            notes=data.notes,
            today=date.today(),
        )
    except (DestructionConflict, DestructionNotFound) as exc:
        _raise(exc)
    await commit_or_raise(service.session)
    return await _read(service, tenant_id, record.id)


@router.post("/inventory/destructions/{destruction_id}/approve", response_model=DestructionRead)
async def approve_stock_destruction(
    destruction_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.QUALITY_RELEASE))],
    service: Annotated[DestructionService, Depends(get_destruction_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> DestructionRead:
    tenant_id = current_tenant_id(actor)
    try:
        await service.approve(tenant_id, destruction_id)
    except (DestructionConflict, DestructionNotFound) as exc:
        _raise(exc)
    await commit_or_raise(service.session)
    return await _read(service, tenant_id, destruction_id)


@router.post("/inventory/destructions/{destruction_id}/destroyed", response_model=DestructionRead)
async def record_stock_destroyed(
    destruction_id: UUID,
    data: DestructionRecordCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_ADJUST))],
    service: Annotated[DestructionService, Depends(get_destruction_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> DestructionRead:
    tenant_id = current_tenant_id(actor)
    try:
        await service.record_destroyed(
            tenant_id,
            destruction_id,
            destruction_date=data.destruction_date,
            certificate_reference=data.certificate_reference,
            carried_out_by=data.carried_out_by,
            today=date.today(),
        )
    except (DestructionConflict, DestructionNotFound) as exc:
        _raise(exc)
    await commit_or_raise(service.session)
    return await _read(service, tenant_id, destruction_id)


@router.post("/inventory/destructions/{destruction_id}/cancel", response_model=DestructionRead)
async def cancel_stock_destruction(
    destruction_id: UUID,
    data: DestructionCancel,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_ADJUST))],
    service: Annotated[DestructionService, Depends(get_destruction_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> DestructionRead:
    tenant_id = current_tenant_id(actor)
    try:
        await service.cancel(tenant_id, destruction_id, data.reason)
    except (DestructionConflict, DestructionNotFound) as exc:
        _raise(exc)
    await commit_or_raise(service.session)
    return await _read(service, tenant_id, destruction_id)
