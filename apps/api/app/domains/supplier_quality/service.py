"""Controlled supplier-quality disposition, return, and claim workflows."""

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.audit.models import AuditEvent
from app.domains.inventory.models import InventoryBalance, MovementType, StockMovement
from app.domains.purchasing.models import (
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseReceipt,
    PurchaseReceiptLine,
)
from app.domains.quality.models import QualityInspection
from app.domains.supplier_quality.models import (
    ClaimResolution,
    QualityDispositionStatus,
    RejectionReason,
    SupplierClaim,
    SupplierClaimStatus,
    SupplierQualityDisposition,
    SupplierQualityReturn,
    SupplierQualityReturnLine,
    SupplierQualityReturnShipment,
    SupplierQualityReturnShipmentLine,
    SupplierReturnStatus,
)
from app.domains.supplier_quality.schemas import (
    ClaimCreate,
    ClaimResolve,
    DispositionCreate,
    ReplacementReceiptLink,
    ReturnCreate,
    ReturnDispatch,
)
from app.services.audit import AuditService


class SupplierQualityNotFound(Exception):
    pass


class SupplierQualityConflict(Exception):
    pass


@dataclass(frozen=True, slots=True)
class SupplierReturnRecord:
    return_record: SupplierQualityReturn
    lines: list[SupplierQualityReturnLine]
    shipments: list[tuple[SupplierQualityReturnShipment, list[SupplierQualityReturnShipmentLine]]]


