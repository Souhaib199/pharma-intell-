from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_administration_service, require_csrf_token, require_permission
from app.api.v1.admin._helpers import (
    commit_or_raise,
    current_tenant_id,
    raise_admin_error,
    validate_page,
)
from app.domains.rbac.permissions import PermissionCode
from app.schemas.admin import (
    AdminAssignmentRead,
    AdminPermissionRead,
    AdminRoleCreate,
    AdminRolePage,
    AdminRoleRead,
    AdminRoleUpdate,
)
from app.services.administration import AdministrationService
from app.services.authorization import CurrentActor

router = APIRouter(tags=["Administration - Roles"])


def _role_read(role, permission_codes: list[str]) -> AdminRoleRead:
    return AdminRoleRead(
        id=role.id,
        tenant_id=role.tenant_id,
        name=role.name,
        key=role.key,
        description=role.description,
        status=role.status,
        permission_codes=permission_codes,
        created_at=role.created_at,
        updated_at=role.updated_at,
    )


@router.get("/roles", response_model=AdminRolePage)
async def list_roles(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ROLES_READ))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> AdminRolePage:
    validate_page(page, page_size)
    result = await service.list_roles(current_tenant_id(actor), page=page, page_size=page_size)
    return AdminRolePage(
        items=[_role_read(role, codes) for role, codes in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.post("/roles", response_model=AdminRoleRead, status_code=201)
async def create_role(
    data: AdminRoleCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ROLES_MANAGE))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> AdminRoleRead:
    try:
        role, codes = await service.create_role(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
    except Exception as exc:
        raise_admin_error(exc)
    return _role_read(role, codes)


@router.get("/roles/{role_id}", response_model=AdminRoleRead)
async def get_role(
    role_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ROLES_READ))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
) -> AdminRoleRead:
    try:
        role, codes = await service.get_role(current_tenant_id(actor), role_id)
    except Exception as exc:
        raise_admin_error(exc)
    return _role_read(role, codes)


@router.patch("/roles/{role_id}", response_model=AdminRoleRead)
async def update_role(
    role_id: UUID,
    data: AdminRoleUpdate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ROLES_MANAGE))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> AdminRoleRead:
    try:
        role, codes = await service.update_role(current_tenant_id(actor), role_id, data)
        await commit_or_raise(service.session)
    except Exception as exc:
        raise_admin_error(exc)
    return _role_read(role, codes)


@router.post("/roles/{role_id}/permissions/{permission_code}", response_model=AdminRoleRead)
async def add_role_permission(
    role_id: UUID,
    permission_code: str,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ROLES_MANAGE))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> AdminRoleRead:
    try:
        role, codes = await service.assign_permission(
            current_tenant_id(actor), role_id, permission_code
        )
        await commit_or_raise(service.session)
    except Exception as exc:
        raise_admin_error(exc)
    return _role_read(role, codes)


@router.delete("/roles/{role_id}/permissions/{permission_code}", response_model=AdminRoleRead)
async def remove_role_permission(
    role_id: UUID,
    permission_code: str,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ROLES_MANAGE))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> AdminRoleRead:
    try:
        role, codes = await service.remove_permission(
            current_tenant_id(actor), role_id, permission_code
        )
        await commit_or_raise(service.session)
    except Exception as exc:
        raise_admin_error(exc)
    return _role_read(role, codes)


@router.get("/permissions", response_model=list[AdminPermissionRead])
async def list_permissions(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ROLES_READ))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
) -> list[AdminPermissionRead]:
    current_tenant_id(actor)
    return await service.list_permissions()


@router.post(
    "/users/{user_id}/roles/{role_id}",
    response_model=AdminAssignmentRead,
    status_code=201,
)
async def assign_user_role(
    user_id: UUID,
    role_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ROLES_MANAGE))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> AdminAssignmentRead:
    try:
        await service.assign_role(current_tenant_id(actor), user_id, role_id)
        await commit_or_raise(service.session)
    except Exception as exc:
        raise_admin_error(exc)
    return AdminAssignmentRead(status="assigned")


@router.delete("/users/{user_id}/roles/{role_id}", response_model=AdminAssignmentRead)
async def remove_user_role(
    user_id: UUID,
    role_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ROLES_MANAGE))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> AdminAssignmentRead:
    try:
        await service.remove_role(current_tenant_id(actor), user_id, role_id)
        await commit_or_raise(service.session)
    except Exception as exc:
        raise_admin_error(exc)
    return AdminAssignmentRead(status="removed")
