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
from app.domains.users.models import UserStatus
from app.schemas.admin import (
    AdminRoleRead,
    AdminUserCreate,
    AdminUserPage,
    AdminUserRead,
    AdminUserUpdate,
)
from app.services.administration import AdministrationService
from app.services.authorization import CurrentActor

router = APIRouter(prefix="/users", tags=["Administration - Users"])


@router.get("/{user_id}/roles", response_model=list[AdminRoleRead])
async def list_user_roles(
    user_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.ROLES_READ))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
) -> list[AdminRoleRead]:
    try:
        roles = await service.list_user_roles(current_tenant_id(actor), user_id)
    except Exception as exc:
        raise_admin_error(exc)
    return [_role_read(role, codes) for role, codes in roles]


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


@router.get("", response_model=AdminUserPage)
async def list_users(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.USERS_READ))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    status: UserStatus | None = None,
    search: str | None = Query(default=None, max_length=100),
) -> AdminUserPage:
    validate_page(page, page_size)
    result = await service.list_users(
        current_tenant_id(actor),
        page=page,
        page_size=page_size,
        status=status,
        search=search,
    )
    return AdminUserPage(
        items=[AdminUserRead.model_validate(user) for user in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.post("", response_model=AdminUserRead, status_code=201)
async def create_user(
    data: AdminUserCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.USERS_MANAGE))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> AdminUserRead:
    try:
        user = await service.create_user(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
    except Exception as exc:
        raise_admin_error(exc)
    return AdminUserRead.model_validate(user)


@router.get("/{user_id}", response_model=AdminUserRead)
async def get_user(
    user_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.USERS_READ))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
) -> AdminUserRead:
    try:
        user = await service.get_user(current_tenant_id(actor), user_id)
    except Exception as exc:
        raise_admin_error(exc)
    return AdminUserRead.model_validate(user)


@router.patch("/{user_id}", response_model=AdminUserRead)
async def update_user(
    user_id: UUID,
    data: AdminUserUpdate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.USERS_MANAGE))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> AdminUserRead:
    try:
        user = await service.update_user(current_tenant_id(actor), user_id, data)
        await commit_or_raise(service.session)
    except Exception as exc:
        raise_admin_error(exc)
    return AdminUserRead.model_validate(user)


@router.delete("/{user_id}/mfa")
async def reset_user_mfa(
    user_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.USERS_MANAGE))],
    service: Annotated[AdministrationService, Depends(get_administration_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> dict[str, bool]:
    try:
        removed = await service.reset_user_mfa(current_tenant_id(actor), user_id)
        await commit_or_raise(service.session)
    except Exception as exc:
        raise_admin_error(exc)
    return {"removed": removed}
