"""Tenant-scoped pharmacy customer operations."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.audit.actions import AuditActionCode
from app.domains.audit.models import AuditEvent
from app.domains.pharmacies.models import Pharmacy, PharmacyStatus
from app.domains.pharmacies.schemas import PharmacyCreate, PharmacyUpdate
from app.services.audit import AuditService

PHARMACY_PAGE_SIZE_MAX = 100


class PharmacyNotFound(Exception):
    """A pharmacy is absent or outside the current tenant."""


class PharmacyConflict(Exception):
    """A pharmacy operation conflicts with existing tenant state."""


@dataclass(frozen=True, slots=True)
class PharmacyPageResult:
    items: list[Pharmacy]
    page: int
    page_size: int
    total: int


class PharmacyService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        actor_user_id: UUID | None = None,
        request_id: str | None = None,
    ) -> None:
        self.session = session
        self.actor_user_id = actor_user_id
        self.request_id = request_id
        self.audit = AuditService(session)

    async def create_pharmacy(self, tenant_id: UUID, data: PharmacyCreate) -> Pharmacy:
        existing = await self.session.scalar(
            select(Pharmacy).where(
                Pharmacy.tenant_id == tenant_id,
                Pharmacy.customer_code == data.customer_code,
            )
        )
        if existing is not None:
            raise PharmacyConflict("A pharmacy with that customer code already exists.")

        pharmacy = Pharmacy(tenant_id=tenant_id, **data.model_dump())
        self.session.add(pharmacy)
        try:
            await self.session.flush()
            await self.session.refresh(pharmacy)
        except IntegrityError as exc:
            await self.session.rollback()
            raise PharmacyConflict("A pharmacy with that customer code already exists.") from exc

        await self._record(
            tenant_id=tenant_id,
            action_code=AuditActionCode.PHARMACY_CREATED,
            target_id=pharmacy.id,
        )
        return pharmacy

    async def get_pharmacy(self, tenant_id: UUID, pharmacy_id: UUID) -> Pharmacy:
        result = await self.session.execute(
            select(Pharmacy).where(
                Pharmacy.tenant_id == tenant_id,
                Pharmacy.id == pharmacy_id,
            )
        )
        pharmacy = result.scalar_one_or_none()
        if pharmacy is None:
            raise PharmacyNotFound
        return pharmacy

    async def list_pharmacies(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        status: PharmacyStatus | None = None,
        search: str | None = None,
        region: str | None = None,
        locality: str | None = None,
    ) -> PharmacyPageResult:
        self._validate_pagination(page, page_size)
        statement = select(Pharmacy).where(Pharmacy.tenant_id == tenant_id)
        if status is not None:
            statement = statement.where(Pharmacy.status == status.value)
        if region and (term := region.strip()):
            pattern = f"%{term}%"
            statement = statement.where(
                or_(Pharmacy.region_code.ilike(pattern), Pharmacy.region_name.ilike(pattern))
            )
        if locality and (term := locality.strip()):
            statement = statement.where(Pharmacy.locality.ilike(f"%{term}%"))
        if search and (term := search.strip()):
            pattern = f"%{term}%"
            statement = statement.where(
                or_(
                    Pharmacy.customer_code.ilike(pattern.upper()),
                    Pharmacy.legal_name.ilike(pattern),
                    Pharmacy.trade_name.ilike(pattern),
                    Pharmacy.business_email.ilike(pattern.lower()),
                    Pharmacy.business_phone.ilike(pattern),
                )
            )

        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        result = await self.session.execute(
            statement.order_by(Pharmacy.created_at.desc(), Pharmacy.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return PharmacyPageResult(
            items=list(result.scalars().all()),
            page=page,
            page_size=page_size,
            total=total,
        )

    async def update_pharmacy(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        data: PharmacyUpdate,
    ) -> Pharmacy:
        pharmacy = await self.get_pharmacy(tenant_id, pharmacy_id)
        previous_status = pharmacy.status
        update_data = data.model_dump(exclude_unset=True, exclude_none=False)
        if "status" in update_data and update_data["status"] is not None:
            update_data["status"] = update_data["status"].value

        for field, value in update_data.items():
            setattr(pharmacy, field, value)
        await self.session.flush()
        await self.session.refresh(pharmacy)

        if previous_status != pharmacy.status:
            status_actions = {
                PharmacyStatus.ACTIVE.value: AuditActionCode.PHARMACY_ACTIVATED,
                PharmacyStatus.INACTIVE.value: AuditActionCode.PHARMACY_DEACTIVATED,
                PharmacyStatus.SUSPENDED.value: AuditActionCode.PHARMACY_SUSPENDED,
            }
            await self._record(
                tenant_id=tenant_id,
                action_code=status_actions[pharmacy.status],
                target_id=pharmacy.id,
            )
        if set(data.model_fields_set) - {"status"}:
            await self._record(
                tenant_id=tenant_id,
                action_code=AuditActionCode.PHARMACY_UPDATED,
                target_id=pharmacy.id,
            )
        return pharmacy

    async def _record(
        self,
        *,
        tenant_id: UUID,
        action_code: AuditActionCode,
        target_id: UUID,
    ) -> AuditEvent | None:
        if self.actor_user_id is None or not self.request_id:
            return None
        return await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=action_code,
            target_type="pharmacy",
            target_id=target_id,
            request_id=self.request_id,
        )

    @staticmethod
    def _validate_pagination(page: int, page_size: int) -> None:
        if page < 1 or page_size < 1 or page_size > PHARMACY_PAGE_SIZE_MAX:
            raise ValueError("Invalid pagination parameters.")
