"""Recall management, exact delivery traceability, and quarantine operations."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.actions.service import ActionService
from app.domains.audit.actions import AuditActionCode
from app.domains.audit.models import AuditEvent
from app.domains.catalog.models import Product
from app.domains.customer_segments.models import CustomerWorkspace
from app.domains.fulfillment.models import Fulfillment, FulfillmentLine
from app.domains.inventory.models import (
    Batch,
    InventoryBalance,
    LocationType,
    MovementType,
    StockLocation,
    StockMovement,
)
from app.domains.inventory.service import AvailabilityService
from app.domains.logistics.models import Delivery, DeliveryStatus
from app.domains.notifications.service import NotificationService
from app.domains.orders.models import InventoryReservation, SalesOrder
from app.domains.pharmacies.models import Pharmacy
from app.domains.recalls.models import (
    MedicineRecallAcknowledgement,
    MedicineRecallBatch,
    MedicineRecallCase,
    MedicineRecallFinancialLink,
    MedicineRecallRecipient,
    MedicineRecallReturn,
    MedicineRecallTimeline,
    RecallAcknowledgementStatus,
    RecallBatchStatus,
    RecallContactStatus,
    RecallFinancialStatus,
    RecallStatus,
)
from app.domains.recalls.schemas import (
    RecallAcknowledgeRequest,
    RecallBatchScopeCreate,
    RecallCaseCreate,
    RecallCloseRequest,
    RecallFinanceLinkCreate,
    RecallReturnCreate,
)
from app.domains.receivables.models import CreditNote
from app.services.audit import AuditService


class RecallNotFound(Exception):
    """A recall resource is absent or outside the current tenant/scope."""


class RecallConflict(Exception):
    """A recall operation conflicts with a protected state or quantity."""


class RecallValidation(Exception):
    """A recall operation is invalid or cannot be reconciled safely."""


@dataclass(frozen=True, slots=True)
class RecallRecipientRecord:
    recipient: MedicineRecallRecipient
    customer_name: str
    customer_type: str
    product_name: str
    lot_number: str


@dataclass(frozen=True, slots=True)
class RecallCaseRecord:
    case: MedicineRecallCase
    batches: list[tuple[MedicineRecallBatch, Product, Batch]]
    recipients: list[RecallRecipientRecord]
    returns: list[MedicineRecallReturn]
    financial_links: list[MedicineRecallFinancialLink]
    timeline: list[MedicineRecallTimeline]


@dataclass(frozen=True, slots=True)
class RecallPageResult:
    items: list[RecallCaseRecord]
    page: int
    page_size: int
    total: int


class RecallService:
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
        self.availability = AvailabilityService(
            session,
            actions=ActionService(
                session,
                actor_user_id,
                notifications=NotificationService(session, actor_user_id)
                if actor_user_id
                else None,
            ),
        )

    async def create_case(self, tenant_id: UUID, data: RecallCaseCreate) -> RecallCaseRecord:
        if self.actor_user_id is None:
            raise RecallValidation("An authenticated actor is required.")
        case_record = MedicineRecallCase(
            tenant_id=tenant_id,
            **data.model_dump(),
            created_by=self.actor_user_id,
        )
        self.session.add(case_record)
        await self.session.flush()
        await self._timeline(tenant_id, case_record.id, "notice_created", {})
        await self._audit(tenant_id, AuditActionCode.RECALL_CREATED, case_record.id)
        return await self.get_case(tenant_id, case_record.id)

    async def add_batch(
        self, tenant_id: UUID, case_id: UUID, data: RecallBatchScopeCreate
    ) -> RecallCaseRecord:
        case = await self._locked_case(tenant_id, case_id)
        if case.status not in {RecallStatus.DRAFT.value, RecallStatus.UNDER_REVIEW.value}:
            raise RecallConflict("Affected batches can only be changed before activation.")
        existing = await self.session.scalar(
            select(MedicineRecallBatch).where(
                MedicineRecallBatch.tenant_id == tenant_id,
                MedicineRecallBatch.recall_case_id == case_id,
                MedicineRecallBatch.batch_id == data.batch_id,
            )
        )
        if existing is not None:
            return await self.get_case(tenant_id, case_id)
        batch = await self.session.scalar(
            select(Batch).where(Batch.tenant_id == tenant_id, Batch.id == data.batch_id)
        )
        if batch is None:
            raise RecallNotFound
        product = await self.session.scalar(
            select(Product).where(Product.tenant_id == tenant_id, Product.id == batch.product_id)
        )
        if product is None:
            raise RecallNotFound
        self.session.add(
            MedicineRecallBatch(
                tenant_id=tenant_id,
                recall_case_id=case_id,
                product_id=batch.product_id,
                batch_id=batch.id,
                lot_number_snapshot=batch.batch_number,
                expiry_snapshot=batch.expiry_date,
            )
        )
        await self.session.flush()
        await self._timeline(tenant_id, case_id, "scope_changed", {"batch_id": str(batch.id)})
        await self._audit(tenant_id, AuditActionCode.RECALL_SCOPE_CHANGED, case_id)
        return await self.get_case(tenant_id, case_id)

    async def review_case(self, tenant_id: UUID, case_id: UUID) -> RecallCaseRecord:
        case = await self._locked_case(tenant_id, case_id)
        if case.status != RecallStatus.DRAFT.value:
            if case.status == RecallStatus.UNDER_REVIEW.value:
                return await self.get_case(tenant_id, case_id)
            raise RecallConflict("Only draft recall cases can enter review.")
        if not await self.session.scalar(
            select(MedicineRecallBatch.id).where(
                MedicineRecallBatch.tenant_id == tenant_id,
                MedicineRecallBatch.recall_case_id == case_id,
            )
        ):
            raise RecallValidation("At least one affected batch is required.")
        case.status = RecallStatus.UNDER_REVIEW.value
        case.reviewed_by = self.actor_user_id
        await self.session.flush()
        await self._timeline(tenant_id, case_id, "approved_for_review", {})
        await self._audit(tenant_id, AuditActionCode.RECALL_REVIEWED, case_id)
        return await self.get_case(tenant_id, case_id)

    async def activate_case(self, tenant_id: UUID, case_id: UUID) -> RecallCaseRecord:
        if self.actor_user_id is None:
            raise RecallValidation("An authenticated actor is required.")
        case = await self._locked_case(tenant_id, case_id)
        if case.status == RecallStatus.ACTIVE.value:
            return await self.get_case(tenant_id, case_id)
        if case.status != RecallStatus.UNDER_REVIEW.value:
            raise RecallConflict("Only recall cases under review can be activated.")
        links = list(
            (
                await self.session.scalars(
                    select(MedicineRecallBatch)
                    .where(
                        MedicineRecallBatch.tenant_id == tenant_id,
                        MedicineRecallBatch.recall_case_id == case_id,
                    )
                    .with_for_update()
                )
            ).all()
        )
        if not links:
            raise RecallValidation("At least one affected batch is required.")
        for link in links:
            batch = await self.session.scalar(
                select(Batch)
                .where(
                    Batch.tenant_id == tenant_id,
                    Batch.id == link.batch_id,
                    Batch.product_id == link.product_id,
                )
                .with_for_update()
            )
            if batch is None:
                raise RecallNotFound
            link.quantity_on_hand_at_activation = int(
                await self.session.scalar(
                    select(func.coalesce(func.sum(InventoryBalance.quantity), 0)).where(
                        InventoryBalance.tenant_id == tenant_id,
                        InventoryBalance.product_id == link.product_id,
                        InventoryBalance.batch_id == link.batch_id,
                    )
                )
                or 0
            )
            batch.status = "blocked"
            link.status = RecallBatchStatus.BLOCKED.value
            # Blocking the batch is not enough on its own. Until this line
            # the recalled stock kept whatever availability it already had,
            # so activating a recall changed a status column while the boxes
            # stayed pickable and went out on the next round.
            await self.availability.recompute_batch(tenant_id, batch.id)
        case.status = RecallStatus.ACTIVE.value
        case.approved_by = case.reviewed_by or self.actor_user_id
        case.activated_by = self.actor_user_id
        case.activated_at = utc_now()
        await self.session.flush()
        await self._refresh_recipients(tenant_id, case_id)
        await self._timeline(tenant_id, case_id, "activated", {})
        await self._audit(tenant_id, AuditActionCode.RECALL_ACTIVATED, case_id)
        return await self.get_case(tenant_id, case_id)

    async def list_cases(
        self, tenant_id: UUID, *, page: int, page_size: int, search: str | None = None
    ) -> RecallPageResult:
        self._validate_pagination(page, page_size)
        statement = select(MedicineRecallCase).where(MedicineRecallCase.tenant_id == tenant_id)
        if search and (term := search.strip()):
            pattern = f"%{term}%"
            statement = statement.where(
                or_(
                    MedicineRecallCase.reference.ilike(pattern),
                    MedicineRecallCase.official_reference.ilike(pattern),
                    MedicineRecallCase.source_authority.ilike(pattern),
                )
            )
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        result = await self.session.execute(
            statement.order_by(MedicineRecallCase.created_at.desc(), MedicineRecallCase.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = [await self.get_case(tenant_id, item.id) for item in result.scalars().all()]
        return RecallPageResult(items, page, page_size, total)

    async def get_case(self, tenant_id: UUID, case_id: UUID) -> RecallCaseRecord:
        case = await self.session.scalar(
            select(MedicineRecallCase).where(
                MedicineRecallCase.tenant_id == tenant_id, MedicineRecallCase.id == case_id
            )
        )
        if case is None:
            raise RecallNotFound
        batches = list(
            (
                await self.session.execute(
                    select(MedicineRecallBatch, Product, Batch)
                    .join(
                        Product,
                        and_(
                            Product.tenant_id == MedicineRecallBatch.tenant_id,
                            Product.id == MedicineRecallBatch.product_id,
                        ),
                    )
                    .join(
                        Batch,
                        and_(
                            Batch.tenant_id == MedicineRecallBatch.tenant_id,
                            Batch.id == MedicineRecallBatch.batch_id,
                            Batch.product_id == MedicineRecallBatch.product_id,
                        ),
                    )
                    .where(
                        MedicineRecallBatch.tenant_id == tenant_id,
                        MedicineRecallBatch.recall_case_id == case_id,
                    )
                    .order_by(MedicineRecallBatch.lot_number_snapshot)
                )
            ).all()
        )
        recipients = await self._recipient_records(tenant_id, case_id)
        returns = list(
            (
                await self.session.scalars(
                    select(MedicineRecallReturn)
                    .where(
                        MedicineRecallReturn.tenant_id == tenant_id,
                        MedicineRecallReturn.recall_case_id == case_id,
                    )
                    .order_by(MedicineRecallReturn.received_at)
                )
            ).all()
        )
        links = list(
            (
                await self.session.scalars(
                    select(MedicineRecallFinancialLink)
                    .where(
                        MedicineRecallFinancialLink.tenant_id == tenant_id,
                        MedicineRecallFinancialLink.recall_case_id == case_id,
                    )
                    .order_by(MedicineRecallFinancialLink.created_at)
                )
            ).all()
        )
        timeline = list(
            (
                await self.session.scalars(
                    select(MedicineRecallTimeline)
                    .where(
                        MedicineRecallTimeline.tenant_id == tenant_id,
                        MedicineRecallTimeline.recall_case_id == case_id,
                    )
                    .order_by(MedicineRecallTimeline.created_at)
                )
            ).all()
        )
        return RecallCaseRecord(case, batches, recipients, returns, links, timeline)

    async def acknowledge(
        self,
        tenant_id: UUID,
        recipient_id: UUID,
        data: RecallAcknowledgeRequest,
        *,
        portal_user_id: UUID | None = None,
        expected_case_id: UUID | None = None,
        expected_pharmacy_id: UUID | None = None,
        expected_workspace_id: UUID | None = None,
    ) -> RecallRecipientRecord:
        recipient = await self._locked_recipient(tenant_id, recipient_id)
        if expected_case_id is not None and recipient.recall_case_id != expected_case_id:
            raise RecallNotFound
        if expected_pharmacy_id is not None and recipient.pharmacy_id != expected_pharmacy_id:
            raise RecallNotFound
        if expected_workspace_id is not None and recipient.workspace_id != expected_workspace_id:
            raise RecallNotFound
        existing = None
        if data.idempotency_key:
            existing = await self.session.scalar(
                select(MedicineRecallAcknowledgement).where(
                    MedicineRecallAcknowledgement.tenant_id == tenant_id,
                    MedicineRecallAcknowledgement.recipient_id == recipient_id,
                    MedicineRecallAcknowledgement.idempotency_key == data.idempotency_key,
                )
            )
        if existing is not None:
            return (
                await self._recipient_records(tenant_id, recipient.recall_case_id, recipient_id)
            )[0]
        if recipient.acknowledgement_status == RecallAcknowledgementStatus.ACKNOWLEDGED.value:
            raise RecallConflict("This recipient has already acknowledged the recall.")
        recipient.reported_remaining = data.remaining_quantity
        recipient.acknowledgement_status = (
            RecallAcknowledgementStatus.STOP_SALE_ACKNOWLEDGED.value
            if data.channel in {"phone", "manual"}
            else RecallAcknowledgementStatus.ACKNOWLEDGED.value
        )
        recipient.contact_status = (
            RecallContactStatus.NO_STOCK_REMAINING.value
            if data.remaining_quantity == 0
            else RecallContactStatus.ACKNOWLEDGED.value
        )
        recipient.acknowledged_at = utc_now()
        recipient.first_notified_at = recipient.first_notified_at or utc_now()
        recipient.contact_notes = data.notes
        self.session.add(
            MedicineRecallAcknowledgement(
                tenant_id=tenant_id,
                recipient_id=recipient_id,
                acknowledged_by_user_id=self.actor_user_id,
                acknowledged_by_portal_user_id=portal_user_id,
                channel=data.channel,
                remaining_quantity=data.remaining_quantity,
                notes=data.notes,
                idempotency_key=data.idempotency_key,
            )
        )
        await self.session.flush()
        await self._timeline(
            tenant_id,
            recipient.recall_case_id,
            "acknowledged",
            {"recipient_id": str(recipient_id), "remaining_quantity": data.remaining_quantity},
        )
        await self._audit(tenant_id, AuditActionCode.RECALL_ACKNOWLEDGED, recipient_id)
        return (await self._recipient_records(tenant_id, recipient.recall_case_id, recipient_id))[0]

    async def receive_return(
        self, tenant_id: UUID, case_id: UUID, data: RecallReturnCreate
    ) -> MedicineRecallReturn:
        if self.actor_user_id is None:
            raise RecallValidation("An authenticated actor is required.")
        case = await self._locked_case(tenant_id, case_id)
        if case.status not in {RecallStatus.ACTIVE.value, RecallStatus.CLOSING.value}:
            raise RecallConflict("Returns can only be received for an active recall.")
        existing = await self.session.scalar(
            select(MedicineRecallReturn).where(
                MedicineRecallReturn.tenant_id == tenant_id,
                MedicineRecallReturn.recipient_id == data.recipient_id,
                MedicineRecallReturn.idempotency_key == data.idempotency_key,
            )
        )
        if existing is not None:
            return existing
        recipient = await self._locked_recipient(tenant_id, data.recipient_id)
        if recipient.recall_case_id != case_id:
            raise RecallNotFound
        if data.quantity > recipient.quantity_delivered - recipient.quantity_returned:
            raise RecallValidation("Return quantity cannot exceed delivered quantity.")
        batch_link = await self.session.scalar(
            select(MedicineRecallBatch).where(
                MedicineRecallBatch.tenant_id == tenant_id,
                MedicineRecallBatch.recall_case_id == case_id,
                MedicineRecallBatch.batch_id == recipient.batch_id,
            )
        )
        if batch_link is None:
            raise RecallValidation("The return batch is not in the affected scope.")
        location = await self.session.scalar(
            select(StockLocation).where(
                StockLocation.tenant_id == tenant_id,
                StockLocation.id == data.quarantine_location_id,
                StockLocation.location_type == LocationType.QUARANTINE.value,
            )
        )
        if location is None:
            raise RecallValidation("Returns must enter an active quarantine location.")
        returned = MedicineRecallReturn(
            tenant_id=tenant_id,
            recall_case_id=case_id,
            recipient_id=recipient.id,
            product_id=batch_link.product_id,
            batch_id=recipient.batch_id,
            quantity=data.quantity,
            location_id=location.id,
            status="quarantined",
            received_by=self.actor_user_id,
            received_at=utc_now(),
            idempotency_key=data.idempotency_key,
            notes=data.notes,
        )
        self.session.add(returned)
        recipient.quantity_returned += data.quantity
        recipient.contact_status = (
            RecallContactStatus.RECONCILED.value
            if recipient.reported_remaining is not None
            and recipient.quantity_returned >= recipient.reported_remaining
            else RecallContactStatus.RETURN_IN_PROGRESS.value
        )
        await self.session.flush()
        statement = (
            insert(InventoryBalance)
            .values(
                tenant_id=tenant_id,
                location_id=location.id,
                product_id=batch_link.product_id,
                batch_id=recipient.batch_id,
                quantity=data.quantity,
                created_at=utc_now(),
                updated_at=utc_now(),
            )
            .on_conflict_do_update(
                index_elements=[
                    InventoryBalance.tenant_id,
                    InventoryBalance.location_id,
                    InventoryBalance.product_id,
                    InventoryBalance.batch_id,
                ],
                set_={
                    "quantity": InventoryBalance.quantity + data.quantity,
                    "updated_at": utc_now(),
                },
            )
        )
        await self.session.execute(statement)
        self.session.add(
            StockMovement(
                tenant_id=tenant_id,
                product_id=batch_link.product_id,
                batch_id=recipient.batch_id,
                source_location_id=None,
                destination_location_id=location.id,
                quantity=data.quantity,
                movement_type=MovementType.RETURN_RECEIPT.value,
                movement_group_id=returned.id,
                reference=case.reference,
                reason="Medicine recall return; quarantine hold",
                actor_user_id=self.actor_user_id,
                occurred_at=utc_now(),
            )
        )
        await self.session.flush()
        await self._timeline(
            tenant_id,
            case_id,
            "return_received",
            {"recipient_id": str(recipient.id), "quantity": data.quantity},
        )
        await self._audit(tenant_id, AuditActionCode.RECALL_RETURN_RECEIVED, returned.id)
        return returned

    async def link_finance(
        self, tenant_id: UUID, case_id: UUID, data: RecallFinanceLinkCreate
    ) -> MedicineRecallFinancialLink:
        if self.actor_user_id is None:
            raise RecallValidation("An authenticated actor is required.")
        case = await self._locked_case(tenant_id, case_id)
        if case.status in {RecallStatus.CLOSED.value, RecallStatus.CANCELLED.value}:
            raise RecallConflict("Closed recall history cannot receive new finance links.")
        existing = await self.session.scalar(
            select(MedicineRecallFinancialLink).where(
                MedicineRecallFinancialLink.tenant_id == tenant_id,
                MedicineRecallFinancialLink.recall_case_id == case_id,
                MedicineRecallFinancialLink.idempotency_key == data.idempotency_key,
            )
        )
        if existing is not None:
            return existing
        if data.recipient_id is not None:
            recipient = await self.session.scalar(
                select(MedicineRecallRecipient).where(
                    MedicineRecallRecipient.tenant_id == tenant_id,
                    MedicineRecallRecipient.id == data.recipient_id,
                    MedicineRecallRecipient.recall_case_id == case_id,
                )
            )
            if recipient is None:
                raise RecallNotFound
        if data.credit_note_id is not None:
            credit_note = await self.session.scalar(
                select(CreditNote).where(
                    CreditNote.tenant_id == tenant_id,
                    CreditNote.id == data.credit_note_id,
                )
            )
            if credit_note is None:
                raise RecallNotFound
        link = MedicineRecallFinancialLink(
            tenant_id=tenant_id,
            recall_case_id=case_id,
            recipient_id=data.recipient_id,
            credit_note_id=data.credit_note_id,
            status=data.status.value,
            amount=data.amount,
            currency_code=data.currency_code.upper(),
            external_reference=data.external_reference,
            notes=data.notes,
            linked_by=self.actor_user_id,
            idempotency_key=data.idempotency_key,
        )
        self.session.add(link)
        case.financial_status = data.status.value
        await self.session.flush()
        await self._timeline(tenant_id, case_id, "financial_linked", {"status": data.status.value})
        await self._audit(tenant_id, AuditActionCode.RECALL_FINANCIAL_LINKED, link.id)
        return link

    async def close_case(
        self, tenant_id: UUID, case_id: UUID, data: RecallCloseRequest
    ) -> RecallCaseRecord:
        case = await self._locked_case(tenant_id, case_id)
        if case.status == RecallStatus.CLOSED.value:
            return await self.get_case(tenant_id, case_id)
        if case.status not in {RecallStatus.ACTIVE.value, RecallStatus.CLOSING.value}:
            raise RecallConflict("Only active recalls can be closed.")
        recipients = list(
            (
                await self.session.scalars(
                    select(MedicineRecallRecipient)
                    .where(
                        MedicineRecallRecipient.tenant_id == tenant_id,
                        MedicineRecallRecipient.recall_case_id == case_id,
                    )
                    .with_for_update()
                )
            ).all()
        )
        unresolved = [
            recipient.id
            for recipient in recipients
            if recipient.acknowledgement_status
            not in {
                RecallAcknowledgementStatus.ACKNOWLEDGED.value,
                RecallAcknowledgementStatus.STOP_SALE_ACKNOWLEDGED.value,
            }
            or recipient.reported_remaining is None
            or recipient.quantity_returned < recipient.reported_remaining
        ]
        if case.financial_status in {
            RecallFinancialStatus.PENDING_REVIEW.value,
            RecallFinancialStatus.CREDIT_NOTE_PENDING.value,
        }:
            unresolved.append(case.id)
        if unresolved and not data.override:
            case.status = RecallStatus.CLOSING.value
            await self.session.flush()
            raise RecallConflict(
                f"Recall has {len(unresolved)} unresolved recipient reconciliation item(s)."
            )
        if data.override and not data.reason:
            raise RecallValidation("A closure override requires an explicit reason.")
        case.status = RecallStatus.CLOSED.value
        case.closed_at = utc_now()
        case.closure_notes = data.reason
        await self.session.flush()
        await self._timeline(
            tenant_id,
            case_id,
            "closed",
            {"override": data.override, "reason_provided": bool(data.reason)},
        )
        await self._audit(tenant_id, AuditActionCode.RECALL_CLOSED, case_id)
        return await self.get_case(tenant_id, case_id)

    async def portal_cases(
        self, tenant_id: UUID, *, pharmacy_id: UUID | None = None, workspace_id: UUID | None = None
    ) -> list[RecallCaseRecord]:
        if (pharmacy_id is None) == (workspace_id is None):
            raise RecallValidation("Exactly one customer scope is required.")
        statement = (
            select(MedicineRecallRecipient.recall_case_id)
            .join(
                MedicineRecallCase,
                and_(
                    MedicineRecallCase.tenant_id == MedicineRecallRecipient.tenant_id,
                    MedicineRecallCase.id == MedicineRecallRecipient.recall_case_id,
                ),
            )
            .where(
                MedicineRecallRecipient.tenant_id == tenant_id,
                MedicineRecallCase.status.in_(
                    (
                        RecallStatus.ACTIVE.value,
                        RecallStatus.CLOSING.value,
                        RecallStatus.CLOSED.value,
                    )
                ),
            )
        )
        if pharmacy_id is not None:
            statement = statement.where(MedicineRecallRecipient.pharmacy_id == pharmacy_id)
        else:
            statement = statement.where(MedicineRecallRecipient.workspace_id == workspace_id)
        ids = list((await self.session.scalars(statement.distinct())).all())
        result = []
        for case_id in ids:
            case = await self.get_case(tenant_id, case_id)
            case_recipients = [
                item
                for item in case.recipients
                if item.recipient.pharmacy_id == pharmacy_id
                and item.recipient.workspace_id == workspace_id
            ]
            result.append(
                RecallCaseRecord(
                    case.case,
                    case.batches,
                    case_recipients,
                    [
                        item
                        for item in case.returns
                        if any(item.recipient_id == x.recipient.id for x in case_recipients)
                    ],
                    [],
                    [],
                )
            )
        return result

    async def trace_batch(self, tenant_id: UUID, batch_id: UUID) -> dict:
        batch_row = await self.session.execute(
            select(Batch, Product)
            .join(
                Product, and_(Product.tenant_id == Batch.tenant_id, Product.id == Batch.product_id)
            )
            .where(Batch.tenant_id == tenant_id, Batch.id == batch_id)
        )
        row = batch_row.first()
        if row is None:
            raise RecallNotFound
        batch, product = row
        physical = int(
            await self.session.scalar(
                select(func.coalesce(func.sum(InventoryBalance.quantity), 0)).where(
                    InventoryBalance.tenant_id == tenant_id, InventoryBalance.batch_id == batch_id
                )
            )
            or 0
        )
        quarantine = int(
            await self.session.scalar(
                select(func.coalesce(func.sum(InventoryBalance.quantity), 0))
                .join(
                    StockLocation,
                    and_(
                        StockLocation.tenant_id == InventoryBalance.tenant_id,
                        StockLocation.id == InventoryBalance.location_id,
                    ),
                )
                .where(
                    InventoryBalance.tenant_id == tenant_id,
                    InventoryBalance.batch_id == batch_id,
                    StockLocation.location_type == LocationType.QUARANTINE.value,
                )
            )
            or 0
        )
        deliveries = await self.session.execute(
            select(FulfillmentLine, Delivery, SalesOrder, Pharmacy, CustomerWorkspace)
            .join(
                Fulfillment,
                and_(
                    Fulfillment.tenant_id == FulfillmentLine.tenant_id,
                    Fulfillment.id == FulfillmentLine.fulfillment_id,
                ),
            )
            .join(
                Delivery,
                and_(
                    Delivery.tenant_id == Fulfillment.tenant_id,
                    Delivery.fulfillment_id == Fulfillment.id,
                    Delivery.status == DeliveryStatus.DELIVERED.value,
                ),
            )
            .join(
                SalesOrder,
                and_(
                    SalesOrder.tenant_id == Delivery.tenant_id, SalesOrder.id == Delivery.order_id
                ),
            )
            .outerjoin(
                Pharmacy,
                and_(Pharmacy.tenant_id == Delivery.tenant_id, Pharmacy.id == Delivery.pharmacy_id),
            )
            .outerjoin(
                CustomerWorkspace,
                and_(
                    CustomerWorkspace.tenant_id == Delivery.tenant_id,
                    CustomerWorkspace.id == Delivery.customer_workspace_id,
                ),
            )
            .where(FulfillmentLine.tenant_id == tenant_id, FulfillmentLine.batch_id == batch_id)
            .order_by(Delivery.delivered_at, Delivery.id)
        )
        delivery_rows = []
        customers: dict[str, dict] = {}
        for line, delivery, order, pharmacy, workspace in deliveries.all():
            customer_id = pharmacy.id if pharmacy else workspace.id
            customer_name = (
                (pharmacy.trade_name or pharmacy.legal_name) if pharmacy else workspace.display_name
            )
            key = str(customer_id)
            delivery_rows.append(
                {
                    "delivery_id": delivery.id,
                    "order_id": order.id,
                    "quantity": line.quantity,
                    "delivered_at": delivery.delivered_at,
                    "customer_id": customer_id,
                    "customer_name": customer_name,
                }
            )
            customers.setdefault(
                key,
                {
                    "customer_id": customer_id,
                    "customer_name": customer_name,
                    "quantity_delivered": 0,
                },
            )["quantity_delivered"] += line.quantity
        receipts = await self.session.execute(
            select(StockMovement).where(
                StockMovement.tenant_id == tenant_id,
                StockMovement.batch_id == batch_id,
                StockMovement.movement_type == MovementType.RECEIPT.value,
            )
        )
        allocations = await self.session.execute(
            select(InventoryReservation, SalesOrder)
            .join(
                SalesOrder,
                and_(
                    SalesOrder.tenant_id == InventoryReservation.tenant_id,
                    SalesOrder.id == InventoryReservation.order_id,
                ),
            )
            .where(
                InventoryReservation.tenant_id == tenant_id,
                InventoryReservation.batch_id == batch_id,
            )
        )
        returns = await self.session.scalars(
            select(MedicineRecallReturn).where(
                MedicineRecallReturn.tenant_id == tenant_id,
                MedicineRecallReturn.batch_id == batch_id,
            )
        )
        return {
            "batch": batch,
            "product": product,
            "current_physical_quantity": physical,
            "current_quarantine_quantity": quarantine,
            "supplier_receipts": [
                {
                    "movement_id": item.id,
                    "quantity": item.quantity,
                    "occurred_at": item.occurred_at,
                    "reference": item.reference,
                }
                for item in receipts.scalars().all()
            ],
            "allocated_orders": [
                {
                    "order_id": order.id,
                    "order_number": order.order_number,
                    "quantity": reservation.quantity,
                    "status": reservation.status,
                }
                for reservation, order in allocations.all()
            ],
            "deliveries": delivery_rows,
            "customers": list(customers.values()),
            "returns": [
                {
                    "id": item.id,
                    "quantity": item.quantity,
                    "received_at": item.received_at,
                    "status": item.status,
                }
                for item in returns.all()
            ],
        }

    async def _refresh_recipients(self, tenant_id: UUID, case_id: UUID) -> None:
        links = list(
            (
                await self.session.scalars(
                    select(MedicineRecallBatch).where(
                        MedicineRecallBatch.tenant_id == tenant_id,
                        MedicineRecallBatch.recall_case_id == case_id,
                    )
                )
            ).all()
        )
        for link in links:
            deliveries = await self.session.execute(
                select(FulfillmentLine, Delivery, SalesOrder)
                .join(
                    Fulfillment,
                    and_(
                        Fulfillment.tenant_id == FulfillmentLine.tenant_id,
                        Fulfillment.id == FulfillmentLine.fulfillment_id,
                    ),
                )
                .join(
                    Delivery,
                    and_(
                        Delivery.tenant_id == Fulfillment.tenant_id,
                        Delivery.fulfillment_id == Fulfillment.id,
                        Delivery.status == DeliveryStatus.DELIVERED.value,
                    ),
                )
                .join(
                    SalesOrder,
                    and_(
                        SalesOrder.tenant_id == Delivery.tenant_id,
                        SalesOrder.id == Delivery.order_id,
                    ),
                )
                .where(
                    FulfillmentLine.tenant_id == tenant_id,
                    FulfillmentLine.batch_id == link.batch_id,
                )
            )
            for line, delivery, order in deliveries.all():
                existing = await self.session.scalar(
                    select(MedicineRecallRecipient).where(
                        MedicineRecallRecipient.tenant_id == tenant_id,
                        MedicineRecallRecipient.recall_case_id == case_id,
                        MedicineRecallRecipient.delivery_id == delivery.id,
                        MedicineRecallRecipient.batch_id == link.batch_id,
                    )
                )
                if existing is not None:
                    continue
                self.session.add(
                    MedicineRecallRecipient(
                        tenant_id=tenant_id,
                        recall_case_id=case_id,
                        pharmacy_id=order.pharmacy_id,
                        workspace_id=order.customer_workspace_id,
                        order_id=order.id,
                        delivery_id=delivery.id,
                        batch_id=link.batch_id,
                        quantity_delivered=line.quantity,
                    )
                )
        await self.session.flush()

    async def _recipient_records(
        self, tenant_id: UUID, case_id: UUID, recipient_id: UUID | None = None
    ) -> list[RecallRecipientRecord]:
        name = func.coalesce(
            Pharmacy.trade_name, Pharmacy.legal_name, CustomerWorkspace.display_name
        )
        customer_type = case(
            (MedicineRecallRecipient.pharmacy_id.is_not(None), "pharmacy"), else_="institution"
        )
        statement = (
            select(
                MedicineRecallRecipient,
                name,
                customer_type,
                Product.commercial_name,
                Batch.batch_number,
            )
            .join(
                MedicineRecallBatch,
                and_(
                    MedicineRecallBatch.tenant_id == MedicineRecallRecipient.tenant_id,
                    MedicineRecallBatch.recall_case_id == MedicineRecallRecipient.recall_case_id,
                    MedicineRecallBatch.batch_id == MedicineRecallRecipient.batch_id,
                ),
            )
            .join(
                Product,
                and_(
                    Product.tenant_id == MedicineRecallBatch.tenant_id,
                    Product.id == MedicineRecallBatch.product_id,
                ),
            )
            .join(
                Batch,
                and_(
                    Batch.tenant_id == MedicineRecallRecipient.tenant_id,
                    Batch.id == MedicineRecallRecipient.batch_id,
                ),
            )
            .outerjoin(
                Pharmacy,
                and_(
                    Pharmacy.tenant_id == MedicineRecallRecipient.tenant_id,
                    Pharmacy.id == MedicineRecallRecipient.pharmacy_id,
                ),
            )
            .outerjoin(
                CustomerWorkspace,
                and_(
                    CustomerWorkspace.tenant_id == MedicineRecallRecipient.tenant_id,
                    CustomerWorkspace.id == MedicineRecallRecipient.workspace_id,
                ),
            )
            .where(
                MedicineRecallRecipient.tenant_id == tenant_id,
                MedicineRecallRecipient.recall_case_id == case_id,
            )
        )
        if recipient_id is not None:
            statement = statement.where(MedicineRecallRecipient.id == recipient_id)
        result = await self.session.execute(statement.order_by(MedicineRecallRecipient.id))
        return [
            RecallRecipientRecord(row[0], row[1] or "Unknown customer", row[2], row[3], row[4])
            for row in result.all()
        ]

    async def _locked_case(self, tenant_id: UUID, case_id: UUID) -> MedicineRecallCase:
        case = await self.session.scalar(
            select(MedicineRecallCase)
            .where(MedicineRecallCase.tenant_id == tenant_id, MedicineRecallCase.id == case_id)
            .with_for_update()
        )
        if case is None:
            raise RecallNotFound
        return case

    async def _locked_recipient(
        self, tenant_id: UUID, recipient_id: UUID
    ) -> MedicineRecallRecipient:
        recipient = await self.session.scalar(
            select(MedicineRecallRecipient)
            .where(
                MedicineRecallRecipient.tenant_id == tenant_id,
                MedicineRecallRecipient.id == recipient_id,
            )
            .with_for_update()
        )
        if recipient is None:
            raise RecallNotFound
        return recipient

    async def _timeline(
        self, tenant_id: UUID, case_id: UUID, event_type: str, details: dict
    ) -> None:
        self.session.add(
            MedicineRecallTimeline(
                tenant_id=tenant_id,
                recall_case_id=case_id,
                event_type=event_type,
                actor_user_id=self.actor_user_id,
                details=details,
            )
        )
        await self.session.flush()

    async def _audit(
        self, tenant_id: UUID, action: AuditActionCode, target_id: UUID
    ) -> AuditEvent | None:
        if self.actor_user_id is None or not self.request_id:
            return None
        return await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=action,
            target_type="recall",
            target_id=target_id,
            request_id=self.request_id,
        )

    @staticmethod
    def _validate_pagination(page: int, page_size: int) -> None:
        if page < 1 or page_size < 1 or page_size > 100:
            raise RecallValidation("Invalid pagination parameters.")
