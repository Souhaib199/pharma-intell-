"""Customer-safe equipment procurement and support workflows."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.audit.actions import AuditActionCode
from app.domains.equipment.models import (
    EquipmentAsset,
    EquipmentCatalogItem,
    EquipmentInquiry,
    EquipmentMilestone,
    EquipmentMilestoneStatus,
    EquipmentMilestoneType,
    EquipmentQuotation,
    EquipmentRequestStatus,
    SupportTicket,
)
from app.domains.equipment.schemas import (
    EquipmentInquiryCreate,
    EquipmentQuotationCreate,
    SupportTicketCreate,
)
from app.domains.professional.service import (
    ProfessionalConflict,
    ProfessionalContext,
    ProfessionalNotFound,
)
from app.services.audit import AuditService


class EquipmentService:
    def __init__(
        self, session: AsyncSession, context: ProfessionalContext, request_id: str = ""
    ) -> None:
        self.session = session
        self.context = context
        self.request_id = request_id
        self.audit = AuditService(session)

    async def list_catalog(
        self, search: str | None, category: str | None, page: int, page_size: int
    ) -> tuple[list[EquipmentCatalogItem], int]:
        self._require("equipment.read")
        query = select(EquipmentCatalogItem).where(
            EquipmentCatalogItem.tenant_id == self._tenant(), EquipmentCatalogItem.active.is_(True)
        )
        if search:
            query = query.where(EquipmentCatalogItem.name.ilike(f"%{search.strip()}%"))
        if category:
            query = query.where(EquipmentCatalogItem.category == category)
        total = int(
            await self.session.scalar(select(func.count()).select_from(query.subquery())) or 0
        )
        rows = await self.session.scalars(
            query.order_by(EquipmentCatalogItem.name)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(rows.all()), total

    async def get_catalog_item(self, equipment_id: UUID) -> EquipmentCatalogItem:
        self._require("equipment.read")
        item = await self.session.scalar(
            select(EquipmentCatalogItem).where(
                EquipmentCatalogItem.tenant_id == self._tenant(),
                EquipmentCatalogItem.id == equipment_id,
                EquipmentCatalogItem.active.is_(True),
            )
        )
        if item is None:
            raise ProfessionalNotFound
        return item

    async def create_inquiry(
        self, equipment_id: UUID, data: EquipmentInquiryCreate
    ) -> EquipmentInquiry:
        self._require("equipment.request")
        await self.get_catalog_item(equipment_id)
        inquiry = EquipmentInquiry(
            tenant_id=self._tenant(),
            workspace_id=self._workspace(),
            equipment_id=equipment_id,
            requested_by_portal_user_id=self.context.user.id,
            **data.model_dump(),
        )
        self.session.add(inquiry)
        await self.session.flush()
        await self._record(AuditActionCode.EQUIPMENT_INQUIRY_CREATED, inquiry.id)
        return inquiry

    async def list_inquiries(self) -> list[EquipmentInquiry]:
        self._require("equipment.read")
        return list(
            (
                await self.session.scalars(
                    select(EquipmentInquiry)
                    .where(
                        EquipmentInquiry.tenant_id == self._tenant(),
                        EquipmentInquiry.workspace_id == self._workspace(),
                    )
                    .order_by(EquipmentInquiry.created_at.desc())
                )
            ).all()
        )

    async def get_inquiry(self, inquiry_id: UUID) -> EquipmentInquiry:
        self._require("equipment.read")
        inquiry = await self.session.scalar(
            select(EquipmentInquiry).where(
                EquipmentInquiry.tenant_id == self._tenant(),
                EquipmentInquiry.workspace_id == self._workspace(),
                EquipmentInquiry.id == inquiry_id,
            )
        )
        if inquiry is None:
            raise ProfessionalNotFound
        return inquiry

    async def get_inquiry_detail(self, inquiry_id: UUID) -> dict:
        inquiry = await self.get_inquiry(inquiry_id)
        quotation_rows = list(
            (
                await self.session.scalars(
                    select(EquipmentQuotation)
                    .where(
                        EquipmentQuotation.tenant_id == self._tenant(),
                        EquipmentQuotation.inquiry_id == inquiry.id,
                    )
                    .order_by(EquipmentQuotation.created_at.desc())
                )
            ).all()
        )
        quotations = [self._quotation_payload(quotation) for quotation in quotation_rows]
        milestones = list(
            (
                await self.session.scalars(
                    select(EquipmentMilestone)
                    .where(
                        EquipmentMilestone.tenant_id == self._tenant(),
                        EquipmentMilestone.inquiry_id == inquiry.id,
                    )
                    .order_by(EquipmentMilestone.planned_date, EquipmentMilestone.created_at)
                )
            ).all()
        )
        assets = list(
            (
                await self.session.scalars(
                    select(EquipmentAsset)
                    .where(
                        EquipmentAsset.tenant_id == self._tenant(),
                        EquipmentAsset.workspace_id == self._workspace(),
                        EquipmentAsset.inquiry_id == inquiry.id,
                    )
                    .order_by(EquipmentAsset.created_at.desc())
                )
            ).all()
        )
        return {
            "inquiry": inquiry,
            "quotations": quotations,
            "milestones": milestones,
            "assets": assets,
        }

    @staticmethod
    def _quotation_payload(quotation: EquipmentQuotation) -> dict:
        total = (
            quotation.equipment_price * quotation.quantity
            + quotation.transport_price
            + quotation.installation_price
            + quotation.training_price
            + quotation.maintenance_price
        )
        return {
            "id": quotation.id,
            "inquiry_id": quotation.inquiry_id,
            "quantity": quotation.quantity,
            "currency_code": quotation.currency_code,
            "equipment_price": quotation.equipment_price,
            "transport_price": quotation.transport_price,
            "installation_price": quotation.installation_price,
            "training_price": quotation.training_price,
            "maintenance_price": quotation.maintenance_price,
            "valid_until": quotation.valid_until,
            "notes": quotation.notes,
            "status": quotation.status,
            "total": total,
            "created_at": quotation.created_at,
            "updated_at": quotation.updated_at,
        }

    async def accept_quotation(self, inquiry_id: UUID, quotation_id: UUID) -> EquipmentQuotation:
        self._require("equipment.request")
        inquiry = await self.get_inquiry(inquiry_id)
        quotation = await self.session.scalar(
            select(EquipmentQuotation).where(
                EquipmentQuotation.tenant_id == self._tenant(),
                EquipmentQuotation.inquiry_id == inquiry.id,
                EquipmentQuotation.id == quotation_id,
            )
        )
        if quotation is None:
            raise ProfessionalNotFound
        if quotation.valid_until is not None and quotation.valid_until < date.today():
            raise ProfessionalConflict("This quotation is no longer valid.")
        quotation.status = "accepted"
        inquiry.status = EquipmentRequestStatus.ACCEPTED.value
        await self.session.flush()
        await self._record(AuditActionCode.EQUIPMENT_QUOTATION_ACCEPTED, quotation.id)
        return quotation

    async def create_ticket(self, data: SupportTicketCreate) -> SupportTicket:
        self._require("support.write")
        if data.asset_id is not None:
            asset = await self.session.scalar(
                select(EquipmentAsset).where(
                    EquipmentAsset.tenant_id == self._tenant(),
                    EquipmentAsset.workspace_id == self._workspace(),
                    EquipmentAsset.id == data.asset_id,
                )
            )
            if asset is None:
                raise ProfessionalNotFound
        ticket = SupportTicket(
            tenant_id=self._tenant(),
            workspace_id=self._workspace(),
            created_by_portal_user_id=self.context.user.id,
            **data.model_dump(),
        )
        self.session.add(ticket)
        await self.session.flush()
        await self._record(AuditActionCode.SUPPORT_TICKET_CREATED, ticket.id)
        return ticket

    async def list_tickets(self) -> list[SupportTicket]:
        self._require("support.write")
        return list(
            (
                await self.session.scalars(
                    select(SupportTicket)
                    .where(
                        SupportTicket.tenant_id == self._tenant(),
                        SupportTicket.workspace_id == self._workspace(),
                    )
                    .order_by(SupportTicket.created_at.desc())
                )
            ).all()
        )

    async def create_quote(
        self, inquiry_id: UUID, data: EquipmentQuotationCreate
    ) -> EquipmentQuotation:
        inquiry = await self.get_inquiry(inquiry_id)
        total = (
            data.equipment_price * data.quantity
            + data.transport_price
            + data.installation_price
            + data.training_price
            + data.maintenance_price
        )
        if total < Decimal("0"):
            raise ProfessionalConflict("Quotation total is invalid.")
        quote = EquipmentQuotation(
            tenant_id=self._tenant(), inquiry_id=inquiry.id, **data.model_dump()
        )
        inquiry.status = EquipmentRequestStatus.QUOTED.value
        self.session.add(quote)
        await self.session.flush()
        await self._record(AuditActionCode.EQUIPMENT_QUOTATION_CREATED, quote.id)
        return quote

    async def add_milestone(
        self, inquiry_id: UUID, milestone_type: str, planned_date: date | None, notes: str | None
    ) -> EquipmentMilestone:
        inquiry = await self.get_inquiry(inquiry_id)
        if milestone_type not in {item.value for item in EquipmentMilestoneType}:
            raise ProfessionalConflict("Unsupported equipment milestone.")
        milestone = EquipmentMilestone(
            tenant_id=self._tenant(),
            inquiry_id=inquiry.id,
            milestone_type=milestone_type,
            planned_date=planned_date,
            customer_safe_notes=notes,
        )
        self.session.add(milestone)
        await self.session.flush()
        return milestone

    async def complete_milestone(self, milestone_id: UUID) -> EquipmentMilestone:
        milestone = await self.session.scalar(
            select(EquipmentMilestone)
            .join(
                EquipmentInquiry,
                and_(
                    EquipmentInquiry.id == EquipmentMilestone.inquiry_id,
                    EquipmentInquiry.tenant_id == EquipmentMilestone.tenant_id,
                ),
            )
            .where(
                EquipmentMilestone.id == milestone_id,
                EquipmentMilestone.tenant_id == self._tenant(),
                EquipmentInquiry.workspace_id == self._workspace(),
            )
        )
        if milestone is None:
            raise ProfessionalNotFound
        milestone.status = EquipmentMilestoneStatus.COMPLETED.value
        milestone.completed_date = date.today()
        await self.session.flush()
        return milestone

    def _require(self, capability: str) -> None:
        if not self.context.can(capability):
            raise ProfessionalConflict("Access denied")

    async def _record(self, action: AuditActionCode, target_id: UUID) -> None:
        await self.audit.record_event(
            tenant_id=self._tenant(),
            actor_user_id=self.context.user.id,
            action_code=action,
            target_type="equipment_record",
            target_id=target_id,
            request_id=self.request_id,
        )

    def _tenant(self) -> UUID:
        return self.context.user.tenant_id

    def _workspace(self) -> UUID:
        return self.context.workspace.id
