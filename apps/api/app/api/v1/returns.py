from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_returns_service, require_csrf_token, require_permission
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.core.errors import ApplicationError
from app.domains.rbac.permissions import PermissionCode
from app.domains.returns.schemas import (
    ReturnPage,
    ReturnRead,
    ReturnReceiptCreate,
    ReturnRejectRequest,
)
from app.domains.returns.service import (
    ReturnsConflict,
    ReturnsNotFound,
    ReturnsService,
    ReturnsValidation,
)
from app.services.authorization import CurrentActor

router = APIRouter(prefix="/returns", tags=["Returns"])


def _raise_error(exc: Exception) -> None:
    if isinstance(exc, ReturnsNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
        ) from exc
    if isinstance(exc, ReturnsConflict):
        raise ApplicationError(
            code="conflict", message=str(exc), status_code=HTTPStatus.CONFLICT
        ) from exc
    if isinstance(exc, ReturnsValidation):
        raise ApplicationError(
            code="validation_error", message=str(exc), status_code=HTTPStatus.UNPROCESSABLE_ENTITY
        ) from exc
    raise exc


@router.get("", response_model=ReturnPage)
async def list_returns(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.RETURNS_READ))],
    service: Annotated[ReturnsService, Depends(get_returns_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    pharmacy_id: UUID | None = None,
) -> ReturnPage:
    try:
        return await service.list_returns(
            current_tenant_id(actor), page=page, page_size=page_size, pharmacy_id=pharmacy_id
        )
    except Exception as exc:
        _raise_error(exc)


@router.get("/{return_id}", response_model=ReturnRead)
async def get_return(
    return_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.RETURNS_READ))],
    service: Annotated[ReturnsService, Depends(get_returns_service)],
) -> ReturnRead:
    try:
        return await service.get_return(current_tenant_id(actor), return_id)
    except Exception as exc:
        _raise_error(exc)


@router.post("/{return_id}/authorize", response_model=ReturnRead)
async def authorize_return(
    return_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.RETURNS_MANAGE))],
    service: Annotated[ReturnsService, Depends(get_returns_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ReturnRead:
    try:
        result = await service.authorize(current_tenant_id(actor), return_id)
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise_error(exc)


@router.post("/{return_id}/receive", response_model=ReturnRead)
async def receive_return(
    return_id: UUID,
    receipts: list[ReturnReceiptCreate],
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.RETURNS_MANAGE))],
    service: Annotated[ReturnsService, Depends(get_returns_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ReturnRead:
    try:
        result = await service.receive(current_tenant_id(actor), return_id, receipts)
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise_error(exc)


@router.post("/{return_id}/approve-restock", response_model=ReturnRead)
async def approve_restock(
    return_id: UUID,
    destination_location_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.RETURNS_MANAGE))],
    service: Annotated[ReturnsService, Depends(get_returns_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ReturnRead:
    try:
        result = await service.approve_restock(
            current_tenant_id(actor), return_id, destination_location_id
        )
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise_error(exc)


@router.post("/{return_id}/reject", response_model=ReturnRead)
async def reject_return(
    return_id: UUID,
    data: ReturnRejectRequest,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.RETURNS_MANAGE))],
    service: Annotated[ReturnsService, Depends(get_returns_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ReturnRead:
    try:
        result = await service.reject(current_tenant_id(actor), return_id, data)
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise_error(exc)
