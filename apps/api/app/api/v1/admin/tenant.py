from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import get_administration_service, require_csrf_token, require_permission
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id, raise_admin_error
from app.domains.rbac.permissions import PermissionCode
from app.domains.tenants.schemas import TenantRead
from app.schemas.admin import AdminTenantIdentity, AdminTenantUpdate
from app.services.administration import AdministrationService
from app.services.authorization import CurrentActor

router = APIRouter(prefix="/tenant", tags=["Administration - Tenant"])


@router.get("", response_model=TenantRead)
async def get_current_tenant(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.TENANT_READ))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
) -> TenantRead:
    try:
        tenant = await service.get_tenant(current_tenant_id(actor))
    except Exception as exc:
        raise_admin_error(exc)
    return TenantRead.model_validate(tenant)


@router.patch("", response_model=TenantRead)
async def update_current_tenant(
    data: AdminTenantUpdate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.TENANT_MANAGE))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> TenantRead:
    try:
        tenant = await service.update_tenant(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
    except Exception as exc:
        raise_admin_error(exc)
    return TenantRead.model_validate(tenant)


@router.get("/identity", response_model=AdminTenantIdentity)
async def get_tenant_identity(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.TENANT_READ))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
) -> AdminTenantIdentity:
    try:
        tenant = await service.get_tenant(current_tenant_id(actor))
    except Exception as exc:
        raise_admin_error(exc)
    return AdminTenantIdentity.model_validate(tenant)


@router.put("/identity", response_model=AdminTenantIdentity)
async def replace_tenant_identity(
    data: AdminTenantIdentity,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.TENANT_MANAGE))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> AdminTenantIdentity:
    """The company's own details for invoices, replaced as a whole.

    Until this existed nothing could set them, so every invoice went out
    with the seller's registry numbers blank.
    """
    try:
        tenant = await service.update_tenant_identity(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
    except Exception as exc:
        raise_admin_error(exc)
    return AdminTenantIdentity.model_validate(tenant)
