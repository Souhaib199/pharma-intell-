from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.db.base import Base
from app.db.metadata import target_metadata
from app.db.mixins import new_uuid, utc_now
from app.domains.rbac.models import Permission, Role, RolePermission, RoleStatus, UserRole
from app.domains.rbac.permissions import FOUNDATIONAL_PERMISSION_CODES
from app.domains.rbac.schemas import PermissionCreate, RoleCreate, RoleRead, RoleUpdate
from app.domains.rbac.service import RBACService
from app.domains.users.models import User, UserStatus


class ScalarListResult:
    def __init__(self, values):
        self.values = values

    def scalars(self):
        return self

    def all(self):
        return self.values


class ScalarOneOrNoneResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


def build_user(*, tenant_id: UUID | None = None, status: str = UserStatus.ACTIVE.value) -> User:
    return User(
        id=new_uuid(),
        tenant_id=tenant_id or new_uuid(),
        email="person@example.com",
        normalized_email="person@example.com",
        first_name="First",
        last_name="Last",
        status=status,
        created_at=utc_now(),
        updated_at=utc_now(),
    )


def build_role(*, tenant_id: UUID | None = None, status: str = RoleStatus.ACTIVE.value) -> Role:
    return Role(
        id=new_uuid(),
        tenant_id=tenant_id or new_uuid(),
        name="Tenant Admin",
        key="tenant_admin",
        description="Tenant administration",
        status=status,
        created_at=utc_now(),
        updated_at=utc_now(),
    )


def build_permission(code: str = "users.read") -> Permission:
    return Permission(
        id=new_uuid(),
        code=code,
        description="Read users",
        created_at=utc_now(),
        updated_at=utc_now(),
    )


def test_rbac_tables_are_registered_in_metadata() -> None:
    assert target_metadata is Base.metadata
    assert "roles" in target_metadata.tables
    assert "permissions" in target_metadata.tables
    assert "user_roles" in target_metadata.tables
    assert "role_permissions" in target_metadata.tables


def test_role_model_uses_tenant_uuid_timestamp_and_constraints() -> None:
    tenant_id = new_uuid()
    role = build_role(tenant_id=tenant_id)
    table = Role.__table__
    constraint_names = {constraint.name for constraint in table.constraints}
    index_names = {index.name for index in table.indexes}

    assert isinstance(role.id, UUID)
    assert role.tenant_id == tenant_id
    assert isinstance(role.created_at, datetime)
    assert role.created_at.tzinfo is UTC
    assert "ck_roles_key_format" in constraint_names
    assert "uq_roles_tenant_id_id" in constraint_names
    assert "uq_roles_tenant_id_key" in constraint_names
    assert "uq_roles_tenant_id_name" in constraint_names
    assert "ix_roles_tenant_id" in index_names


def test_permission_model_uses_global_unique_application_codes() -> None:
    table = Permission.__table__
    constraint_names = {constraint.name for constraint in table.constraints}
    code_index = next(index for index in table.indexes if index.name == "ix_permissions_code")

    assert "tenant_id" not in table.c
    assert code_index.unique is True
    assert "ck_permissions_code_format" in constraint_names
    assert "users.read" in FOUNDATIONAL_PERMISSION_CODES


def test_assignment_tables_prevent_duplicates_and_preserve_tenant_integrity() -> None:
    user_role = UserRole.__table__
    role_permission = RolePermission.__table__
    user_role_fk_names = {constraint.name for constraint in user_role.foreign_key_constraints}

    assert [column.name for column in user_role.primary_key.columns] == [
        "tenant_id",
        "user_id",
        "role_id",
    ]
    assert [column.name for column in role_permission.primary_key.columns] == [
        "role_id",
        "permission_id",
    ]
    assert "fk_user_roles_tenant_user" in user_role_fk_names
    assert "fk_user_roles_tenant_role" in user_role_fk_names


def test_role_schema_validation_normalizes_key_and_names() -> None:
    role = RoleCreate(
        name="  Tenant Admin  ",
        key="Tenant_Admin",
        description="  Admin role  ",
    )

    assert role.name == "Tenant Admin"
    assert role.key == "tenant_admin"
    assert role.description == "Admin role"


@pytest.mark.parametrize("key", ["tenant-admin", "Tenant Admin", "_admin", "admin_"])
def test_role_schema_rejects_invalid_keys(key: str) -> None:
    with pytest.raises(ValidationError):
        RoleCreate(name="Tenant Admin", key=key)


def test_role_update_requires_a_change() -> None:
    with pytest.raises(ValidationError):
        RoleUpdate()


