"""Atomic physical fulfillment of tenant-scoped allocated orders."""

from collections import defaultdict
from dataclasses import dataclass
from uuid import UUID, uuid4

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.audit.models import AuditEvent
from app.domains.catalog.models import Product
from app.domains.fulfillment.models import Fulfillment, FulfillmentLine, FulfillmentStatus
from app.domains.fulfillment.schemas import FulfillmentCreate
from app.domains.inventory.models import (
    Batch,
    InventoryBalance,
    MovementType,
    StockLocation,
    StockMovement,
    Warehouse,
    WarehouseStatus,
)
from app.domains.notifications.models import NotificationSeverity
from app.domains.notifications.service import NotificationService
from app.domains.orders.models import (
    AllocationStatus,
    InventoryReservation,
    OrderStatus,
    ReservationStatus,
    SalesOrder,
    SalesOrderLine,
)
from app.domains.orders.progress import refresh_order_status
from app.domains.pharmacies.models import Pharmacy
from app.services.audit import AuditService

PAGE_SIZE_MAX = 100


class FulfillmentNotFound(Exception):
    """A fulfillment resource is absent or outside the current tenant."""


class FulfillmentConflict(Exception):
    """A physical fulfillment cannot proceed from the current state."""


@dataclass(frozen=True, slots=True)
class FulfillmentLineRecord:
    line: FulfillmentLine
    product: Product
    batch: Batch
    location: StockLocation


@dataclass(frozen=True, slots=True)
class FulfillmentRecord:
    fulfillment: Fulfillment
    order: SalesOrder
    pharmacy: Pharmacy
    warehouse: Warehouse
    lines: list[FulfillmentLineRecord]


@dataclass(frozen=True, slots=True)
class FulfillmentPageResult:
    items: list[FulfillmentRecord]
    page: int
    page_size: int
    total: int


