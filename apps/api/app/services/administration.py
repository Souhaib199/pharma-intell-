"""Tenant-scoped application services for the administrator API."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.domains.audit.actions import AuditActionCode
from app.domains.auth.mfa_models import UserMfaRecoveryCode, UserMfaSecret
from app.domains.auth.models import UserCredential
from app.domains.rbac.models import Permission, Role, RolePermission, RoleStatus, UserRole
from app.domains.rbac.permissions import (
    PERMISSION_DESCRIPTIONS,
    TENANT_ADMIN_REQUIRED_PERMISSION_CODES,
)
from app.domains.rbac.schemas import (
    PermissionCreate,
    RoleCreate,
    RoleUpdate,
    validate_permission_code,
)
from app.domains.rbac.service import RBACService
from app.domains.tenants.models import Tenant, TenantStatus
from app.domains.tenants.schemas import TenantUpdate
from app.domains.tenants.service import TenantService
from app.domains.users.models import User, UserStatus
from app.domains.users.schemas import UserCreate, UserUpdate
from app.domains.users.service import UserService
from app.schemas.admin import (
    AdminPermissionRead,
    AdminRoleCreate,
    AdminRoleUpdate,
    AdminTenantIdentity,
    AdminTenantUpdate,
    AdminUserCreate,
    AdminUserUpdate,
)
from app.services.audit import AuditService
from app.services.authentication import AuthenticationService
from app.services.password_policy import validate_new_password
from app.services.passwords import PasswordHasherService

PAGE_SIZE_MAX = 100


class AdministrationNotFound(Exception):
    """A tenant-scoped resource is absent or outside the current tenant."""


class AdministrationConflict(Exception):
    """An administrator operation conflicts with current security state."""


class AdministrationValidation(Exception):
    """An administrator request contains a validly shaped but unsupported value."""


class LastAdministratorProtection(Exception):
    """An operation would remove the tenant's last active administrator."""


@dataclass(frozen=True, slots=True)
class UserPageResult:
    items: list[User]
    page: int
    page_size: int
    total: int


@dataclass(frozen=True, slots=True)
class RolePageResult:
    items: list[tuple[Role, list[str]]]
    page: int
    page_size: int
    total: int