def test_permission_schema_allows_only_registered_application_codes() -> None:
    permission = PermissionCreate(code="USERS.READ", description="  Read users  ")

    assert permission.code == "users.read"
    assert permission.description == "Read users"

    with pytest.raises(ValidationError):
        PermissionCreate(code="unregistered.manage")


@pytest.mark.anyio
async def test_rbac_service_create_role_sets_active_status_without_seeding_roles() -> None:
    session = Mock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    service = RBACService(session)
    tenant_id = new_uuid()

    role = await service.create_role_for_tenant(
        tenant_id,
        RoleCreate(name="Tenant Admin", key="tenant_admin"),
    )

    assert role.tenant_id == tenant_id
    assert role.status == RoleStatus.ACTIVE.value
    session.add.assert_called_once_with(role)
    session.flush.assert_awaited_once()
    session.refresh.assert_awaited_once_with(role)


@pytest.mark.anyio
async def test_rbac_service_rejects_cross_tenant_role_assignment() -> None:
    session = Mock()
    session.execute = AsyncMock()
    service = RBACService(session)
    tenant_id = new_uuid()
    user = build_user(tenant_id=tenant_id)
    role = build_role(tenant_id=new_uuid())

    with pytest.raises(ValueError):
        await service.assign_role_to_tenant_user(tenant_id, user, role)

    session.execute.assert_not_awaited()


@pytest.mark.anyio
async def test_rbac_service_lists_roles_for_a_tenant_user() -> None:
    session = Mock()
    session.execute = AsyncMock()
    service = RBACService(session)
    tenant_id = new_uuid()
    role = build_role(tenant_id=tenant_id)
    session.execute.return_value = ScalarListResult([role])

    roles = await service.list_roles_for_tenant_user(tenant_id, new_uuid())

    assert roles == [role]
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_rbac_service_rejects_duplicate_user_role_assignment() -> None:
    session = Mock()
    session.execute = AsyncMock(return_value=ScalarOneOrNoneResult(Mock()))
    session.flush = AsyncMock()
    service = RBACService(session)
    tenant_id = new_uuid()
    user = build_user(tenant_id=tenant_id)
    role = build_role(tenant_id=tenant_id)

    with pytest.raises(ValueError):
        await service.assign_role_to_tenant_user(tenant_id, user, role)

    session.flush.assert_not_awaited()


@pytest.mark.anyio
async def test_rbac_service_assigns_permission_only_once() -> None:
    session = Mock()
    session.execute = AsyncMock(return_value=ScalarOneOrNoneResult(None))
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    service = RBACService(session)
    tenant_id = new_uuid()
    role = build_role(tenant_id=tenant_id)
    permission = build_permission("users.manage")

    assignment = await service.assign_permission_to_role(tenant_id, role, permission)

    assert assignment.role_id == role.id
    assert assignment.permission_id == permission.id
    session.add.assert_called_once_with(assignment)


@pytest.mark.anyio
async def test_rbac_service_rejects_unregistered_permission_assignment() -> None:
    session = Mock()
    service = RBACService(session)
    tenant_id = new_uuid()
    role = build_role(tenant_id=tenant_id)
    permission = build_permission("unregistered.manage")

    with pytest.raises(ValueError):
        await service.assign_permission_to_role(tenant_id, role, permission)


@pytest.mark.anyio
async def test_effective_permissions_are_deny_by_default_for_inactive_user() -> None:
    session = Mock()
    session.execute = AsyncMock()
    service = RBACService(session)
    tenant_id = new_uuid()
    user = build_user(tenant_id=tenant_id, status=UserStatus.INACTIVE.value)

    permissions = await service.resolve_effective_permissions_for_tenant_user(tenant_id, user)

    assert permissions == set()
    session.execute.assert_not_awaited()


@pytest.mark.anyio
async def test_effective_permissions_resolve_only_query_results_for_active_user() -> None:
    session = Mock()
    session.execute = AsyncMock(return_value=ScalarListResult(["users.read", "roles.read"]))
    service = RBACService(session)
    tenant_id = new_uuid()
    user = build_user(tenant_id=tenant_id)

    permissions = await service.resolve_effective_permissions_for_tenant_user(tenant_id, user)

    assert permissions == {"users.read", "roles.read"}
    session.execute.assert_awaited_once()


def test_role_read_schema_maps_model_attributes() -> None:
    role = build_role()
    read_model = RoleRead.model_validate(role)

    assert read_model.id == role.id
    assert read_model.tenant_id == role.tenant_id
    assert read_model.status == RoleStatus.ACTIVE