class FulfillmentService:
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

    async def fulfill_order(
        self, tenant_id: UUID, order_id: UUID, data: FulfillmentCreate
    ) -> FulfillmentRecord:
        if self.actor_user_id is None:
            raise FulfillmentConflict("An authenticated actor is required for fulfillment.")
        order = await self.session.scalar(
            select(SalesOrder)
            .where(SalesOrder.tenant_id == tenant_id, SalesOrder.id == order_id)
            .with_for_update()
        )
        if order is None:
            raise FulfillmentNotFound
        if order.status != OrderStatus.CONFIRMED.value:
            raise FulfillmentConflict("Only confirmed orders can be fulfilled.")
        if order.allocation_status != AllocationStatus.ALLOCATED.value:
            raise FulfillmentConflict("The order must be allocated before fulfillment.")
        if await self.session.scalar(
            select(Fulfillment).where(
                Fulfillment.tenant_id == tenant_id, Fulfillment.order_id == order_id
            )
        ):
            raise FulfillmentConflict("This order already has a fulfillment record.")
        warehouse = await self.session.scalar(
            select(Warehouse).where(
                Warehouse.tenant_id == tenant_id,
                Warehouse.id == data.warehouse_id,
                Warehouse.status == WarehouseStatus.ACTIVE.value,
            )
        )
        if warehouse is None:
            raise FulfillmentNotFound

        lines_result = await self.session.execute(
            select(SalesOrderLine).where(
                SalesOrderLine.tenant_id == tenant_id, SalesOrderLine.order_id == order_id
            )
        )
        order_lines = {line.id: line for line in lines_result.scalars().all()}
        if not order_lines:
            raise FulfillmentConflict("The order has no lines to fulfill.")
        reservations_result = await self.session.execute(
            select(InventoryReservation, StockLocation)
            .join(
                StockLocation,
                and_(
                    StockLocation.tenant_id == InventoryReservation.tenant_id,
                    StockLocation.id == InventoryReservation.location_id,
                ),
            )
            .where(
                InventoryReservation.tenant_id == tenant_id,
                InventoryReservation.order_id == order_id,
                InventoryReservation.status == ReservationStatus.ACTIVE.value,
            )
            .order_by(
                InventoryReservation.product_id,
                InventoryReservation.batch_id,
                InventoryReservation.location_id,
            )
            .with_for_update()
        )
        reservations = reservations_result.all()
        if not reservations:
            raise FulfillmentConflict("The order has no active reservations to fulfill.")
        reserved_by_line: dict[UUID, int] = defaultdict(int)
        for reservation, location in reservations:
            order_line = order_lines.get(reservation.order_line_id)
            if order_line is None or order_line.product_id != reservation.product_id:
                raise FulfillmentConflict("A reservation does not match the order lines.")
            if location.warehouse_id != warehouse.id:
                raise FulfillmentConflict("All reservations must be prepared from one warehouse.")
            reserved_by_line[order_line.id] += reservation.quantity
        if any(
            reserved_by_line.get(line.id, 0) != line.requested_quantity
            for line in order_lines.values()
        ):
            raise FulfillmentConflict("All allocated order lines must be fully reserved.")

        fulfillment = Fulfillment(
            tenant_id=tenant_id,
            order_id=order_id,
            warehouse_id=warehouse.id,
            status=FulfillmentStatus.PREPARED.value,
            created_by=self.actor_user_id,
            prepared_by=self.actor_user_id,
            prepared_at=utc_now(),
        )
        self.session.add(fulfillment)
        await self.session.flush()
        for reservation, _location in reservations:
            balance = await self.session.scalar(
                select(InventoryBalance)
                .where(
                    InventoryBalance.tenant_id == tenant_id,
                    InventoryBalance.location_id == reservation.location_id,
                    InventoryBalance.product_id == reservation.product_id,
                    InventoryBalance.batch_id == reservation.batch_id,
                )
                .with_for_update()
            )
            if balance is None or balance.available_quantity < reservation.quantity:
                raise FulfillmentConflict("Physical stock no longer covers this reservation.")
            balance.quantity -= reservation.quantity
            balance.available_quantity -= reservation.quantity
            reservation.status = ReservationStatus.CONSUMED.value
            reservation.consumed_at = utc_now()
            movement = StockMovement(
                id=uuid4(),
                tenant_id=tenant_id,
                product_id=reservation.product_id,
                batch_id=reservation.batch_id,
                source_location_id=reservation.location_id,
                destination_location_id=None,
                quantity=reservation.quantity,
                movement_type=MovementType.ORDER_FULFILLMENT.value,
                movement_group_id=fulfillment.id,
                reference=order.order_number,
                reason="Physical fulfillment of allocated order",
                actor_user_id=self.actor_user_id,
                occurred_at=utc_now(),
            )
            self.session.add(movement)
            self.session.add(
                FulfillmentLine(
                    tenant_id=tenant_id,
                    fulfillment_id=fulfillment.id,
                    reservation_id=reservation.id,
                    order_line_id=reservation.order_line_id,
                    product_id=reservation.product_id,
                    batch_id=reservation.batch_id,
                    location_id=reservation.location_id,
                    quantity=reservation.quantity,
                )
            )
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.FULFILLMENT_CREATED, fulfillment.id)
        # The order the pharmacy is watching has to move too. Before this,
        # the five downstream statuses were declared and never written, so
        # the portal read "confirmed" from ordering until long after the
        # boxes were on the counter.
        await refresh_order_status(self.session, tenant_id, order.id)
        await self._record(tenant_id, AuditActionCode.FULFILLMENT_COMPLETED, fulfillment.id)
        await self._notify_portal(
            tenant_id,
            order.pharmacy_id,
            "order_preparing",
            order.id,
            "Order preparing",
            "Your order is being prepared for delivery.",
            NotificationSeverity.INFO,
        )
        return await self.get_fulfillment(tenant_id, fulfillment.id)

    async def get_fulfillment(self, tenant_id: UUID, fulfillment_id: UUID) -> FulfillmentRecord:
        result = await self.session.execute(
            select(Fulfillment, SalesOrder, Pharmacy, Warehouse)
            .join(
                SalesOrder,
                and_(
                    SalesOrder.tenant_id == Fulfillment.tenant_id,
                    SalesOrder.id == Fulfillment.order_id,
                ),
            )
            .join(
                Pharmacy,
                and_(
                    Pharmacy.tenant_id == SalesOrder.tenant_id,
                    Pharmacy.id == SalesOrder.pharmacy_id,
                ),
            )
            .join(
                Warehouse,
                and_(
                    Warehouse.tenant_id == Fulfillment.tenant_id,
                    Warehouse.id == Fulfillment.warehouse_id,
                ),
            )
            .where(Fulfillment.tenant_id == tenant_id, Fulfillment.id == fulfillment_id)
        )
        row = result.first()
        if row is None:
            raise FulfillmentNotFound
        lines_result = await self.session.execute(
            select(FulfillmentLine, Product, Batch, StockLocation)
            .join(
                Product,
                and_(
                    Product.tenant_id == FulfillmentLine.tenant_id,
                    Product.id == FulfillmentLine.product_id,
                ),
            )
            .join(
                Batch,
                and_(
                    Batch.tenant_id == FulfillmentLine.tenant_id,
                    Batch.id == FulfillmentLine.batch_id,
                    Batch.product_id == FulfillmentLine.product_id,
                ),
            )
            .join(
                StockLocation,
                and_(
                    StockLocation.tenant_id == FulfillmentLine.tenant_id,
                    StockLocation.id == FulfillmentLine.location_id,
                ),
            )
            .where(
                FulfillmentLine.tenant_id == tenant_id,
                FulfillmentLine.fulfillment_id == fulfillment_id,
            )
            .order_by(Batch.expiry_date, Batch.id)
        )
        return FulfillmentRecord(
            row[0],
            row[1],
            row[2],
            row[3],
            [
                FulfillmentLineRecord(item[0], item[1], item[2], item[3])
                for item in lines_result.all()
            ],
        )

    async def list_fulfillments(
        self, tenant_id: UUID, *, page: int, page_size: int, status: FulfillmentStatus | None = None
    ) -> FulfillmentPageResult:
        self._validate_pagination(page, page_size)
        statement = (
            select(Fulfillment)
            .where(Fulfillment.tenant_id == tenant_id)
            .order_by(Fulfillment.created_at.desc(), Fulfillment.id.desc())
        )
        if status is not None:
            statement = statement.where(Fulfillment.status == status.value)
        total = int(
            await self.session.scalar(
                select(func.count()).select_from(statement.order_by(None).subquery())
            )
            or 0
        )
        result = await self.session.execute(
            statement.offset((page - 1) * page_size).limit(page_size)
        )
        records = [
            await self.get_fulfillment(tenant_id, item.id) for item in result.scalars().all()
        ]
        return FulfillmentPageResult(records, page, page_size, total)

    async def _record(
        self, tenant_id: UUID, action_code: AuditActionCode, target_id: UUID
    ) -> AuditEvent | None:
        if self.actor_user_id is None or not self.request_id:
            return None
        return await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=action_code,
            target_type=action_code.value.split(".")[0],
            target_id=target_id,
            request_id=self.request_id,
        )

    async def _notify_portal(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        notification_type: str,
        entity_id: UUID,
        title: str,
        message: str,
        severity: NotificationSeverity,
    ) -> None:
        if self.notifications is None or not self.request_id:
            return
        await self.notifications.emit_portal_for_pharmacy(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            event_type=notification_type,
            aggregate_type="fulfillment",
            aggregate_id=entity_id,
            notification_type=notification_type,
            title=title,
            message=message,
            severity=severity,
            entity_type="order",
            entity_id=entity_id,
        )

    @staticmethod
    def _validate_pagination(page: int, page_size: int) -> None:
        if page < 1 or page_size < 1 or page_size > PAGE_SIZE_MAX:
            raise ValueError("Invalid pagination parameters.")
