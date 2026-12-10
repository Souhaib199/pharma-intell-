"""Releasing stock that an order stopped needing.

A reservation has no expiry. An order confirmed on a Thursday and then
abandoned — the pharmacy changed its mind, the credit hold landed, the
rep never called back — holds its stock indefinitely. Nothing frees it,
and nothing says it is held: the depot simply has less to sell than it
thinks, and the gap grows quietly in the direction of the busiest
products, because those are the ones people order and cancel.

The sweep releases reservations whose order has gone quiet past a cutoff,
and it tells the order desk each time. Releasing silently would be worse
than the leak it fixes: a pharmacy whose order lost its stock finds out
when the van does not arrive.

Only orders still at `confirmed` are swept. Once picking starts the
fulfilment consumes the reservations itself, and a part-picked order is
being worked rather than abandoned.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.actions.service import ActionService
from app.domains.actions.triggers import ActionTrigger
from app.domains.orders.models import (
    AllocationStatus,
    InventoryReservation,
    OrderStatus,
    ReservationStatus,
    SalesOrder,
)

#: How long a confirmed order may hold stock without being picked. Two
#: working days: long enough that a Friday order survives the weekend,
#: short enough that a week's worth of abandoned orders cannot hide a
#: fast-moving product's whole stock.
DEFAULT_HOLD_HOURS = 48


@dataclass(slots=True)
class SweepResult:
    released_reservations: int = 0
    affected_orders: list[UUID] = field(default_factory=list)
    released_units: int = 0


async def release_stale_reservations(
    session: AsyncSession,
    tenant_id: UUID,
    *,
    hold_hours: int = DEFAULT_HOLD_HOURS,
    now: datetime | None = None,
    actions: ActionService | None = None,
) -> SweepResult:
    """Free stock held by confirmed orders that nobody has picked.

    The order goes back to unallocated rather than cancelled: the customer
    still wants it, and the desk may well re-allocate once stock arrives.
    What changes is that the stock is available again in the meantime.
    """
    moment = now or datetime.now(UTC)
    cutoff = moment - timedelta(hours=max(hold_hours, 1))

    rows = (
        await session.execute(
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
                InventoryReservation.status == ReservationStatus.ACTIVE.value,
                SalesOrder.status == OrderStatus.CONFIRMED.value,
                InventoryReservation.created_at <= cutoff,
            )
            .with_for_update(of=InventoryReservation)
        )
    ).all()

    result = SweepResult()
    by_order: dict[UUID, tuple[SalesOrder, int]] = {}
    for reservation, order in rows:
        reservation.status = ReservationStatus.RELEASED.value
        reservation.released_at = utc_now()
        result.released_reservations += 1
        result.released_units += reservation.quantity
        held_order, units = by_order.get(order.id, (order, 0))
        by_order[order.id] = (held_order, units + reservation.quantity)

    for order_id, (order, units) in by_order.items():
        order.allocation_status = AllocationStatus.UNALLOCATED.value
        result.affected_orders.append(order_id)
        if actions is not None:
            await actions.raise_action(
                tenant_id=tenant_id,
                trigger=ActionTrigger.RESERVATION_EXPIRED,
                dedupe_key=f"reservation-expired:{order_id}",
                title=(
                    f"Commande {order.order_number} : {units} unités libérées "
                    f"après {hold_hours} h sans préparation"
                ),
                description=(
                    "Le stock réservé est de nouveau disponible. La commande reste "
                    "ouverte et doit être réallouée ou annulée."
                ),
                source_type="sales_order",
                source_id=order_id,
            )

    await session.flush()
    return result