class SupplierQualityService:
    def __init__(
        self, session: AsyncSession, *, actor_user_id: UUID | None, request_id: str | None
    ) -> None:
        self.session = session
        self.actor_user_id = actor_user_id
        self.request_id = request_id
        self.audit = AuditService(session)

    async def create_disposition(
        self, tenant_id: UUID, data: DispositionCreate
    ) -> SupplierQualityDisposition:
        if data.accepted_quantity + data.rejected_quantity <= 0:
            raise SupplierQualityConflict("The inspected quantity must be greater than zero.")
        receipt_line = await self.session.scalar(
            select(PurchaseReceiptLine)
            .where(
                PurchaseReceiptLine.tenant_id == tenant_id,
                PurchaseReceiptLine.id == data.receipt_line_id,
            )
            .with_for_update()
        )
        if receipt_line is None:
            raise SupplierQualityNotFound
        if data.accepted_quantity + data.rejected_quantity != receipt_line.quantity:
            raise SupplierQualityConflict(
                "Accepted and rejected quantities must reconcile to the receipt line."
            )
        existing = await self.session.scalar(
            select(SupplierQualityDisposition).where(
                SupplierQualityDisposition.tenant_id == tenant_id,
                SupplierQualityDisposition.receipt_line_id == receipt_line.id,
            )
        )
        if existing is not None:
            raise SupplierQualityConflict("This receipt line already has a quality disposition.")
        receipt = await self.session.scalar(
            select(PurchaseReceipt).where(
                PurchaseReceipt.tenant_id == tenant_id,
                PurchaseReceipt.id == receipt_line.receipt_id,
            )
        )
        order_line = await self.session.scalar(
            select(PurchaseOrderLine).where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.id == receipt_line.purchase_order_line_id,
            )
        )
        order = await self.session.scalar(
            select(PurchaseOrder).where(
                PurchaseOrder.tenant_id == tenant_id,
                PurchaseOrder.id == order_line.purchase_order_id if order_line else None,
            )
        )
        if receipt is None or order_line is None or order is None:
            raise SupplierQualityConflict("The receipt traceability chain is incomplete.")
        if (
            receipt.supplier_id != order.supplier_id
            or receipt_line.product_id != order_line.product_id
        ):
            raise SupplierQualityConflict("The receipt traceability chain is inconsistent.")
        balance = await self.session.scalar(
            select(InventoryBalance)
            .where(
                InventoryBalance.tenant_id == tenant_id,
                InventoryBalance.location_id == receipt.location_id,
                InventoryBalance.product_id == receipt_line.product_id,
                InventoryBalance.batch_id == receipt_line.batch_id,
            )
            .with_for_update()
        )
        if balance is None or balance.quantity < receipt_line.quantity:
            raise SupplierQualityConflict("The received stock balance is unavailable.")
        if balance.available_quantity + data.accepted_quantity > balance.quantity:
            raise SupplierQualityConflict("The accepted quantity exceeds the received balance.")
        balance.available_quantity += data.accepted_quantity
        if data.inspection_id is not None:
            inspection = await self.session.scalar(
                select(QualityInspection).where(
                    QualityInspection.tenant_id == tenant_id,
                    QualityInspection.id == data.inspection_id,
                    QualityInspection.batch_id == receipt_line.batch_id,
                )
            )
            if inspection is None:
                raise SupplierQualityConflict(
                    "The quality inspection does not match the received batch."
                )
        reason = data.rejection_reason.value if data.rejection_reason else None
        status = (
            QualityDispositionStatus.REJECTED.value
            if data.accepted_quantity == 0
            else QualityDispositionStatus.PARTIALLY_ACCEPTED.value
            if data.rejected_quantity
            else QualityDispositionStatus.ACCEPTED.value
        )
        disposition = SupplierQualityDisposition(
            tenant_id=tenant_id,
            receipt_line_id=receipt_line.id,
            inspection_id=data.inspection_id,
            product_id=receipt_line.product_id,
            batch_id=receipt_line.batch_id,
            warehouse_id=receipt.warehouse_id,
            location_id=receipt.location_id,
            received_quantity=receipt_line.quantity,
            accepted_quantity=data.accepted_quantity,
            rejected_quantity=data.rejected_quantity,
            status=status,
            rejection_reason=reason,
            rejection_notes=data.rejection_notes,
            evidence_reference=data.evidence_reference,
            original_acquisition_unit_cost=order_line.unit_cost,
            currency_code=order.currency_code,
            created_by=self._require_actor(),
        )
        self.session.add(disposition)
        await self.session.flush()
        await self._record(
            tenant_id, AuditActionCode.SUPPLIER_QUALITY_DISPOSITION_RECORDED, disposition.id
        )
        return disposition

    async def create_return(self, tenant_id: UUID, data: ReturnCreate) -> SupplierReturnRecord:
        existing = await self.session.scalar(
            select(SupplierQualityReturn).where(
                SupplierQualityReturn.tenant_id == tenant_id,
                SupplierQualityReturn.creation_idempotency_key == data.idempotency_key,
            )
        )
        if existing is not None:
            return await self.get_return(tenant_id, existing.id)
        dispositions = list(
            (
                await self.session.scalars(
                    select(SupplierQualityDisposition)
                    .where(
                        SupplierQualityDisposition.tenant_id == tenant_id,
                        SupplierQualityDisposition.id.in_(data.disposition_ids),
                        SupplierQualityDisposition.rejected_quantity > 0,
                    )
                    .with_for_update()
                )
            ).all()
        )
        if len(dispositions) != len(set(data.disposition_ids)):
            raise SupplierQualityNotFound
        receipt_ids: set[UUID] = set()
        for disposition in dispositions:
            if await self.session.scalar(
                select(SupplierQualityReturnLine.id).where(
                    SupplierQualityReturnLine.tenant_id == tenant_id,
                    SupplierQualityReturnLine.disposition_id == disposition.id,
                )
            ):
                raise SupplierQualityConflict(
                    "A supplier return already exists for a rejected disposition."
                )
            receipt_line = await self.session.scalar(
                select(PurchaseReceiptLine).where(
                    PurchaseReceiptLine.tenant_id == tenant_id,
                    PurchaseReceiptLine.id == disposition.receipt_line_id,
                )
            )
            if receipt_line is None:
                raise SupplierQualityNotFound
            receipt_ids.add(receipt_line.receipt_id)
        if len(receipt_ids) != 1:
            raise SupplierQualityConflict("A supplier return must belong to one physical receipt.")
        receipt = await self.session.scalar(
            select(PurchaseReceipt).where(
                PurchaseReceipt.tenant_id == tenant_id,
                PurchaseReceipt.id == next(iter(receipt_ids)),
            )
        )
        if receipt is None:
            raise SupplierQualityNotFound
        record = SupplierQualityReturn(
            tenant_id=tenant_id,
            reference=f"SQR-{uuid4().hex[:10].upper()}",
            supplier_id=receipt.supplier_id,
            purchase_order_id=receipt.purchase_order_id,
            receipt_id=receipt.id,
            notes=data.notes,
            creation_idempotency_key=data.idempotency_key,
            created_by=self._require_actor(),
        )
        self.session.add(record)
        await self.session.flush()
        for disposition in dispositions:
            self.session.add(
                SupplierQualityReturnLine(
                    tenant_id=tenant_id,
                    return_id=record.id,
                    disposition_id=disposition.id,
                    receipt_line_id=disposition.receipt_line_id,
                    product_id=disposition.product_id,
                    batch_id=disposition.batch_id,
                    warehouse_id=disposition.warehouse_id,
                    location_id=disposition.location_id,
                    rejected_quantity=disposition.rejected_quantity,
                    rejection_reason=disposition.rejection_reason or RejectionReason.OTHER.value,
                    inspection_id=disposition.inspection_id,
                    original_acquisition_unit_cost=disposition.original_acquisition_unit_cost,
                    currency_code=disposition.currency_code,
                )
            )
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.SUPPLIER_RETURN_CREATED, record.id)
        return await self.get_return(tenant_id, record.id)

    async def list_returns(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        status: SupplierReturnStatus | None = None,
    ) -> tuple[list[SupplierReturnRecord], int]:
        statement = select(SupplierQualityReturn).where(
            SupplierQualityReturn.tenant_id == tenant_id
        )
        if status is not None:
            statement = statement.where(SupplierQualityReturn.status == status.value)
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        rows = await self.session.scalars(
            statement.order_by(SupplierQualityReturn.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return [await self.get_return(tenant_id, item.id) for item in rows.all()], total

    async def get_return(self, tenant_id: UUID, return_id: UUID) -> SupplierReturnRecord:
        record = await self.session.scalar(
            select(SupplierQualityReturn).where(
                SupplierQualityReturn.tenant_id == tenant_id, SupplierQualityReturn.id == return_id
            )
        )
        if record is None:
            raise SupplierQualityNotFound
        lines = list(
            (
                await self.session.scalars(
                    select(SupplierQualityReturnLine)
                    .where(
                        SupplierQualityReturnLine.tenant_id == tenant_id,
                        SupplierQualityReturnLine.return_id == record.id,
                    )
                    .order_by(SupplierQualityReturnLine.created_at, SupplierQualityReturnLine.id)
                )
            ).all()
        )
        shipments = list(
            (
                await self.session.scalars(
                    select(SupplierQualityReturnShipment)
                    .where(
                        SupplierQualityReturnShipment.tenant_id == tenant_id,
                        SupplierQualityReturnShipment.return_id == record.id,
                    )
                    .order_by(
                        SupplierQualityReturnShipment.created_at, SupplierQualityReturnShipment.id
                    )
                )
            ).all()
        )
        shipment_lines = (
            list(
                (
                    await self.session.scalars(
                        select(SupplierQualityReturnShipmentLine).where(
                            SupplierQualityReturnShipmentLine.tenant_id == tenant_id,
                            SupplierQualityReturnShipmentLine.shipment_id.in_(
                                [item.id for item in shipments]
                            ),
                        )
                    )
                ).all()
            )
            if shipments
            else []
        )
        grouped = {item.id: [] for item in shipments}
        for item in shipment_lines:
            grouped[item.shipment_id].append(item)
        return SupplierReturnRecord(record, lines, [(item, grouped[item.id]) for item in shipments])

    async def review_return(self, tenant_id: UUID, return_id: UUID) -> SupplierQualityReturn:
        record = await self._lock_return(tenant_id, return_id)
        self._transition(record, SupplierReturnStatus.DRAFT, SupplierReturnStatus.UNDER_REVIEW)
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.SUPPLIER_RETURN_REVIEWED, record.id)
        return record

    async def approve_return(
        self, tenant_id: UUID, return_id: UUID, idempotency_key: str
    ) -> SupplierQualityReturn:
        record = await self._lock_return(tenant_id, return_id)
        if (
            record.status == SupplierReturnStatus.APPROVED.value
            and record.approval_idempotency_key == idempotency_key
        ):
            return record
        self._transition(record, SupplierReturnStatus.UNDER_REVIEW, SupplierReturnStatus.APPROVED)
        record.approval_idempotency_key = idempotency_key
        record.approved_by = self._require_actor()
        record.approved_at = utc_now()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.SUPPLIER_RETURN_APPROVED, record.id)
        return record

    async def dispatch_return(
        self, tenant_id: UUID, return_id: UUID, data: ReturnDispatch
    ) -> SupplierReturnRecord:
        record = await self._lock_return(tenant_id, return_id)
        previous = await self.session.scalar(
            select(SupplierQualityReturnShipment).where(
                SupplierQualityReturnShipment.tenant_id == tenant_id,
                SupplierQualityReturnShipment.idempotency_key == data.idempotency_key,
            )
        )
        if previous is not None:
            return await self.get_return(tenant_id, record.id)
        if record.status not in {
            SupplierReturnStatus.APPROVED.value,
            SupplierReturnStatus.READY_TO_RETURN.value,
            SupplierReturnStatus.DISPATCHED.value,
        }:
            raise SupplierQualityConflict("Only an approved supplier return can be dispatched.")
        return_lines = {
            line.id: line
            for line in list(
                (
                    await self.session.scalars(
                        select(SupplierQualityReturnLine)
                        .where(
                            SupplierQualityReturnLine.tenant_id == tenant_id,
                            SupplierQualityReturnLine.return_id == record.id,
                        )
                        .with_for_update()
                    )
                ).all()
            )
        }
        if len({item.return_line_id for item in data.lines}) != len(data.lines):
            raise SupplierQualityConflict("A return line may appear only once in a shipment.")
        shipment = SupplierQualityReturnShipment(
            tenant_id=tenant_id,
            return_id=record.id,
            shipment_reference=data.shipment_reference.strip(),
            idempotency_key=data.idempotency_key,
            created_by=self._require_actor(),
        )
        self.session.add(shipment)
        await self.session.flush()
        for item in data.lines:
            line = return_lines.get(item.return_line_id)
            if line is None:
                raise SupplierQualityNotFound
            remaining = line.rejected_quantity - line.returned_quantity
            if item.quantity > remaining:
                raise SupplierQualityConflict(
                    "The dispatch quantity exceeds the rejected quantity."
                )
            balance = await self.session.scalar(
                select(InventoryBalance)
                .where(
                    InventoryBalance.tenant_id == tenant_id,
                    InventoryBalance.location_id == line.location_id,
                    InventoryBalance.product_id == line.product_id,
                    InventoryBalance.batch_id == line.batch_id,
                )
                .with_for_update()
            )
            if balance is None or balance.quantity < item.quantity:
                raise SupplierQualityConflict(
                    "Rejected stock is no longer available at its recorded location."
                )
            if balance.quantity - balance.available_quantity < item.quantity:
                raise SupplierQualityConflict(
                    "Only rejected or held stock can be dispatched in this return."
                )
            balance.quantity -= item.quantity
            movement = StockMovement(
                tenant_id=tenant_id,
                product_id=line.product_id,
                batch_id=line.batch_id,
                source_location_id=line.location_id,
                quantity=item.quantity,
                movement_type=MovementType.SUPPLIER_QUALITY_RETURN.value,
                movement_group_id=shipment.id,
                reference=record.reference,
                reason="Supplier quality return",
                actor_user_id=self._require_actor(),
            )
            self.session.add(movement)
            self.session.add(
                SupplierQualityReturnShipmentLine(
                    tenant_id=tenant_id,
                    shipment_id=shipment.id,
                    return_line_id=line.id,
                    quantity=item.quantity,
                )
            )
            line.returned_quantity += item.quantity
        record.status = SupplierReturnStatus.DISPATCHED.value
        record.dispatched_at = record.dispatched_at or utc_now()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.SUPPLIER_RETURN_DISPATCHED, record.id)
        return await self.get_return(tenant_id, record.id)

    async def supplier_received(
        self, tenant_id: UUID, return_id: UUID, idempotency_key: str
    ) -> SupplierReturnRecord:
        record = await self._lock_return(tenant_id, return_id)
        if (
            record.status == SupplierReturnStatus.SUPPLIER_RECEIVED.value
            and record.supplier_received_idempotency_key == idempotency_key
        ):
            return await self.get_return(tenant_id, record.id)
        if record.status != SupplierReturnStatus.DISPATCHED.value:
            raise SupplierQualityConflict(
                "The supplier return must be dispatched before acknowledgement."
            )
        lines = list(
            (
                await self.session.scalars(
                    select(SupplierQualityReturnLine).where(
                        SupplierQualityReturnLine.tenant_id == tenant_id,
                        SupplierQualityReturnLine.return_id == record.id,
                    )
                )
            ).all()
        )
        if any(line.returned_quantity != line.rejected_quantity for line in lines):
            raise SupplierQualityConflict(
                "All rejected quantities must be dispatched before supplier acknowledgement."
            )
        now = utc_now()
        shipments = list(
            (
                await self.session.scalars(
                    select(SupplierQualityReturnShipment)
                    .where(
                        SupplierQualityReturnShipment.tenant_id == tenant_id,
                        SupplierQualityReturnShipment.return_id == record.id,
                    )
                    .with_for_update()
                )
            ).all()
        )
        for shipment in shipments:
            shipment.status = "supplier_received"
            shipment.supplier_received_at = now
            shipment.received_by = self._require_actor()
        record.status = SupplierReturnStatus.SUPPLIER_RECEIVED.value
        record.supplier_received_at = now
        record.supplier_received_idempotency_key = idempotency_key
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.SUPPLIER_RETURN_SUPPLIER_RECEIVED, record.id)
        return await self.get_return(tenant_id, record.id)

    async def close_return(
        self, tenant_id: UUID, return_id: UUID, idempotency_key: str
    ) -> SupplierQualityReturn:
        record = await self._lock_return(tenant_id, return_id)
        if (
            record.status == SupplierReturnStatus.CLOSED.value
            and record.close_idempotency_key == idempotency_key
        ):
            return record
        claim = await self.session.scalar(
            select(SupplierClaim).where(
                SupplierClaim.tenant_id == tenant_id, SupplierClaim.return_id == record.id
            )
        )
        if (
            record.status != SupplierReturnStatus.SUPPLIER_RECEIVED.value
            or claim is None
            or claim.status
            not in {
                SupplierClaimStatus.RESOLVED.value,
                SupplierClaimStatus.REJECTED.value,
                SupplierClaimStatus.CANCELLED.value,
            }
        ):
            raise SupplierQualityConflict(
                "A supplier return requires supplier acknowledgement and claim "
                "reconciliation before closure."
            )
        record.status = SupplierReturnStatus.CLOSED.value
        record.closed_at = utc_now()
        record.close_idempotency_key = idempotency_key
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.SUPPLIER_RETURN_CLOSED, record.id)
        return record

    async def create_claim(self, tenant_id: UUID, data: ClaimCreate) -> SupplierClaim:
        record = await self._lock_return(tenant_id, data.return_id)
        if record.status not in {
            SupplierReturnStatus.SUPPLIER_RECEIVED.value,
            SupplierReturnStatus.RECONCILING.value,
            SupplierReturnStatus.CLOSED.value,
        }:
            raise SupplierQualityConflict(
                "A claim can be opened after supplier receipt acknowledgement."
            )
        existing = await self.session.scalar(
            select(SupplierClaim).where(
                SupplierClaim.tenant_id == tenant_id, SupplierClaim.return_id == record.id
            )
        )
        if existing is not None:
            return existing
        lines = list(
            (
                await self.session.scalars(
                    select(SupplierQualityReturnLine).where(
                        SupplierQualityReturnLine.tenant_id == tenant_id,
                        SupplierQualityReturnLine.return_id == record.id,
                    )
                )
            ).all()
        )
        currencies = {line.currency_code for line in lines}
        if len(currencies - {None}) > 1:
            raise SupplierQualityConflict("A claim cannot combine multiple currencies.")
        claim_value = (
            None
            if any(line.original_acquisition_unit_cost is None for line in lines)
            else sum(
                (line.original_acquisition_unit_cost or Decimal("0")) * line.rejected_quantity
                for line in lines
            )
        )
        claim = SupplierClaim(
            tenant_id=tenant_id,
            return_id=record.id,
            reference=f"SCL-{uuid4().hex[:10].upper()}",
            claimed_quantity=sum(line.rejected_quantity for line in lines),
            claim_value=claim_value,
            currency_code=next(iter(currencies - {None}), None),
            resolution_notes=data.notes,
            created_by=self._require_actor(),
        )
        self.session.add(claim)
        record.status = SupplierReturnStatus.RECONCILING.value
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.SUPPLIER_CLAIM_CREATED, claim.id)
        return claim

    async def list_claims(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        status: SupplierClaimStatus | None = None,
    ) -> tuple[list[SupplierClaim], int]:
        statement = select(SupplierClaim).where(SupplierClaim.tenant_id == tenant_id)
        if status is not None:
            statement = statement.where(SupplierClaim.status == status.value)
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        result = await self.session.scalars(
            statement.order_by(SupplierClaim.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(result.all()), total

    async def submit_claim(
        self, tenant_id: UUID, claim_id: UUID, idempotency_key: str
    ) -> SupplierClaim:
        claim = await self._lock_claim(tenant_id, claim_id)
        if (
            claim.status == SupplierClaimStatus.SUBMITTED.value
            and claim.submit_idempotency_key == idempotency_key
        ):
            return claim
        self._claim_transition(claim, SupplierClaimStatus.OPEN, SupplierClaimStatus.SUBMITTED)
        claim.submit_idempotency_key = idempotency_key
        claim.submitted_by = self._require_actor()
        claim.submitted_at = utc_now()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.SUPPLIER_CLAIM_SUBMITTED, claim.id)
        return claim

    async def acknowledge_claim(self, tenant_id: UUID, claim_id: UUID) -> SupplierClaim:
        claim = await self._lock_claim(tenant_id, claim_id)
        self._claim_transition(
            claim, SupplierClaimStatus.SUBMITTED, SupplierClaimStatus.SUPPLIER_ACKNOWLEDGED
        )
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.SUPPLIER_CLAIM_ACKNOWLEDGED, claim.id)
        return claim

    async def resolve_claim(
        self, tenant_id: UUID, claim_id: UUID, data: ClaimResolve
    ) -> SupplierClaim:
        claim = await self._lock_claim(tenant_id, claim_id)
        if (
            claim.status == SupplierClaimStatus.RESOLUTION_AGREED.value
            and claim.resolution_idempotency_key == data.idempotency_key
        ):
            return claim
        if claim.status not in {
            SupplierClaimStatus.SUBMITTED.value,
            SupplierClaimStatus.SUPPLIER_ACKNOWLEDGED.value,
            SupplierClaimStatus.UNDER_REVIEW.value,
            SupplierClaimStatus.RESOLUTION_AGREED.value,
        }:
            raise SupplierQualityConflict("The claim is not ready for resolution.")
        claim.resolution_type = data.resolution_type.value
        claim.resolution_reference = data.resolution_reference
        claim.resolution_notes = data.resolution_notes
        claim.replacement_expected_quantity = data.replacement_expected_quantity
        claim.resolution_idempotency_key = data.idempotency_key
        if data.resolution_type in {
            ClaimResolution.REPLACEMENT,
            ClaimResolution.PARTIAL_REPLACEMENT,
        }:
            claim.status = SupplierClaimStatus.RESOLUTION_AGREED.value
        else:
            claim.status = SupplierClaimStatus.RESOLVED.value
            claim.resolved_by = self._require_actor()
            claim.resolved_at = utc_now()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.SUPPLIER_CLAIM_RESOLUTION_RECORDED, claim.id)
        return claim

    async def link_replacement_receipt(
        self, tenant_id: UUID, claim_id: UUID, data: ReplacementReceiptLink
    ) -> SupplierClaim:
        claim = await self._lock_claim(tenant_id, claim_id)
        if (
            claim.status != SupplierClaimStatus.RESOLUTION_AGREED.value
            or claim.resolution_type
            not in {ClaimResolution.REPLACEMENT.value, ClaimResolution.PARTIAL_REPLACEMENT.value}
        ):
            raise SupplierQualityConflict(
                "A replacement receipt can only be linked to an agreed replacement resolution."
            )
        if claim.replacement_idempotency_key == data.idempotency_key:
            return claim
        if (
            data.quantity
            > claim.replacement_expected_quantity - claim.replacement_received_quantity
        ):
            raise SupplierQualityConflict(
                "The replacement receipt quantity exceeds the expected quantity."
            )
        receipt = await self.session.scalar(
            select(PurchaseReceipt).where(
                PurchaseReceipt.tenant_id == tenant_id, PurchaseReceipt.id == data.receipt_id
            )
        )
        original = await self.session.scalar(
            select(SupplierQualityReturn).where(
                SupplierQualityReturn.tenant_id == tenant_id,
                SupplierQualityReturn.id == claim.return_id,
            )
        )
        if receipt is None or original is None or receipt.supplier_id != original.supplier_id:
            raise SupplierQualityConflict(
                "The replacement receipt must come from the original supplier."
            )
        claim.replacement_receipt_id = receipt.id
        claim.replacement_received_quantity += data.quantity
        claim.replacement_idempotency_key = data.idempotency_key
        if claim.replacement_received_quantity == claim.replacement_expected_quantity:
            claim.status = SupplierClaimStatus.RESOLVED.value
            claim.resolved_by = self._require_actor()
            claim.resolved_at = utc_now()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.SUPPLIER_CLAIM_REPLACEMENT_LINKED, claim.id)
        return claim

    async def _lock_return(self, tenant_id: UUID, return_id: UUID) -> SupplierQualityReturn:
        record = await self.session.scalar(
            select(SupplierQualityReturn)
            .where(
                SupplierQualityReturn.tenant_id == tenant_id, SupplierQualityReturn.id == return_id
            )
            .with_for_update()
        )
        if record is None:
            raise SupplierQualityNotFound
        return record

    async def _lock_claim(self, tenant_id: UUID, claim_id: UUID) -> SupplierClaim:
        claim = await self.session.scalar(
            select(SupplierClaim)
            .where(SupplierClaim.tenant_id == tenant_id, SupplierClaim.id == claim_id)
            .with_for_update()
        )
        if claim is None:
            raise SupplierQualityNotFound
        return claim

    def _require_actor(self) -> UUID:
        if self.actor_user_id is None:
            raise SupplierQualityConflict("Authentication required.")
        return self.actor_user_id

    @staticmethod
    def _transition(
        record: SupplierQualityReturn, expected: SupplierReturnStatus, target: SupplierReturnStatus
    ) -> None:
        if record.status != expected.value:
            raise SupplierQualityConflict(
                f"Only {expected.value} returns can move to {target.value}."
            )
        record.status = target.value

    @staticmethod
    def _claim_transition(
        record: SupplierClaim, expected: SupplierClaimStatus, target: SupplierClaimStatus
    ) -> None:
        if record.status != expected.value:
            raise SupplierQualityConflict(
                f"Only {expected.value} claims can move to {target.value}."
            )
        record.status = target.value

    async def _record(
        self, tenant_id: UUID, action_code: AuditActionCode, target_id: UUID
    ) -> AuditEvent | None:
        if self.actor_user_id is None or not self.request_id:
            return None
        return await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=action_code,
            target_type="supplier_quality",
            target_id=target_id,
            request_id=self.request_id,
            metadata={},
        )
