"""Tenant-scoped return requests and controlled pharmaceutical restock."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.audit.models import AuditEvent
from app.domains.catalog.models import Product, ProductStatus
from app.domains.fulfillment.models import Fulfillment, FulfillmentLine
from app.domains.institutional.authorization import InstitutionalContext
from app.domains.institutional.models import (
    InstitutionInventoryBalance,
    InstitutionInventoryBatch,
    InstitutionInventoryItem,
    InstitutionInventoryLocation,
    InstitutionInventoryMovement,
)
from app.domains.inventory.models import (
    Batch,
    BatchQualityStatus,
    BatchStatus,
    InventoryBalance,
    LocationStatus,
    LocationType,
    MovementType,
    StockLocation,
    StockMovement,
)
from app.domains.logistics.models import Delivery, DeliveryStatus
from app.domains.notifications.models import NotificationSeverity
from app.domains.notifications.service import NotificationService
from app.domains.orders.models import SalesOrder, SalesOrderLine
from app.domains.portal.service import PortalContext
from app.domains.returns.models import (
    CustomerReturn,
    ReturnCategory,
    ReturnLine,
    ReturnQualityStatus,
    ReturnReceipt,
    ReturnStatus,
)
from app.domains.returns.schemas import (
    InstitutionalReturnReceiptCreate,
    ReturnCreate,
    ReturnLineRead,
    ReturnPage,
    ReturnRead,
    ReturnReceiptCreate,
    ReturnReceiptRead,
    ReturnRejectRequest,
)
from app.services.audit import AuditService


class ReturnsNotFound(Exception):
    """A return or related record is absent from the current scope."""


class ReturnsConflict(Exception):
    """A return transition conflicts with its current state."""


class ReturnsValidation(Exception):
    """A return request is invalid or unsafe."""


class ReturnsService:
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
        self.notifications = NotificationService(session, actor_user_id) if actor_user_id else None

    async def request_from_portal(self, context: PortalContext, data: ReturnCreate) -> ReturnRead:
        order = await self.session.scalar(
            select(SalesOrder)
            .where(
                SalesOrder.tenant_id == context.membership.tenant_id,
                SalesOrder.id == data.order_id,
                SalesOrder.pharmacy_id == context.membership.pharmacy_id,
            )
            .with_for_update()
        )
        if order is None:
            raise ReturnsNotFound
        if order.status in {"draft", "cancelled"}:
            raise ReturnsConflict("Only submitted orders can be returned.")
        if data.idempotency_key:
            existing = await self.session.scalar(
                select(CustomerReturn).where(
                    CustomerReturn.tenant_id == order.tenant_id,
                    CustomerReturn.pharmacy_id == order.pharmacy_id,
                    CustomerReturn.idempotency_key == data.idempotency_key,
                )
            )
            if existing is not None:
                if existing.order_id != order.id:
                    raise ReturnsConflict("Return idempotency key is already in use.")
                return await self.get_return(order.tenant_id, existing.id)
        delivery_status = await self.session.scalar(
            select(Delivery.status).where(
                Delivery.tenant_id == context.membership.tenant_id,
                Delivery.order_id == order.id,
                Delivery.pharmacy_id == context.membership.pharmacy_id,
            )
        )
        if delivery_status not in {DeliveryStatus.DISPATCHED.value, DeliveryStatus.DELIVERED.value}:
            raise ReturnsConflict("A return can be requested after dispatch.")
        if data.category != ReturnCategory.MEDICINE:
            raise ReturnsValidation("Only medicine returns are enabled in this phase.")
        lines = {
            line.id: line
            for line in (
                await self.session.scalars(
                    select(SalesOrderLine).where(
                        SalesOrderLine.tenant_id == order.tenant_id,
                        SalesOrderLine.order_id == order.id,
                    )
                )
            ).all()
        }
        requested_ids = {item.order_line_id for item in data.lines}
        if len(requested_ids) != len(data.lines) or not requested_ids.issubset(lines):
            raise ReturnsValidation("Each return line must belong to the selected order.")
        for item in data.lines:
            line = lines[item.order_line_id]
            delivered = int(
                await self.session.scalar(
                    select(func.coalesce(func.sum(FulfillmentLine.quantity), 0))
                    .join(Fulfillment, Fulfillment.id == FulfillmentLine.fulfillment_id)
                    .join(Delivery, Delivery.fulfillment_id == Fulfillment.id)
                    .where(
                        FulfillmentLine.tenant_id == order.tenant_id,
                        FulfillmentLine.order_line_id == line.id,
                        Delivery.order_id == order.id,
                        Delivery.pharmacy_id == order.pharmacy_id,
                        Delivery.status.in_(
                            {DeliveryStatus.DISPATCHED.value, DeliveryStatus.DELIVERED.value}
                        ),
                    )
                )
                or 0
            )
            returned = int(
                await self.session.scalar(
                    select(func.coalesce(func.sum(ReturnLine.quantity), 0))
                    .join(CustomerReturn, CustomerReturn.id == ReturnLine.return_id)
                    .where(
                        ReturnLine.tenant_id == order.tenant_id,
                        ReturnLine.order_line_id == line.id,
                        CustomerReturn.pharmacy_id == order.pharmacy_id,
                        CustomerReturn.order_id == order.id,
                        CustomerReturn.status != ReturnStatus.REJECTED.value,
                    )
                )
                or 0
            )
            if item.quantity > delivered - returned:
                raise ReturnsValidation(
                    "Return quantity cannot exceed delivered quantity not already returned."
                )
        customer_return = CustomerReturn(
            tenant_id=order.tenant_id,
            pharmacy_id=order.pharmacy_id,
            order_id=order.id,
            category=data.category.value,
            status=ReturnStatus.REQUESTED.value,
            reason=data.reason.strip(),
            requested_by_portal_user_id=context.user.id,
            idempotency_key=data.idempotency_key,
        )
        self.session.add(customer_return)
        await self.session.flush()
        for item in data.lines:
            self.session.add(
                ReturnLine(
                    tenant_id=order.tenant_id,
                    return_id=customer_return.id,
                    order_line_id=item.order_line_id,
                    product_id=lines[item.order_line_id].product_id,
                    quantity=item.quantity,
                    source_inventory_location_id=item.inventory_location_id,
                    source_inventory_batch_id=item.inventory_batch_id,
                )
            )
        await self.session.flush()
        await self._record(order.tenant_id, AuditActionCode.RETURN_REQUESTED, customer_return.id)
        await self._notify(
            order.tenant_id, order.pharmacy_id, "return_requested", customer_return.id
        )
        return await self.get_return(order.tenant_id, customer_return.id)

    async def request_from_institution(
        self, context: InstitutionalContext, data: ReturnCreate
    ) -> ReturnRead:
        context.require("institution.returns.create")
        if not data.idempotency_key:
            raise ReturnsValidation("Institutional return requests require an idempotency key.")
        existing = await self.session.scalar(
            select(CustomerReturn).where(
                CustomerReturn.tenant_id == context.tenant_id,
                CustomerReturn.customer_workspace_id == context.workspace.id,
                CustomerReturn.idempotency_key == data.idempotency_key,
            )
        )
        if existing is not None:
            if existing.order_id != data.order_id:
                raise ReturnsConflict("Return idempotency key is already in use.")
            return await self.get_return(context.tenant_id, existing.id)
        order = await self.session.scalar(
            select(SalesOrder)
            .where(
                SalesOrder.tenant_id == context.tenant_id,
                SalesOrder.id == data.order_id,
                SalesOrder.customer_workspace_id == context.workspace.id,
            )
            .with_for_update()
        )
        if order is None:
            raise ReturnsNotFound
        if order.status in {"draft", "cancelled"}:
            raise ReturnsConflict("Only active institutional orders can be returned.")
        if not await self.session.scalar(
            select(Delivery.id).where(
                Delivery.tenant_id == context.tenant_id,
                Delivery.order_id == order.id,
                Delivery.customer_workspace_id == context.workspace.id,
                Delivery.status == DeliveryStatus.DELIVERED.value,
            )
        ):
            raise ReturnsConflict("A return can be requested only after delivery.")
        if data.category != ReturnCategory.MEDICINE:
            raise ReturnsValidation("Equipment returns use the equipment workflow.")
        lines = {
            line.id: line
            for line in (
                await self.session.scalars(
                    select(SalesOrderLine).where(
                        SalesOrderLine.tenant_id == context.tenant_id,
                        SalesOrderLine.order_id == order.id,
                    )
                )
            ).all()
        }
        requested_ids = {item.order_line_id for item in data.lines}
        if len(requested_ids) != len(data.lines) or not requested_ids.issubset(lines):
            raise ReturnsValidation("Each return line must belong to the selected order.")
        for requested in data.lines:
            line = lines[requested.order_line_id]
            delivered = int(
                await self.session.scalar(
                    select(func.coalesce(func.sum(FulfillmentLine.quantity), 0))
                    .join(Fulfillment, Fulfillment.id == FulfillmentLine.fulfillment_id)
                    .join(Delivery, Delivery.fulfillment_id == Fulfillment.id)
                    .where(
                        FulfillmentLine.tenant_id == context.tenant_id,
                        FulfillmentLine.order_line_id == line.id,
                        Delivery.status == DeliveryStatus.DELIVERED.value,
                        Delivery.customer_workspace_id == context.workspace.id,
                    )
                )
                or 0
            )
            returned = int(
                await self.session.scalar(
                    select(func.coalesce(func.sum(ReturnLine.quantity), 0))
                    .join(CustomerReturn, CustomerReturn.id == ReturnLine.return_id)
                    .where(
                        ReturnLine.tenant_id == context.tenant_id,
                        ReturnLine.order_line_id == line.id,
                        CustomerReturn.customer_workspace_id == context.workspace.id,
                        CustomerReturn.status != ReturnStatus.REJECTED.value,
                    )
                )
                or 0
            )
            if requested.quantity > delivered - returned:
                raise ReturnsValidation(
                    "Return quantity cannot exceed delivered quantity not already returned."
                )
            if not requested.inventory_location_id or not requested.inventory_batch_id:
                raise ReturnsValidation(
                    "Institutional returns require the source inventory location and batch."
                )
            batch = await self.session.scalar(
                select(InstitutionInventoryBatch)
                .join(
                    InstitutionInventoryItem,
                    InstitutionInventoryItem.id == InstitutionInventoryBatch.item_id,
                )
                .where(
                    InstitutionInventoryBatch.tenant_id == context.tenant_id,
                    InstitutionInventoryBatch.workspace_id == context.workspace.id,
                    InstitutionInventoryBatch.id == requested.inventory_batch_id,
                    InstitutionInventoryItem.product_id == line.product_id,
                )
            )
            location = await self.session.scalar(
                select(InstitutionInventoryLocation).where(
                    InstitutionInventoryLocation.tenant_id == context.tenant_id,
                    InstitutionInventoryLocation.workspace_id == context.workspace.id,
                    InstitutionInventoryLocation.id == requested.inventory_location_id,
                    InstitutionInventoryLocation.active.is_(True),
                )
            )
            if batch is None or location is None:
                raise ReturnsValidation("The source institutional batch or location is invalid.")
            balance = await self.session.scalar(
                select(InstitutionInventoryBalance)
                .where(
                    InstitutionInventoryBalance.tenant_id == context.tenant_id,
                    InstitutionInventoryBalance.workspace_id == context.workspace.id,
                    InstitutionInventoryBalance.location_id == location.id,
                    InstitutionInventoryBalance.batch_id == batch.id,
                )
                .with_for_update()
            )
            if balance is None or balance.quantity < requested.quantity:
                raise ReturnsConflict("Institutional stock does not cover the return quantity.")
            balance.quantity -= requested.quantity
            self.session.add(
                InstitutionInventoryMovement(
                    tenant_id=context.tenant_id,
                    workspace_id=context.workspace.id,
                    item_id=batch.item_id,
                    batch_id=batch.id,
                    from_location_id=location.id,
                    to_location_id=None,
                    actor_portal_user_id=context.user_id,
                    movement_type="return",
                    quantity=requested.quantity,
                    reference=f"return-request:{data.idempotency_key or data.order_id}",
                )
            )
        customer_return = CustomerReturn(
            tenant_id=context.tenant_id,
            pharmacy_id=None,
            customer_workspace_id=context.workspace.id,
            order_id=order.id,
            category=data.category.value,
            status=ReturnStatus.REQUESTED.value,
            reason=data.reason.strip(),
            requested_by_portal_user_id=context.user_id,
            idempotency_key=data.idempotency_key,
        )
        self.session.add(customer_return)
        await self.session.flush()
        for requested in data.lines:
            self.session.add(
                ReturnLine(
                    tenant_id=context.tenant_id,
                    return_id=customer_return.id,
                    order_line_id=requested.order_line_id,
                    product_id=lines[requested.order_line_id].product_id,
                    quantity=requested.quantity,
                    source_inventory_location_id=requested.inventory_location_id,
                    source_inventory_batch_id=requested.inventory_batch_id,
                )
            )
        await self.session.flush()
        await self._record(
            context.tenant_id,
            AuditActionCode.RETURN_REQUESTED,
            customer_return.id,
            institution_action=AuditActionCode.INSTITUTION_RETURN_REQUESTED,
        )
        await self._notify_owner(
            context.tenant_id, context.workspace.id, "return_requested", customer_return.id
        )
        if self.notifications is not None and self.request_id:
            await self.notifications.emit(
                tenant_id=context.tenant_id,
                event_type="new_return_request",
                aggregate_type="customer_return",
                aggregate_id=customer_return.id,
                deduplication_key=f"internal:new-return-request:{customer_return.id}",
                notification_type="new_return_request",
                title="New institutional return request",
                message="An institutional return request is ready for review.",
                severity=NotificationSeverity.INFO,
                required_permission="commercial.returns.read",
                entity_type="return",
                entity_id=customer_return.id,
            )
        return await self.get_return(context.tenant_id, customer_return.id)

    async def list_returns(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        pharmacy_id: UUID | None = None,
        workspace_id: UUID | None = None,
    ) -> ReturnPage:
        if page < 1 or page_size < 1 or page_size > 100:
            raise ReturnsValidation("Invalid pagination parameters.")
        statement = select(CustomerReturn).where(CustomerReturn.tenant_id == tenant_id)
        if pharmacy_id is not None:
            statement = statement.where(CustomerReturn.pharmacy_id == pharmacy_id)
        if workspace_id is not None:
            statement = statement.where(CustomerReturn.customer_workspace_id == workspace_id)
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        rows = await self.session.scalars(
            statement.order_by(CustomerReturn.created_at.desc(), CustomerReturn.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return ReturnPage(
            items=[await self.get_return(tenant_id, item.id) for item in rows.all()],
            page=page,
            page_size=page_size,
            total=total,
        )

    async def get_return(
        self,
        tenant_id: UUID,
        return_id: UUID,
        pharmacy_id: UUID | None = None,
        workspace_id: UUID | None = None,
    ) -> ReturnRead:
        statement = select(CustomerReturn).where(
            CustomerReturn.tenant_id == tenant_id, CustomerReturn.id == return_id
        )
        if pharmacy_id is not None:
            statement = statement.where(CustomerReturn.pharmacy_id == pharmacy_id)
        if workspace_id is not None:
            statement = statement.where(CustomerReturn.customer_workspace_id == workspace_id)
        item = await self.session.scalar(statement)
        if item is None:
            raise ReturnsNotFound
        lines = list(
            (
                await self.session.scalars(
                    select(ReturnLine)
                    .where(ReturnLine.tenant_id == tenant_id, ReturnLine.return_id == return_id)
                    .order_by(ReturnLine.created_at, ReturnLine.id)
                )
            ).all()
        )
        receipts = list(
            (
                await self.session.scalars(
                    select(ReturnReceipt)
                    .where(
                        ReturnReceipt.tenant_id == tenant_id, ReturnReceipt.return_id == return_id
                    )
                    .order_by(ReturnReceipt.created_at, ReturnReceipt.id)
                )
            ).all()
        )
        return ReturnRead(
            id=item.id,
            pharmacy_id=item.pharmacy_id,
            customer_workspace_id=item.customer_workspace_id,
            order_id=item.order_id,
            category=ReturnCategory(item.category),
            status=ReturnStatus(item.status),
            reason=item.reason,
            rejected_reason=item.rejected_reason,
            created_at=item.created_at,
            updated_at=item.updated_at,
            lines=[
                ReturnLineRead(
                    id=line.id,
                    order_line_id=line.order_line_id,
                    product_id=line.product_id,
                    quantity=line.quantity,
                    source_inventory_location_id=line.source_inventory_location_id,
                    source_inventory_batch_id=line.source_inventory_batch_id,
                )
                for line in lines
            ],
            receipts=[
                ReturnReceiptRead(
                    id=receipt.id,
                    return_line_id=receipt.return_line_id,
                    product_id=receipt.product_id,
                    batch_id=receipt.batch_id,
                    location_id=receipt.location_id,
                    quantity=receipt.quantity,
                    quality_status=ReturnQualityStatus(receipt.quality_status),
                    sellable_quantity=receipt.sellable_quantity,
                    restocked_at=receipt.restocked_at,
                    idempotency_key=receipt.idempotency_key,
                )
                for receipt in receipts
            ],
        )

    async def authorize(self, tenant_id: UUID, return_id: UUID) -> ReturnRead:
        item = await self._locked(tenant_id, return_id)
        if item.status != ReturnStatus.REQUESTED.value:
            raise ReturnsConflict("Only requested returns can be authorized.")
        item.status = ReturnStatus.AUTHORIZED.value
        item.authorized_by = self._actor()
        await self.session.flush()
        await self._record(
            tenant_id,
            AuditActionCode.RETURN_AUTHORIZED,
            item.id,
            institution_action=AuditActionCode.INSTITUTION_RETURN_AUTHORIZED,
        )
        await self._notify_result(tenant_id, item, "return_authorized")
        return await self.get_return(tenant_id, return_id)

    async def receive(
        self, tenant_id: UUID, return_id: UUID, receipts: list[ReturnReceiptCreate]
    ) -> ReturnRead:
        item = await self._locked(tenant_id, return_id)
        if item.status != ReturnStatus.AUTHORIZED.value:
            raise ReturnsConflict("Only authorized returns can be received.")
        lines = {
            line.id: line
            for line in (
                await self.session.scalars(
                    select(ReturnLine).where(
                        ReturnLine.tenant_id == tenant_id, ReturnLine.return_id == return_id
                    )
                )
            ).all()
        }
        for data in receipts:
            if data.idempotency_key:
                existing = await self.session.scalar(
                    select(ReturnReceipt).where(
                        ReturnReceipt.tenant_id == tenant_id,
                        ReturnReceipt.return_id == return_id,
                        ReturnReceipt.idempotency_key == data.idempotency_key,
                    )
                )
                if existing is not None:
                    continue
            line = lines.get(data.return_line_id)
            if line is None or data.quantity > line.quantity:
                raise ReturnsValidation("Receipt quantity must match a return line.")
            received = int(
                await self.session.scalar(
                    select(func.coalesce(func.sum(ReturnReceipt.quantity), 0)).where(
                        ReturnReceipt.tenant_id == tenant_id,
                        ReturnReceipt.return_line_id == line.id,
                    )
                )
                or 0
            )
            if data.quantity > line.quantity - received:
                raise ReturnsValidation("Receipt quantity exceeds the remaining return quantity.")
            batch = await self.session.scalar(
                select(Batch)
                .where(
                    Batch.tenant_id == tenant_id,
                    Batch.product_id == line.product_id,
                    Batch.id == data.batch_id,
                )
                .with_for_update()
            )
            location = await self.session.scalar(
                select(StockLocation).where(
                    StockLocation.tenant_id == tenant_id,
                    StockLocation.id == data.location_id,
                )
            )
            if (
                batch is None
                or location is None
                or location.location_type != LocationType.RETURNS.value
            ):
                raise ReturnsValidation(
                    "Medicine returns require a valid batch and returns location."
                )
            balance = await self._balance(tenant_id, location.id, line.product_id, batch.id)
            balance.quantity += data.quantity
            self.session.add(
                StockMovement(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    product_id=line.product_id,
                    batch_id=batch.id,
                    source_location_id=None,
                    destination_location_id=location.id,
                    quantity=data.quantity,
                    movement_type=MovementType.RETURN_RECEIPT.value,
                    movement_group_id=item.id,
                    reference=str(item.id),
                    reason="Customer return received into quarantine",
                    actor_user_id=self._actor(),
                    occurred_at=utc_now(),
                )
            )
            self.session.add(
                ReturnReceipt(
                    tenant_id=tenant_id,
                    return_id=item.id,
                    return_line_id=line.id,
                    product_id=line.product_id,
                    batch_id=batch.id,
                    location_id=location.id,
                    quantity=data.quantity,
                    quality_status=ReturnQualityStatus.RETURN_QUARANTINE.value,
                    sellable_quantity=0,
                    received_by=self._actor(),
                    idempotency_key=data.idempotency_key,
                )
            )
        item.status = ReturnStatus.QUARANTINED.value
        item.received_by = self._actor()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.RETURN_RECEIVED, item.id)
        await self._notify_result(tenant_id, item, "return_received")
        return await self.get_return(tenant_id, return_id)

    async def receive_from_institution(
        self,
        tenant_id: UUID,
        return_id: UUID,
        receipts: list[InstitutionalReturnReceiptCreate],
    ) -> ReturnRead:
        item = await self._locked(tenant_id, return_id)
        if item.customer_workspace_id is None:
            raise ReturnsNotFound
        if item.status != ReturnStatus.AUTHORIZED.value:
            raise ReturnsConflict("Only authorized institutional returns can be received.")
        lines = {
            line.id: line
            for line in (
                await self.session.scalars(
                    select(ReturnLine).where(
                        ReturnLine.tenant_id == tenant_id, ReturnLine.return_id == return_id
                    )
                )
            ).all()
        }
        if not receipts:
            raise ReturnsValidation("At least one returned line is required.")
        for data in receipts:
            existing = await self.session.scalar(
                select(ReturnReceipt).where(
                    ReturnReceipt.tenant_id == tenant_id,
                    ReturnReceipt.return_id == return_id,
                    ReturnReceipt.idempotency_key == data.idempotency_key,
                )
            )
            if existing is not None:
                continue
            line = lines.get(data.return_line_id)
            if line is None:
                raise ReturnsValidation("Each receipt line must belong to the return.")
            returned = int(
                await self.session.scalar(
                    select(func.coalesce(func.sum(ReturnReceipt.quantity), 0)).where(
                        ReturnReceipt.tenant_id == tenant_id,
                        ReturnReceipt.return_line_id == line.id,
                    )
                )
                or 0
            )
            if data.quantity > line.quantity - returned:
                raise ReturnsValidation("Receipt quantity exceeds the authorized return quantity.")
            batch = await self.session.scalar(
                select(Batch)
                .where(
                    Batch.tenant_id == tenant_id,
                    Batch.id == data.distributor_batch_id,
                    Batch.product_id == line.product_id,
                )
                .with_for_update()
            )
            location = await self.session.scalar(
                select(StockLocation).where(
                    StockLocation.tenant_id == tenant_id,
                    StockLocation.id == data.quarantine_location_id,
                )
            )
            if (
                batch is None
                or location is None
                or location.location_type != LocationType.RETURNS.value
            ):
                raise ReturnsValidation(
                    "Institutional returns require a valid quarantine location and batch."
                )
            balance = await self._balance(tenant_id, location.id, line.product_id, batch.id)
            balance.quantity += data.quantity
            self.session.add(
                StockMovement(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    product_id=line.product_id,
                    batch_id=batch.id,
                    source_location_id=None,
                    destination_location_id=location.id,
                    quantity=data.quantity,
                    movement_type=MovementType.RETURN_RECEIPT.value,
                    movement_group_id=item.id,
                    reference=str(item.id),
                    reason="Institutional return received into quarantine",
                    actor_user_id=self._actor(),
                    occurred_at=utc_now(),
                )
            )
            self.session.add(
                ReturnReceipt(
                    tenant_id=tenant_id,
                    return_id=item.id,
                    return_line_id=line.id,
                    product_id=line.product_id,
                    batch_id=batch.id,
                    location_id=location.id,
                    institution_workspace_id=item.customer_workspace_id,
                    institution_inventory_location_id=line.source_inventory_location_id,
                    institution_inventory_batch_id=line.source_inventory_batch_id,
                    quantity=data.quantity,
                    idempotency_key=data.idempotency_key,
                    quality_status=ReturnQualityStatus.RETURN_QUARANTINE.value,
                    sellable_quantity=0,
                    received_by=self._actor(),
                )
            )
        item.status = ReturnStatus.QUARANTINED.value
        item.received_by = self._actor()
        await self.session.flush()
        await self._record(
            tenant_id,
            AuditActionCode.RETURN_RECEIVED,
            item.id,
            institution_action=AuditActionCode.INSTITUTION_RETURN_RECEIVED,
        )
        await self._notify_result(tenant_id, item, "return_received")
        return await self.get_return(tenant_id, return_id)

    async def approve_restock(
        self, tenant_id: UUID, return_id: UUID, destination_location_id: UUID
    ) -> ReturnRead:
        item = await self._locked(tenant_id, return_id)
        if item.status != ReturnStatus.QUARANTINED.value:
            raise ReturnsConflict("Only quarantined returns can be approved for restock.")
        destination = await self.session.scalar(
            select(StockLocation).where(
                StockLocation.tenant_id == tenant_id,
                StockLocation.id == destination_location_id,
                StockLocation.status == LocationStatus.ACTIVE.value,
            )
        )
        if destination is None or destination.location_type in {
            LocationType.RETURNS.value,
            LocationType.QUARANTINE.value,
        }:
            raise ReturnsValidation("Restock requires an active commercial storage location.")
        receipts = list(
            (
                await self.session.scalars(
                    select(ReturnReceipt)
                    .where(
                        ReturnReceipt.tenant_id == tenant_id,
                        ReturnReceipt.return_id == return_id,
                        ReturnReceipt.quality_status == ReturnQualityStatus.RETURN_QUARANTINE.value,
                    )
                    .with_for_update()
                )
            ).all()
        )
        if not receipts:
            raise ReturnsConflict("The return has no quarantined receipt to restock.")
        today = datetime.now(UTC).date()
        for receipt in receipts:
            batch = await self.session.scalar(
                select(Batch)
                .where(
                    Batch.tenant_id == tenant_id,
                    Batch.product_id == receipt.product_id,
                    Batch.id == receipt.batch_id,
                )
                .with_for_update()
            )
            product = await self.session.scalar(
                select(Product).where(
                    Product.tenant_id == tenant_id, Product.id == receipt.product_id
                )
            )
            if batch is None or product is None or product.status != ProductStatus.ACTIVE.value:
                raise ReturnsConflict("Restock requires an active product and batch.")
            if (
                batch.status != BatchStatus.ACTIVE.value
                or batch.quality_status != BatchQualityStatus.RELEASED.value
                or batch.expiry_date < today
            ):
                raise ReturnsConflict("Restock requires a released, non-expired batch.")
            source = await self._balance(
                tenant_id, receipt.location_id, receipt.product_id, receipt.batch_id
            )
            if source.quantity < receipt.quantity:
                raise ReturnsConflict(
                    "Returned physical stock is no longer available in quarantine."
                )
            source.quantity -= receipt.quantity
            destination_balance = await self._balance(
                tenant_id, destination.id, receipt.product_id, receipt.batch_id
            )
            destination_balance.quantity += receipt.quantity
            self.session.add(
                StockMovement(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    product_id=receipt.product_id,
                    batch_id=receipt.batch_id,
                    source_location_id=receipt.location_id,
                    destination_location_id=None,
                    quantity=receipt.quantity,
                    movement_type=MovementType.RETURN_RESTOCK_OUT.value,
                    movement_group_id=item.id,
                    reference=str(item.id),
                    reason="Approved return moved out of quarantine",
                    actor_user_id=self._actor(),
                    occurred_at=utc_now(),
                )
            )
            self.session.add(
                StockMovement(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    product_id=receipt.product_id,
                    batch_id=receipt.batch_id,
                    source_location_id=None,
                    destination_location_id=destination.id,
                    quantity=receipt.quantity,
                    movement_type=MovementType.RETURN_RESTOCK_IN.value,
                    movement_group_id=item.id,
                    reference=str(item.id),
                    reason="Approved return restocked after quality review",
                    actor_user_id=self._actor(),
                    occurred_at=utc_now(),
                )
            )
            receipt.quality_status = ReturnQualityStatus.RELEASED.value
            receipt.sellable_quantity = receipt.quantity
            receipt.restocked_at = utc_now()
        item.status = ReturnStatus.RESTOCK_APPROVED.value
        item.approved_by = self._actor()
        await self.session.flush()
        await self._record(
            tenant_id,
            AuditActionCode.RETURN_RESTOCK_APPROVED,
            item.id,
            institution_action=AuditActionCode.INSTITUTION_RETURN_RESTOCKED,
        )
        await self._notify_result(tenant_id, item, "return_restocked")
        return await self.get_return(tenant_id, return_id)

    async def reject(
        self, tenant_id: UUID, return_id: UUID, data: ReturnRejectRequest
    ) -> ReturnRead:
        item = await self._locked(tenant_id, return_id)
        if item.status in {ReturnStatus.RESTOCK_APPROVED.value, ReturnStatus.REJECTED.value}:
            raise ReturnsConflict("This return is already resolved.")
        item.status = ReturnStatus.REJECTED.value
        item.rejected_reason = data.reason.strip()
        await self.session.execute(
            update(ReturnReceipt)
            .where(ReturnReceipt.tenant_id == tenant_id, ReturnReceipt.return_id == return_id)
            .values(quality_status=ReturnQualityStatus.REJECTED.value, sellable_quantity=0)
        )
        await self.session.flush()
        await self._record(
            tenant_id,
            AuditActionCode.RETURN_REJECTED,
            item.id,
            institution_action=AuditActionCode.INSTITUTION_RETURN_REJECTED,
        )
        await self._notify_result(tenant_id, item, "return_rejected")
        return await self.get_return(tenant_id, return_id)

    async def _locked(self, tenant_id: UUID, return_id: UUID) -> CustomerReturn:
        item = await self.session.scalar(
            select(CustomerReturn)
            .where(CustomerReturn.tenant_id == tenant_id, CustomerReturn.id == return_id)
            .with_for_update()
        )
        if item is None:
            raise ReturnsNotFound
        return item

    async def _balance(
        self, tenant_id: UUID, location_id: UUID, product_id: UUID, batch_id: UUID
    ) -> InventoryBalance:
        balance = await self.session.scalar(
            select(InventoryBalance)
            .where(
                InventoryBalance.tenant_id == tenant_id,
                InventoryBalance.location_id == location_id,
                InventoryBalance.product_id == product_id,
                InventoryBalance.batch_id == batch_id,
            )
            .with_for_update()
        )
        if balance is None:
            balance = InventoryBalance(
                tenant_id=tenant_id,
                location_id=location_id,
                product_id=product_id,
                batch_id=batch_id,
                quantity=0,
            )
            self.session.add(balance)
            await self.session.flush()
        return balance

    def _actor(self) -> UUID:
        if self.actor_user_id is None:
            raise ReturnsConflict("An authenticated internal actor is required.")
        return self.actor_user_id

    async def _record(
        self,
        tenant_id: UUID,
        action: AuditActionCode,
        target_id: UUID,
        institution_action: AuditActionCode | None = None,
    ) -> AuditEvent | None:
        if self.actor_user_id is None or not self.request_id:
            return None
        action = institution_action or action
        return await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=action,
            target_type="return",
            target_id=target_id,
            request_id=self.request_id,
        )

    async def _notify(
        self, tenant_id: UUID, pharmacy_id: UUID | None, event_type: str, return_id: UUID
    ) -> None:
        if self.notifications is None or not self.request_id:
            return
        messages = {
            "return_requested": (
                "Return requested",
                "Your return request was submitted for review.",
                NotificationSeverity.INFO,
            ),
            "return_authorized": (
                "Return authorized",
                "Your return request was authorized.",
                NotificationSeverity.SUCCESS,
            ),
            "return_received": (
                "Return received",
                "Your returned items were received into quality quarantine.",
                NotificationSeverity.INFO,
            ),
            "return_restocked": (
                "Return restocked",
                "Your returned items passed review and were restocked.",
                NotificationSeverity.SUCCESS,
            ),
            "return_rejected": (
                "Return rejected",
                "Your return request was rejected after review.",
                NotificationSeverity.WARNING,
            ),
        }
        title, message, severity = messages[event_type]
        await self.notifications.emit_portal_for_pharmacy(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            event_type=event_type,
            aggregate_type="customer_return",
            aggregate_id=return_id,
            notification_type=event_type,
            title=title,
            message=message,
            severity=severity,
            entity_type="return",
            entity_id=return_id,
        )

    async def _notify_result(self, tenant_id: UUID, item: CustomerReturn, event_type: str) -> None:
        if item.customer_workspace_id is not None:
            await self._notify_owner(tenant_id, item.customer_workspace_id, event_type, item.id)
        elif item.pharmacy_id is not None:
            await self._notify(tenant_id, item.pharmacy_id, event_type, item.id)

    async def _notify_owner(
        self, tenant_id: UUID, workspace_id: UUID, event_type: str, return_id: UUID
    ) -> None:
        if self.notifications is None or not self.request_id:
            return
        messages = {
            "return_requested": (
                "Return requested",
                "A return request was submitted for review.",
                NotificationSeverity.INFO,
            ),
            "return_authorized": (
                "Return authorized",
                "Your return request was authorized.",
                NotificationSeverity.SUCCESS,
            ),
            "return_received": (
                "Return received",
                "Your returned items were received into quality quarantine.",
                NotificationSeverity.INFO,
            ),
            "return_restocked": (
                "Return restocked",
                "Your returned items passed review and were restocked.",
                NotificationSeverity.SUCCESS,
            ),
            "return_rejected": (
                "Return rejected",
                "Your return request was rejected after review.",
                NotificationSeverity.WARNING,
            ),
        }
        title, message, severity = messages[event_type]
        await self.notifications.emit_portal_for_institution(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            event_type=event_type,
            aggregate_type="customer_return",
            aggregate_id=return_id,
            event_key=f"portal:institution:return:{event_type}:{return_id}",
            title=title,
            message=message,
            severity=severity,
            required_permission="institution.commercial.orders.read",
        )
