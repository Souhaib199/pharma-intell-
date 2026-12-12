"""Trusted operator provisioning for the first tenant administrator."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.tenancy import platform_scope
from app.domains.auth.models import UserCredential
from app.domains.rbac.permissions import FOUNDATIONAL_PERMISSION_CODES
from app.domains.rbac.schemas import PermissionCreate, RoleCreate
from app.domains.rbac.service import RBACService
from app.domains.tenants.schemas import TenantCreate
from app.domains.tenants.service import TenantService
from app.domains.users.schemas import UserCreate
from app.domains.users.service import UserService
from app.services.password_policy import validate_new_password
from app.services.passwords import PasswordHasherService
from app.services.standard_roles import StandardRolesService


class ProvisioningConflict(Exception):
    """A provisioning request conflicts with existing security state."""


@dataclass(frozen=True, slots=True)
class TenantAdminProvisioningResult:
    tenant_id: UUID
    user_id: UUID
    email: str
    role_key: str


class TenantAdminProvisioningService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.passwords = PasswordHasherService(
            time_cost=settings.password_hash_time_cost,
            memory_cost=settings.password_hash_memory_cost,
            parallelism=settings.password_hash_parallelism,
            hash_len=settings.password_hash_hash_len,
            salt_len=settings.password_hash_salt_len,
        )

    async def provision(
        self,
        *,
        tenant: TenantCreate,
        user: UserCreate,
        password: str,
    ) -> TenantAdminProvisioningResult:
        """Create all security records atomically.

        Cross-tenant by definition: this is the call that brings a tenant
        into existence, so there is no tenant to be scoped to yet. Without
        saying so, the user and role rows it writes are refused by their
        own policies and standing up a new company fails on the first
        command anyone runs.

        The scope is declared inside the transaction rather than around it,
        because `SET LOCAL` lives for exactly one transaction and this
        method owns its own.
        """

        async with self.session.begin():
            async with platform_scope(self.session):
                return await self._provision(tenant=tenant, user=user, password=password)

    async def _provision(
        self,
        *,
        tenant: TenantCreate,
        user: UserCreate,
        password: str,
    ) -> TenantAdminProvisioningResult:

        validate_new_password(password, self.settings)
        tenant_service = TenantService(self.session)
        user_service = UserService(self.session)
        rbac_service = RBACService(self.session)

        if await tenant_service.get_tenant_by_slug(tenant.slug) is not None:
            raise ProvisioningConflict("A tenant with that slug already exists.")
        if await user_service.get_user_by_email(user.email) is not None:
            raise ProvisioningConflict("A user with that email already exists.")

        created_tenant = await tenant_service.create_tenant(tenant)
        created_user = await user_service.create_user_for_tenant(created_tenant.id, user)
        self.session.add(
            UserCredential(
                user_id=created_user.id,
                password_hash=self.passwords.hash_password(password),
            )
        )
        await self.session.flush()

        role = await rbac_service.create_role_for_tenant(
            created_tenant.id,
            RoleCreate(
                name="Tenant Administrator",
                key="tenant_admin",
                description="Foundational tenant administration role.",
            ),
        )
        for code in sorted(FOUNDATIONAL_PERMISSION_CODES):
            permission = await rbac_service.get_permission_by_code(code)
            if permission is None:
                permission = await rbac_service.create_permission(
                    PermissionCreate(code=code, description=f"Application capability: {code}.")
                )
            await rbac_service.assign_permission_to_role(created_tenant.id, role, permission)

        await rbac_service.assign_role_to_tenant_user(created_tenant.id, created_user, role)
        # The administrator can then hand people a job on day one instead of
        # assembling every role, and its maker-checker splits, by hand.
        await StandardRolesService(self.session).ensure(created_tenant.id)
        return TenantAdminProvisioningResult(
            tenant_id=created_tenant.id,
            user_id=created_user.id,
            email=created_user.email,
            role_key=role.key,
        )
