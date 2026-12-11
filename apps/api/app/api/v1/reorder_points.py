"""Reorder points per product and depot, and where each one stands."""

from datetime import date
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_actor, require_csrf_token, require_permission
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.core.errors import ApplicationError
from app.db.session import get_db_session
from app.domains.inventory.reorder import ReorderNotFound, ReorderService, statuses
from app.domains.inventory.schemas import ReorderPointSet, ReorderStatusRead
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor

router = APIRouter(tags=["Inventory"])


def get_reorder_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> ReorderService:
    return ReorderService(session, actor_user_id=actor.user_id, request_id=request.state.request_id)


def _not_found() -> ApplicationError:
    return ApplicationError(
        code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
    )


@router.get("/inventory/reorder-points", response_model=list[ReorderStatusRead])
async def list_reorder_points(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_READ))],
    service: Annotated[ReorderService, Depends(get_reorder_service)],
    warehouse_id: UUID | None = None,
    breached_only: bool = False,
) -> list[ReorderStatusRead]:
    rows = await statuses(
        service.session,
        current_tenant_id(actor),
        date.today(),
        warehouse_id=warehouse_id,
        breached_only=breached_only,
    )
    return [ReorderStatusRead.model_validate(row) for row in rows]


@router.put("/inventory/reorder-points", response_model=ReorderStatusRead)
async def set_reorder_point(
    data: ReorderPointSet,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_MANAGE))],
    service: Annotated[ReorderService, Depends(get_reorder_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ReorderStatusRead:
    tenant_id = current_tenant_id(actor)
    try:
        point = await service.set_point(
            tenant_id,
            product_id=data.product_id,
            warehouse_id=data.warehouse_id,
            reorder_point=data.reorder_point,
            reorder_quantity=data.reorder_quantity,
        )
    except ReorderNotFound as exc:
        raise _not_found() from exc
    await commit_or_raise(service.session)
    rows = await statuses(service.session, tenant_id, date.today(), warehouse_id=point.warehouse_id)
    return ReorderStatusRead.model_validate(next(row for row in rows if row.id == point.id))


@router.delete("/inventory/reorder-points/{point_id}", status_code=HTTPStatus.NO_CONTENT)
async def remove_reorder_point(
    point_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_MANAGE))],
    service: Annotated[ReorderService, Depends(get_reorder_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> Response:
    try:
        await service.remove_point(current_tenant_id(actor), point_id)
    except ReorderNotFound as exc:
        raise _not_found() from exc
    await commit_or_raise(service.session)
    return Response(status_code=HTTPStatus.NO_CONTENT)
