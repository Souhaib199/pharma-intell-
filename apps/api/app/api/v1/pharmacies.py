from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.dependencies import (
    get_deletion_service,
    get_pharmacy_service,
    require_csrf_token,
    require_permission,
)
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id, raise_deletion_error
from app.core.errors import ApplicationError
from app.domains.pharmacies.models import PharmacyStatus
from app.domains.pharmacies.schemas import (
    PharmacyCreate,
    PharmacyPage,
    PharmacyRead,
    PharmacyUpdate,
)
from app.domains.pharmacies.service import PharmacyConflict, PharmacyNotFound, PharmacyService
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor
from app.services.deletion import DeletionBlocked, DeletionNotFound, DeletionService

router = APIRouter(prefix="/pharmacies", tags=["Pharmacies"])


def _raise_pharmacy_error(exc: Exception) -> None:
    if isinstance(exc, PharmacyNotFound):
        raise ApplicationError(
            code="not_found",
            message="Resource not found",
            status_code=404,
        ) from exc
    if isinstance(exc, PharmacyConflict):
        raise ApplicationError(
            code="conflict",
            message=str(exc),
            status_code=409,
        ) from exc
    if isinstance(exc, ValueError):
        raise ApplicationError(
            code="validation_error",
            message=str(exc),
            status_code=422,
        ) from exc
    raise exc


@router.get("", response_model=PharmacyPage)
async def list_pharmacies(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PHARMACIES_READ))],
    service: Annotated[PharmacyService, Depends(get_pharmacy_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    status: PharmacyStatus | None = None,
    search: str | None = Query(default=None, max_length=100),
    region: str | None = Query(default=None, max_length=100),
    locality: str | None = Query(default=None, max_length=120),
) -> PharmacyPage:
    try:
        result = await service.list_pharmacies(
            current_tenant_id(actor),
            page=page,
            page_size=page_size,
            status=status,
            search=search,
            region=region,
            locality=locality,
        )
    except Exception as exc:
        _raise_pharmacy_error(exc)
    return PharmacyPage(
        items=[PharmacyRead.model_validate(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.post("", response_model=PharmacyRead, status_code=201)
async def create_pharmacy(
    data: PharmacyCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PHARMACIES_MANAGE))],
    service: Annotated[PharmacyService, Depends(get_pharmacy_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> PharmacyRead:
    try:
        pharmacy = await service.create_pharmacy(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_pharmacy_error(exc)
    return PharmacyRead.model_validate(pharmacy)


@router.get("/{pharmacy_id}", response_model=PharmacyRead)
async def get_pharmacy(
    pharmacy_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PHARMACIES_READ))],
    service: Annotated[PharmacyService, Depends(get_pharmacy_service)],
) -> PharmacyRead:
    try:
        pharmacy = await service.get_pharmacy(current_tenant_id(actor), pharmacy_id)
    except Exception as exc:
        _raise_pharmacy_error(exc)
    return PharmacyRead.model_validate(pharmacy)


@router.patch("/{pharmacy_id}", response_model=PharmacyRead)
async def update_pharmacy(
    pharmacy_id: UUID,
    data: PharmacyUpdate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PHARMACIES_MANAGE))],
    service: Annotated[PharmacyService, Depends(get_pharmacy_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> PharmacyRead:
    try:
        pharmacy = await service.update_pharmacy(current_tenant_id(actor), pharmacy_id, data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_pharmacy_error(exc)
    return PharmacyRead.model_validate(pharmacy)


@router.delete("/{pharmacy_id}", status_code=204)
async def delete_pharmacy(
    pharmacy_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PHARMACIES_DELETE))],
    service: Annotated[DeletionService, Depends(get_deletion_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> Response:
    try:
        await service.delete_pharmacy(current_tenant_id(actor), pharmacy_id)
        await commit_or_raise(service.session)
    except (DeletionBlocked, DeletionNotFound) as exc:
        raise_deletion_error(exc)
    return Response(status_code=204)