class AdministrationService:
    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        *,
        actor_user_id: UUID | None = None,
        request_id: str | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.actor_user_id = actor_user_id
        self.request_id = request_id
        self.tenants = TenantService(session)
        self.users = UserService(session)
        self.rbac = RBACService(session)
        self.audit = AuditService(session)
        self.authentication = AuthenticationService(session, settings)
        self.passwords = PasswordHasherService(
            time_cost=settings.password_hash_time_cost,
            memory_cost=settings.password_hash_memory_cost,
            parallelism=settings.password_hash_parallelism,
            hash_len=settings.password_hash_hash_len,
            salt_len=settings.password_hash_salt_len,
        )

    async def get_tenant(self, tenant_id: UUID) -> Tenant:
        tenant = await self.tenants.get_tenant(tenant_id)
        if tenant is None or tenant.status != TenantStatus.ACTIVE.value:
            raise AdministrationNotFound
        return tenant

    async def update_tenant(self, tenant_id: UUID, data: AdminTenantUpdate) -> Tenant:
        tenant = await self.get_tenant(tenant_id)
        updated = await self.tenants.update_tenant(
            tenant,
            TenantUpdate.model_validate(data.model_dump(exclude_unset=True)),
        )
        await self._record(
            tenant_id=tenant_id,
            action_code=AuditActionCode.TENANT_UPDATED,
            target_type="tenant",
            target_id=tenant_id,
        )
        return updated

    async def update_tenant_identity(self, tenant_id: UUID, data: AdminTenantIdentity) -> Tenant:
        tenant = await self.get_tenant(tenant_id)
        changed = False
        for name, value in data.model_dump().items():
            if getattr(tenant, name) != value:
                setattr(tenant, name, value)
                changed = True
        if changed:
            await self.session.flush()
            # That it changed, never the values: a bank account number has
            # no business in an audit trail that more people read.
            await self._record(
                tenant_id=tenant_id,
                action_code=AuditActionCode.TENANT_IDENTITY_UPDATED,
                target_type="tenant",
                target_id=tenant_id,
            )
        return tenant

    async def create_user(self, tenant_id: UUID, data: AdminUserCreate) -> User:
        validate_new_password(data.password, self.settings)
        if await self.users.get_user_by_email(data.email) is not None:
            raise AdministrationConflict("A user with that email already exists.")

        try:
            user = await self.users.create_user_for_tenant(
                tenant_id,
                UserCreate(
                    email=data.email,
                    first_name=data.first_name,
                    last_name=data.last_name,
                ),
            )
            self.session.add(
                UserCredential(
                    user_id=user.id,
                    password_hash=self.passwords.hash_password(data.password),
                )
            )
            await self.session.flush()
        except IntegrityError as exc:
            raise AdministrationConflict("A user with that email already exists.") from exc
        await self._record(
            tenant_id=tenant_id,
            action_code=AuditActionCode.USER_CREATED,
            target_type="user",
            target_id=user.id,
        )
        return user

    async def get_user(self, tenant_id: UUID, user_id: UUID) -> User:
        user = await self.users.get_user_for_tenant(tenant_id, user_id)
        if user is None:
            raise AdministrationNotFound
        return user

    async def reset_user_mfa(self, tenant_id: UUID, user_id: UUID) -> bool:
        """Remove someone's second factor so they can set it up again.

        For a lost phone with the recovery codes gone too. Their sessions are
        closed, so whoever holds the old phone is signed out as well. Returns
        whether there was a second factor to remove; with none, nothing
        happens and nobody is signed out.
        """
        user = await self.get_user(tenant_id, user_id)
        removed = await self.session.execute(
            delete(UserMfaSecret).where(UserMfaSecret.user_id == user.id)
        )
        await self.session.execute(
            delete(UserMfaRecoveryCode).where(UserMfaRecoveryCode.user_id == user.id)
        )
        if not removed.rowcount:
            return False
        await self.authentication.revoke_all_sessions_for_user(user.id)
        await self._record(
            tenant_id=tenant_id,
            action_code=AuditActionCode.USER_MFA_RESET,
            target_type="user",
            target_id=user.id,
        )
        return True

    async def list_user_roles(self, tenant_id: UUID, user_id: UUID) -> list[tuple[Role, list[str]]]:
        await self.get_user(tenant_id, user_id)
        roles = await self.rbac.list_roles_for_tenant_user(tenant_id, user_id)
        permissions = await self._permissions_for_roles([role.id for role in roles])
        return [(role, permissions.get(role.id, [])) for role in roles]

    async def list_users(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        status: UserStatus | None = None,
        search: str | None = None,
    ) -> UserPageResult:
        statement = select(User).where(User.tenant_id == tenant_id)
        if status is not None:
            statement = statement.where(User.status == status.value)
        if search and (term := search.strip()):
            pattern = f"%{term}%"
            statement = statement.where(
                or_(
                    User.normalized_email.ilike(pattern.lower()),
                    User.first_name.ilike(pattern),
                    User.last_name.ilike(pattern),
                )
            )

        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        result = await self.session.execute(
            statement.order_by(User.created_at.desc(), User.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return UserPageResult(
            items=list(result.scalars().all()),
            page=page,
            page_size=page_size,
            total=total,
        )

    async def update_user(
        self,
        tenant_id: UUID,
        user_id: UUID,
        data: AdminUserUpdate,
    ) -> User:
        user = await self.get_user(tenant_id, user_id)
        previous_status = user.status
        if "email" in data.model_fields_set and data.email:
            existing = await self.users.get_user_by_email(data.email)
            if existing is not None and existing.id != user.id:
                raise AdministrationConflict("A user with that email already exists.")

        try:
            updated = await self.users.update_user_for_tenant(
                tenant_id,
                user,
                UserUpdate.model_validate(data.model_dump(exclude_unset=True)),
            )
        except IntegrityError as exc:
            raise AdministrationConflict("A user with that email already exists.") from exc
        status_changed = previous_status != updated.status
        if status_changed and updated.status == UserStatus.INACTIVE.value:
            await self.authentication.revoke_all_sessions_for_user(updated.id)
            await self._ensure_active_administrator_remains(tenant_id)
        if status_changed and updated.status == UserStatus.INACTIVE.value:
            await self._record(
                tenant_id=tenant_id,
                action_code=AuditActionCode.USER_DEACTIVATED,
                target_type="user",
                target_id=updated.id,
            )
        elif status_changed and updated.status == UserStatus.ACTIVE.value:
            await self._record(
                tenant_id=tenant_id,
                action_code=AuditActionCode.USER_ACTIVATED,
                target_type="user",
                target_id=updated.id,
            )
        if set(data.model_fields_set) - {"status"} or not status_changed:
            await self._record(
                tenant_id=tenant_id,
                action_code=AuditActionCode.USER_UPDATED,
                target_type="user",
                target_id=updated.id,
            )
        return updated

    async def list_roles(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
    ) -> RolePageResult:
        base = select(Role).where(Role.tenant_id == tenant_id)
        total = int(
            await self.session.scalar(select(func.count()).select_from(base.subquery())) or 0
        )
        result = await self.session.execute(
            base.order_by(Role.created_at.desc(), Role.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        roles = list(result.scalars().all())
        permissions_by_role = await self._permissions_for_roles([role.id for role in roles])
        return RolePageResult(
            items=[(role, permissions_by_role.get(role.id, [])) for role in roles],
            page=page,
            page_size=page_size,
            total=total,
        )

    async def get_role(self, tenant_id: UUID, role_id: UUID) -> tuple[Role, list[str]]:
        role = await self.rbac.get_role_for_tenant(tenant_id, role_id)
        if role is None:
            raise AdministrationNotFound
        permissions = await self._permissions_for_roles([role.id])
        return role, permissions.get(role.id, [])

    async def create_role(self, tenant_id: UUID, data: AdminRoleCreate) -> tuple[Role, list[str]]:
        try:
            role = await self.rbac.create_role_for_tenant(
                tenant_id,
                RoleCreate(
                    name=data.name,
                    key=data.key,
                    description=data.description,
                ),
            )
            await self._replace_role_permissions(role, data.permission_codes)
        except IntegrityError as exc:
            raise AdministrationConflict("A role with that key or name already exists.") from exc
        await self._record(
            tenant_id=tenant_id,
            action_code=AuditActionCode.ROLE_CREATED,
            target_type="role",
            target_id=role.id,
        )
        for permission_code in data.permission_codes:
            await self._record(
                tenant_id=tenant_id,
                action_code=AuditActionCode.ROLE_PERMISSION_ADDED,
                target_type="role",
                target_id=role.id,
                metadata={"permission_code": permission_code},
            )
        return await self.get_role(tenant_id, role.id)

    async def update_role(
        self,
        tenant_id: UUID,
        role_id: UUID,
        data: AdminRoleUpdate,
    ) -> tuple[Role, list[str]]:
        role, previous_codes = await self.get_role(tenant_id, role_id)
        previous_status = role.status
        role_fields = data.model_dump(exclude_unset=True, exclude={"permission_codes"})
        try:
            if role_fields:
                await self.rbac.update_role_for_tenant(
                    tenant_id,
                    role,
                    RoleUpdate.model_validate(role_fields),
                )
            if "permission_codes" in data.model_fields_set:
                await self._replace_role_permissions(role, data.permission_codes or [])
        except IntegrityError as exc:
            raise AdministrationConflict("A role with that key or name already exists.") from exc
        if role.status == RoleStatus.INACTIVE.value or "permission_codes" in data.model_fields_set:
            await self._ensure_active_administrator_remains(tenant_id)
        status_changed = previous_status != role.status
        if status_changed and role.status == RoleStatus.INACTIVE.value:
            action_code = AuditActionCode.ROLE_DEACTIVATED
        elif status_changed and role.status == RoleStatus.ACTIVE.value:
            action_code = AuditActionCode.ROLE_ACTIVATED
        else:
            action_code = None
        if action_code is not None:
            await self._record(
                tenant_id=tenant_id,
                action_code=action_code,
                target_type="role",
                target_id=role.id,
            )
        if set(role_fields) - {"status"}:
            await self._record(
                tenant_id=tenant_id,
                action_code=AuditActionCode.ROLE_UPDATED,
                target_type="role",
                target_id=role.id,
            )
        if "permission_codes" in data.model_fields_set:
            current_codes = set(data.permission_codes or [])
            for permission_code in sorted(set(previous_codes) - current_codes):
                await self._record(
                    tenant_id=tenant_id,
                    action_code=AuditActionCode.ROLE_PERMISSION_REMOVED,
                    target_type="role",
                    target_id=role.id,
                    metadata={"permission_code": permission_code},
                )
            for permission_code in sorted(current_codes - set(previous_codes)):
                await self._record(
                    tenant_id=tenant_id,
                    action_code=AuditActionCode.ROLE_PERMISSION_ADDED,
                    target_type="role",
                    target_id=role.id,
                    metadata={"permission_code": permission_code},
                )
        return await self.get_role(tenant_id, role.id)

    async def assign_permission(
        self,
        tenant_id: UUID,
        role_id: UUID,
        permission_code: str,
    ) -> tuple[Role, list[str]]:
        role, _ = await self.get_role(tenant_id, role_id)
        code = self._validate_permission(permission_code)
        permission = await self._get_or_create_permission(code)
        try:
            await self.rbac.assign_permission_to_role(tenant_id, role, permission)
        except IntegrityError as exc:
            raise AdministrationConflict(
                "Permission assignment conflicts with existing state."
            ) from exc
        except ValueError as exc:
            raise AdministrationConflict(str(exc)) from exc
        await self._record(
            tenant_id=tenant_id,
            action_code=AuditActionCode.ROLE_PERMISSION_ADDED,
            target_type="role",
            target_id=role.id,
            metadata={"permission_code": code},
        )
        return await self.get_role(tenant_id, role.id)

    async def remove_permission(
        self,
        tenant_id: UUID,
        role_id: UUID,
        permission_code: str,
    ) -> tuple[Role, list[str]]:
        role, _ = await self.get_role(tenant_id, role_id)
        code = self._validate_permission(permission_code)
        permission = await self.rbac.get_permission_by_code(code)
        if permission is None:
            raise AdministrationNotFound
        result = await self.session.execute(
            select(RolePermission).where(
                RolePermission.role_id == role.id,
                RolePermission.permission_id == permission.id,
            )
        )
        assignment = result.scalar_one_or_none()
        if assignment is None:
            raise AdministrationNotFound
        await self.session.delete(assignment)
        await self.session.flush()
        await self._ensure_active_administrator_remains(tenant_id)
        await self._record(
            tenant_id=tenant_id,
            action_code=AuditActionCode.ROLE_PERMISSION_REMOVED,
            target_type="role",
            target_id=role.id,
            metadata={"permission_code": code},
        )
        return await self.get_role(tenant_id, role.id)

    async def list_permissions(self) -> list[AdminPermissionRead]:
        return [
            AdminPermissionRead(code=code, description=PERMISSION_DESCRIPTIONS[code])
            for code in sorted(PERMISSION_DESCRIPTIONS)
        ]

    async def assign_role(
        self,
        tenant_id: UUID,
        user_id: UUID,
        role_id: UUID,
    ) -> UserRole:
        user = await self.get_user(tenant_id, user_id)
        role, _ = await self.get_role(tenant_id, role_id)
        if role.status != RoleStatus.ACTIVE.value:
            raise AdministrationConflict("Inactive roles cannot be assigned.")
        try:
            assignment = await self.rbac.assign_role_to_tenant_user(tenant_id, user, role)
        except IntegrityError as exc:
            raise AdministrationConflict("Role assignment conflicts with existing state.") from exc
        except ValueError as exc:
            raise AdministrationConflict(str(exc)) from exc
        await self._record(
            tenant_id=tenant_id,
            action_code=AuditActionCode.USER_ROLE_ASSIGNED,
            target_type="user",
            target_id=user.id,
            metadata={"role_id": str(role.id)},
        )
        return assignment

    async def remove_role(self, tenant_id: UUID, user_id: UUID, role_id: UUID) -> None:
        user = await self.get_user(tenant_id, user_id)
        role, _ = await self.get_role(tenant_id, role_id)
        assignment = await self.rbac.get_user_role(tenant_id, user.id, role.id)
        if assignment is None:
            raise AdministrationNotFound
        await self.session.delete(assignment)
        await self.session.flush()
        await self._ensure_active_administrator_remains(tenant_id)
        await self._record(
            tenant_id=tenant_id,
            action_code=AuditActionCode.USER_ROLE_REMOVED,
            target_type="user",
            target_id=user.id,
            metadata={"role_id": str(role.id)},
        )

    async def _replace_role_permissions(self, role: Role, permission_codes: list[str]) -> None:
        desired = {self._validate_permission(code) for code in permission_codes}
        existing = await self._permissions_for_roles([role.id])
        existing_codes = set(existing.get(role.id, []))
        for code in sorted(existing_codes - desired):
            permission = await self.rbac.get_permission_by_code(code)
            if permission is None:
                continue
            result = await self.session.execute(
                select(RolePermission).where(
                    RolePermission.role_id == role.id,
                    RolePermission.permission_id == permission.id,
                )
            )
            assignment = result.scalar_one_or_none()
            if assignment is not None:
                await self.session.delete(assignment)
        for code in sorted(desired - existing_codes):
            permission = await self._get_or_create_permission(code)
            self.session.add(RolePermission(role_id=role.id, permission_id=permission.id))
        await self.session.flush()

    async def _get_or_create_permission(self, code: str) -> Permission:
        permission = await self.rbac.get_permission_by_code(code)
        if permission is not None:
            return permission
        try:
            return await self.rbac.create_permission(
                PermissionCreate(
                    code=code,
                    description=PERMISSION_DESCRIPTIONS[code],
                )
            )
        except IntegrityError as exc:
            raise AdministrationConflict("Permission catalog update conflicted.") from exc

    async def _permissions_for_roles(self, role_ids: list[UUID]) -> dict[UUID, list[str]]:
        if not role_ids:
            return {}
        result = await self.session.execute(
            select(RolePermission.role_id, Permission.code)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .where(RolePermission.role_id.in_(role_ids))
            .order_by(RolePermission.role_id, Permission.code)
        )
        permissions: dict[UUID, list[str]] = {}
        for role_id, code in result.all():
            permissions.setdefault(role_id, []).append(code)
        return permissions

    async def _ensure_active_administrator_remains(self, tenant_id: UUID) -> None:
        admin_users = (
            select(User.id)
            .join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .join(RolePermission, RolePermission.role_id == Role.id)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .where(
                User.tenant_id == tenant_id,
                User.status == UserStatus.ACTIVE.value,
                Role.tenant_id == tenant_id,
                Role.status == RoleStatus.ACTIVE.value,
                Permission.code.in_(TENANT_ADMIN_REQUIRED_PERMISSION_CODES),
            )
            .group_by(User.id)
            .having(
                func.count(func.distinct(Permission.code))
                == len(TENANT_ADMIN_REQUIRED_PERMISSION_CODES)
            )
            .subquery()
        )
        count = int(await self.session.scalar(select(func.count()).select_from(admin_users)) or 0)
        if count == 0:
            raise LastAdministratorProtection(
                "The tenant must retain at least one active administrator."
            )

    @staticmethod
    def _validate_permission(code: str) -> str:
        try:
            return validate_permission_code(code)
        except ValueError as exc:
            raise AdministrationValidation("Permission code is not registered.") from exc

    async def _record(
        self,
        *,
        tenant_id: UUID,
        action_code: AuditActionCode,
        target_type: str,
        target_id: UUID | None,
        metadata: dict[str, str] | None = None,
    ) -> None:
        if self.actor_user_id is None or self.request_id is None:
            raise RuntimeError("Administrative audit context is required.")
        await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=action_code,
            target_type=target_type,
            target_id=target_id,
            request_id=self.request_id,
            metadata=metadata,
        )
