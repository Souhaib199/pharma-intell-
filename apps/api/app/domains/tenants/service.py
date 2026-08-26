from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tenants.models import Tenant, TenantStatus
from app.domains.tenants.schemas import TenantCreate, TenantUpdate, validate_slug


class TenantService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_tenant(self, data: TenantCreate) -> Tenant:
        tenant = Tenant(
            **data.model_dump(),
            status=TenantStatus.ACTIVE.value,
        )
        self.session.add(tenant)
        await self.session.flush()
        await self.session.refresh(tenant)
        return tenant

    async def get_tenant(self, tenant_id: UUID) -> Tenant | None:
        return await self.session.get(Tenant, tenant_id)

    async def get_tenant_by_slug(self, slug: str) -> Tenant | None:
        statement = select(Tenant).where(Tenant.slug == validate_slug(slug))
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def update_tenant(self, tenant: Tenant, data: TenantUpdate) -> Tenant:
        update_data = data.model_dump(exclude_unset=True, exclude_none=True)
        if "status" in update_data and update_data["status"] is not None:
            update_data["status"] = update_data["status"].value

        for field, value in update_data.items():
            setattr(tenant, field, value)

        await self.session.flush()
        await self.session.refresh(tenant)
        return tenant
