from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.rbac.models import Permission, Role, RolePermission, RoleStatus, UserRole
from app.domains.rbac.schemas import (
    PermissionCreate,
    RoleCreate,
    RoleUpdate,
    validate_permission_code,
)
from app.domains.users.models import User, UserStatus


class RBACService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_role_for_tenant(self, tenant_id: UUID, data: RoleCreate) -> Role:
        role = Role(
            tenant_id=tenant_id,
            name=data.name,
            key=data.key,
            description=data.description,
            status=RoleStatus.ACTIVE.value,
        )
        self.session.add(role)
        await self.session.flush()
        await self.session.refresh(role)
        return role

    async def list_roles_for_tenant(self, tenant_id: UUID) -> list[Role]:
        result = await self.session.execute(select(Role).where(Role.tenant_id == tenant_id))
        return list(result.scalars().all())

    async def get_role_for_tenant(self, tenant_id: UUID, role_id: UUID) -> Role | None:
        result = await self.session.execute(
            select(Role).where(Role.tenant_id == tenant_id, Role.id == role_id)
        )
        return result.scalar_one_or_none()

    async def update_role_for_tenant(
        self,
        tenant_id: UUID,
        role: Role,
        data: RoleUpdate,
    ) -> Role:
        self._ensure_role_belongs_to_tenant(tenant_id, role)
        update_data = data.model_dump(exclude_unset=True, exclude_none=True)
        if "status" in update_data and update_data["status"] is not None:
            update_data["status"] = update_data["status"].value

        for field, value in update_data.items():
            setattr(role, field, value)

        await self.session.flush()
        await self.session.refresh(role)
        return role

    async def activate_role_for_tenant(self, tenant_id: UUID, role: Role) -> Role:
        return await self.update_role_for_tenant(
            tenant_id,
            role,
            RoleUpdate(status=RoleStatus.ACTIVE),
        )

    async def deactivate_role_for_tenant(self, tenant_id: UUID, role: Role) -> Role:
        return await self.update_role_for_tenant(
            tenant_id,
            role,
            RoleUpdate(status=RoleStatus.INACTIVE),
        )

    async def create_permission(self, data: PermissionCreate) -> Permission:
        permission = Permission(code=data.code, description=data.description)
        self.session.add(permission)
        await self.session.flush()
        await self.session.refresh(permission)
        return permission

    async def get_permission_by_code(self, code: str) -> Permission | None:
        result = await self.session.execute(select(Permission).where(Permission.code == code))
        return result.scalar_one_or_none()

    async def get_user_role(self, tenant_id: UUID, user_id: UUID, role_id: UUID) -> UserRole | None:
        return await self._get_user_role(tenant_id, user_id, role_id)

    async def list_roles_for_tenant_user(self, tenant_id: UUID, user_id: UUID) -> list[Role]:
        result = await self.session.execute(
            select(Role)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(
                UserRole.tenant_id == tenant_id,
                UserRole.user_id == user_id,
                Role.tenant_id == tenant_id,
            )
            .order_by(Role.name, Role.id)
        )
        return list(result.scalars().all())

    async def assign_role_to_tenant_user(
        self,
        tenant_id: UUID,
        user: User,
        role: Role,
    ) -> UserRole:
        self._ensure_user_belongs_to_tenant(tenant_id, user)
        self._ensure_role_belongs_to_tenant(tenant_id, role)

        existing = await self._get_user_role(tenant_id, user.id, role.id)
        if existing is not None:
            raise ValueError("Role is already assigned to this tenant user.")

        assignment = UserRole(tenant_id=tenant_id, user_id=user.id, role_id=role.id)
        self.session.add(assignment)
        await self.session.flush()
        await self.session.refresh(assignment)
        return assignment

    async def remove_role_from_tenant_user(
        self,
        tenant_id: UUID,
        user: User,
        role: Role,
    ) -> None:
        self._ensure_user_belongs_to_tenant(tenant_id, user)
        self._ensure_role_belongs_to_tenant(tenant_id, role)
        existing = await self._get_user_role(tenant_id, user.id, role.id)
        if existing is not None:
            await self.session.delete(existing)
            await self.session.flush()

    async def assign_permission_to_role(
        self,
        tenant_id: UUID,
        role: Role,
        permission: Permission,
    ) -> RolePermission:
        self._ensure_role_belongs_to_tenant(tenant_id, role)
        validate_permission_code(permission.code)

        existing = await self._get_role_permission(role.id, permission.id)
        if existing is not None:
            raise ValueError("Permission is already assigned to this role.")

        assignment = RolePermission(role_id=role.id, permission_id=permission.id)
        self.session.add(assignment)
        await self.session.flush()
        await self.session.refresh(assignment)
        return assignment

    async def remove_permission_from_role(
        self,
        tenant_id: UUID,
        role: Role,
        permission: Permission,
    ) -> None:
        self._ensure_role_belongs_to_tenant(tenant_id, role)
        existing = await self._get_role_permission(role.id, permission.id)
        if existing is not None:
            await self.session.delete(existing)
            await self.session.flush()

    async def resolve_effective_permissions_for_tenant_user(
        self,
        tenant_id: UUID,
        user: User,
    ) -> set[str]:
        self._ensure_user_belongs_to_tenant(tenant_id, user)
        if user.status != UserStatus.ACTIVE.value:
            return set()

        statement = (
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .join(Role, Role.id == RolePermission.role_id)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(
                UserRole.tenant_id == tenant_id,
                UserRole.user_id == user.id,
                Role.tenant_id == tenant_id,
                Role.status == RoleStatus.ACTIVE.value,
            )
        )
        result = await self.session.execute(statement)
        return set(result.scalars().all())

    async def _get_user_role(
        self, tenant_id: UUID, user_id: UUID, role_id: UUID
    ) -> UserRole | None:
        result = await self.session.execute(
            select(UserRole).where(
                UserRole.tenant_id == tenant_id,
                UserRole.user_id == user_id,
                UserRole.role_id == role_id,
            )
        )
        return result.scalar_one_or_none()

    async def _get_role_permission(
        self, role_id: UUID, permission_id: UUID
    ) -> RolePermission | None:
        result = await self.session.execute(
            select(RolePermission).where(
                RolePermission.role_id == role_id,
                RolePermission.permission_id == permission_id,
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    def _ensure_user_belongs_to_tenant(tenant_id: UUID, user: User) -> None:
        if user.tenant_id != tenant_id:
            raise ValueError("User does not belong to the provided tenant.")

    @staticmethod
    def _ensure_role_belongs_to_tenant(tenant_id: UUID, role: Role) -> None:
        if role.tenant_id != tenant_id:
            raise ValueError("Role does not belong to the provided tenant.")
