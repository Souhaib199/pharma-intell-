"""Reorder points: the stock level at which a depot should buy more.

The figure is set by a person for each product and depot. Nothing here
proposes one, because the right level depends on the supplier's lead time
and how many days of cover the business wants to carry, and the platform
records neither. A product with no reorder point is simply not watched.

What a depot "has" for this purpose is what it could still sell today:
stock in its pick faces, released and in date, less what orders have
already reserved. Quarantined stock and the returns cage are not cover.

Purchase orders still open for the product are shown next to the figure but
not added to it. A purchase order is not tied to a depot until it is
received, so there is no honest way to say which depot the incoming stock
will land in. The Action says how much is on order across the company and
leaves the call to whoever buys.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.actions.service import ActionService
from app.domains.actions.triggers import ActionTrigger
from app.domains.audit.actions import AuditActionCode
from app.domains.catalog.models import Product
from app.domains.inventory.models import (
    Batch,
    BatchStatus,
    InventoryBalance,
    LocationStatus,
    LocationType,
    ReorderPoint,
    StockLocation,
    Warehouse,
)
from app.domains.orders.models import InventoryReservation, ReservationStatus
from app.domains.purchasing.models import (
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderStatus,
    PurchaseReceiptLine,
)
from app.services.audit import AuditService

#: Where allocation will not pick from, so neither does the count of cover.
NOT_SELLABLE_LOCATIONS = (LocationType.QUARANTINE.value, LocationType.RETURNS.value)
#: Purchase orders that may still bring stock in.
OPEN_PURCHASE_STATUSES = (
    PurchaseOrderStatus.SUBMITTED.value,
    PurchaseOrderStatus.APPROVED.value,
    PurchaseOrderStatus.PARTIALLY_RECEIVED.value,
)


class ReorderNotFound(Exception):
    pass


@dataclass(frozen=True, slots=True)
class ReorderStatus:
    id: UUID
    product_id: UUID
    product_code: str
    product_name: str
    warehouse_id: UUID
    warehouse_code: str
    reorder_point: int
    reorder_quantity: int | None
    #: Sellable and unreserved in this depot right now.
    available: int
    #: Still to arrive on open purchase orders, any depot.
    on_order: int
    breached: bool


async def statuses(
    session: AsyncSession,
    tenant_id: UUID,
    today: date,
    *,
    warehouse_id: UUID | None = None,
    breached_only: bool = False,
) -> list[ReorderStatus]:
    query = (
        select(ReorderPoint, Product, Warehouse)
        .join(
            Product,
            (Product.tenant_id == ReorderPoint.tenant_id) & (Product.id == ReorderPoint.product_id),
        )
        .join(
            Warehouse,
            (Warehouse.tenant_id == ReorderPoint.tenant_id)
            & (Warehouse.id == ReorderPoint.warehouse_id),
        )
        .where(ReorderPoint.tenant_id == tenant_id)
        .order_by(Warehouse.warehouse_code, Product.product_code)
    )
    if warehouse_id is not None:
        query = query.where(ReorderPoint.warehouse_id == warehouse_id)
    rows = (await session.execute(query)).all()
    if not rows:
        return []
    products = {point.product_id for point, _, _ in rows}

    sellable = (
        await session.execute(
            select(
                StockLocation.warehouse_id,
                InventoryBalance.product_id,
                func.sum(InventoryBalance.available_quantity),
            )
            .join(
                StockLocation,
                (StockLocation.tenant_id == InventoryBalance.tenant_id)
                & (StockLocation.id == InventoryBalance.location_id),
            )
            .join(
                Batch,
                (Batch.tenant_id == InventoryBalance.tenant_id)
                & (Batch.id == InventoryBalance.batch_id),
            )
            .where(
                InventoryBalance.tenant_id == tenant_id,
                InventoryBalance.product_id.in_(products),
                StockLocation.status == LocationStatus.ACTIVE.value,
                StockLocation.location_type.not_in(NOT_SELLABLE_LOCATIONS),
                Batch.status == BatchStatus.ACTIVE.value,
                Batch.expiry_date >= today,
            )
            .group_by(StockLocation.warehouse_id, InventoryBalance.product_id)
        )
    ).all()
    available: dict[tuple[UUID, UUID], int] = defaultdict(int)
    for depot, product_id, quantity in sellable:
        available[(depot, product_id)] += int(quantity or 0)

    held = (
        await session.execute(
            select(
                StockLocation.warehouse_id,
                InventoryReservation.product_id,
                func.sum(InventoryReservation.quantity),
            )
            .join(
                StockLocation,
                (StockLocation.tenant_id == InventoryReservation.tenant_id)
                & (StockLocation.id == InventoryReservation.location_id),
            )
            .where(
                InventoryReservation.tenant_id == tenant_id,
                InventoryReservation.product_id.in_(products),
                InventoryReservation.status == ReservationStatus.ACTIVE.value,
            )
            .group_by(StockLocation.warehouse_id, InventoryReservation.product_id)
        )
    ).all()
    for depot, product_id, quantity in held:
        available[(depot, product_id)] -= int(quantity or 0)

    received = (
        select(
            PurchaseReceiptLine.purchase_order_line_id,
            func.sum(PurchaseReceiptLine.quantity).label("received"),
        )
        .where(PurchaseReceiptLine.tenant_id == tenant_id)
        .group_by(PurchaseReceiptLine.purchase_order_line_id)
        .subquery()
    )
    ordered = (
        await session.execute(
            select(
                PurchaseOrderLine.product_id,
                func.sum(
                    func.greatest(
                        PurchaseOrderLine.ordered_quantity - func.coalesce(received.c.received, 0),
                        0,
                    )
                ),
            )
            .join(
                PurchaseOrder,
                (PurchaseOrder.tenant_id == PurchaseOrderLine.tenant_id)
                & (PurchaseOrder.id == PurchaseOrderLine.purchase_order_id),
            )
            .outerjoin(received, received.c.purchase_order_line_id == PurchaseOrderLine.id)
            .where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.product_id.in_(products),
                PurchaseOrder.status.in_(OPEN_PURCHASE_STATUSES),
            )
            .group_by(PurchaseOrderLine.product_id)
        )
    ).all()
    on_order = {product_id: int(quantity or 0) for product_id, quantity in ordered}

    result = []
    for point, product, warehouse in rows:
        have = max(available.get((warehouse.id, product.id), 0), 0)
        status = ReorderStatus(
            id=point.id,
            product_id=product.id,
            product_code=product.product_code,
            product_name=product.commercial_name,
            warehouse_id=warehouse.id,
            warehouse_code=warehouse.warehouse_code,
            reorder_point=point.reorder_point,
            reorder_quantity=point.reorder_quantity,
            available=have,
            on_order=on_order.get(product.id, 0),
            breached=have <= point.reorder_point,
        )
        if status.breached or not breached_only:
            result.append(status)
    return result


async def raise_reorder_actions(
    session: AsyncSession, tenant_id: UUID, actions: ActionService, today: date
) -> int:
    """One Action per product and depot at or below its reorder point.

    Deduplicated on the product and depot, so a depot that stays low for a
    week has one Action, not seven. If the Action was closed and the stock
    is low again, the Action Center reopens it.
    """
    raised = 0
    for status in await statuses(session, tenant_id, today, breached_only=True):
        suggestion = (
            f" Quantité habituelle à commander : {status.reorder_quantity}."
            if status.reorder_quantity is not None
            else ""
        )
        title = (
            f"{status.product_name} à {status.warehouse_code} : {status.available} en stock, "
            f"seuil de réapprovisionnement {status.reorder_point}"
        )
        result = await actions.raise_action(
            tenant_id=tenant_id,
            trigger=ActionTrigger.REORDER_POINT_BREACHED,
            dedupe_key=f"reorder:{status.product_id}:{status.warehouse_id}",
            title=title[:200],
            description=(
                f"Stock vendable non réservé à {status.warehouse_code} : {status.available}. "
                f"Seuil : {status.reorder_point}.{suggestion} "
                f"Déjà en commande chez les fournisseurs (tous dépôts) : {status.on_order}."
            ),
            source_type="product",
            source_id=status.product_id,
        )
        raised += int(result.created)
    return raised


class ReorderService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        actor_user_id: UUID,
        request_id: str | None = None,
    ) -> None:
        self.session = session
        self.actor_user_id = actor_user_id
        self.request_id = request_id
        self.audit = AuditService(session)

    async def set_point(
        self,
        tenant_id: UUID,
        *,
        product_id: UUID,
        warehouse_id: UUID,
        reorder_point: int,
        reorder_quantity: int | None,
    ) -> ReorderPoint:
        product = await self.session.scalar(
            select(Product.id).where(Product.tenant_id == tenant_id, Product.id == product_id)
        )
        warehouse = await self.session.scalar(
            select(Warehouse.id).where(
                Warehouse.tenant_id == tenant_id, Warehouse.id == warehouse_id
            )
        )
        if product is None or warehouse is None:
            raise ReorderNotFound
        point = await self.session.scalar(
            select(ReorderPoint)
            .where(
                ReorderPoint.tenant_id == tenant_id,
                ReorderPoint.product_id == product_id,
                ReorderPoint.warehouse_id == warehouse_id,
            )
            .with_for_update()
        )
        if point is None:
            point = ReorderPoint(
                tenant_id=tenant_id,
                product_id=product_id,
                warehouse_id=warehouse_id,
                reorder_point=reorder_point,
                reorder_quantity=reorder_quantity,
                updated_by=self.actor_user_id,
            )
            self.session.add(point)
        elif (point.reorder_point, point.reorder_quantity) != (reorder_point, reorder_quantity):
            point.reorder_point = reorder_point
            point.reorder_quantity = reorder_quantity
            point.updated_by = self.actor_user_id
        else:
            return point
        await self.session.flush()
        await self._record(tenant_id, point.id)
        return point

    async def remove_point(self, tenant_id: UUID, point_id: UUID) -> None:
        """Stop watching a product in a depot. The audit trail keeps the history."""
        point = await self.session.scalar(
            select(ReorderPoint)
            .where(ReorderPoint.tenant_id == tenant_id, ReorderPoint.id == point_id)
            .with_for_update()
        )
        if point is None:
            raise ReorderNotFound
        await self.session.delete(point)
        await self.session.flush()
        await self._record(tenant_id, point_id)

    async def _record(self, tenant_id: UUID, target_id: UUID) -> None:
        if not self.request_id:
            return
        await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=AuditActionCode.INVENTORY_REORDER_POINT_CHANGED,
            target_type="reorder_point",
            target_id=target_id,
            request_id=self.request_id,
        )
