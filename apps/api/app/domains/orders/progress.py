"""Moving a sales order along as the warehouse and the road move it.

`OrderStatus` declared preparing, partially_fulfilled, ready, dispatched
and delivered. None of the five was ever written. The order dead-ended at
`confirmed` while the fulfilment and the delivery tracked their own
progress, so a pharmacy watching the portal saw "confirmed" from the
moment they ordered until long after the boxes were on their counter.

The states are derived from the records downstream rather than set by hand
at each step, because they are a summary of those records and a summary
that can be set independently is a summary that will disagree.
"""

from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.fulfillment.models import Fulfillment, FulfillmentLine, FulfillmentStatus
from app.domains.logistics.models import Delivery, DeliveryStatus
from app.domains.orders.models import OrderStatus, SalesOrder, SalesOrderLine

#: Statuses that a derived progress update may overwrite. Draft and
#: submitted sit before any of this, and cancelled is a decision the
#: pipeline does not get to undo.
ADVANCEABLE = frozenset(
    {
        OrderStatus.CONFIRMED.value,
        OrderStatus.PREPARING.value,
        OrderStatus.PARTIALLY_FULFILLED.value,
        OrderStatus.READY.value,
        OrderStatus.DISPATCHED.value,
        OrderStatus.DELIVERED.value,
    }
)


async def refresh_order_status(session: AsyncSession, tenant_id: UUID, order_id: UUID) -> str:
    """Recompute an order's status from its fulfilments and deliveries.

    Returns the status the order now carries, which lets a caller tell a
    partially fulfilled order from a complete one without a second query.
    """
    order = await session.scalar(
        select(SalesOrder).where(SalesOrder.tenant_id == tenant_id, SalesOrder.id == order_id)
    )
    if order is None or order.status not in ADVANCEABLE:
        return order.status if order else ""

    requested = int(
        await session.scalar(
            select(func.coalesce(func.sum(SalesOrderLine.requested_quantity), 0)).where(
                SalesOrderLine.tenant_id == tenant_id, SalesOrderLine.order_id == order_id
            )
        )
        or 0
    )
    picked = int(
        await session.scalar(
            select(func.coalesce(func.sum(FulfillmentLine.quantity), 0))
            .join(
                Fulfillment,
                and_(
                    Fulfillment.tenant_id == FulfillmentLine.tenant_id,
                    Fulfillment.id == FulfillmentLine.fulfillment_id,
                ),
            )
            .where(
                FulfillmentLine.tenant_id == tenant_id,
                Fulfillment.order_id == order_id,
                Fulfillment.status != FulfillmentStatus.CANCELLED.value,
            )
        )
        or 0
    )

    statuses = set(
        (
            await session.scalars(
                select(Delivery.status).where(
                    Delivery.tenant_id == tenant_id,
                    Delivery.order_id == order_id,
                    Delivery.status != DeliveryStatus.CANCELLED.value,
                )
            )
        ).all()
    )

    order.status = _derive(requested=requested, picked=picked, delivery_statuses=statuses)
    await session.flush()
    return order.status


def _derive(*, requested: int, picked: int, delivery_statuses: set[str]) -> str:
    """The rule, separated from the queries so it can be read and tested.

    Order matters: the furthest-along fact wins. An order whose goods are
    on a doorstep is delivered even if a second line was never picked —
    what is left is a shortfall to settle, not a delivery still in
    progress, and leaving it as "preparing" hides it from everyone.
    """
    if delivery_statuses and delivery_statuses <= {DeliveryStatus.DELIVERED.value}:
        return OrderStatus.DELIVERED.value
    if DeliveryStatus.DISPATCHED.value in delivery_statuses:
        return OrderStatus.DISPATCHED.value
    if DeliveryStatus.DELIVERED.value in delivery_statuses:
        # Some of the order has landed and some has not: still on the road.
        return OrderStatus.DISPATCHED.value
    if picked <= 0:
        return OrderStatus.CONFIRMED.value
    if picked < requested:
        return OrderStatus.PARTIALLY_FULFILLED.value
    if DeliveryStatus.READY.value in delivery_statuses or delivery_statuses:
        return OrderStatus.READY.value
    return OrderStatus.PREPARING.value
