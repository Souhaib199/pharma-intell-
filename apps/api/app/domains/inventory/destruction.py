"""Destroying depot stock without it vanishing from the books.

Expired, rejected and damaged stock has to go, and the plan is explicit that
stock must never just disappear from a report. Before this, the only way to
take it off the books was a manual `adjustment_out`, which says nothing about
why, who agreed, or where the proof is.

The flow is three steps, each by a person and each audited:

1. Someone in the depot asks for a quantity of one lot in one location to be
   destroyed, and says why.
2. Someone holding the quality release permission, who is not the person who
   asked, signs it off. That is the pharmacist who already decides what may
   be sold, so no new role is invented here.
3. Once the stock has actually been destroyed, someone records the date, the
   certificate reference and who carried it out. Only then does the stock
   leave, through a `destruction` movement linked to the record.

Who exactly must sign, and what the destruction certificate must contain, are
regulatory questions the platform does not answer: it stores what is typed.

Only stock that cannot be sold anyway can be put forward: a lot past its
expiry date, a lot the pharmacist rejected, or stock already moved to a
quarantine or returns location. Good stock on a pick face has to be moved to
quarantine first, which is the existing transfer, so nobody destroys
saleable stock by picking the wrong line.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.actions.service import ActionService
from app.domains.actions.triggers import ActionTrigger
from app.domains.audit.actions import AuditActionCode
from app.domains.catalog.models import Product
from app.domains.inventory.gates import PICKABLE_PURPOSES
from app.domains.inventory.models import (
    Batch,
    DestructionReason,
    DestructionStatus,
    InventoryBalance,
    MovementType,
    StockDestruction,
    StockLocation,
    StockMovement,
    Warehouse,
)
from app.domains.inventory.near_expiry import _unit_costs
from app.services.audit import AuditService

#: Requests that still hold stock back: asked for, or signed off and waiting
#: to be destroyed.
OPEN_STATUSES = (DestructionStatus.REQUESTED.value, DestructionStatus.APPROVED.value)

#: Where stock waits when it is not for sale. Anything there may be put
#: forward for destruction whatever its reason.
SEGREGATED_PURPOSES = frozenset({"quarantine", "returns"})


class DestructionNotFound(Exception):
    """The record, location or lot does not exist in this tenant."""


class DestructionConflict(Exception):
    """The step is not allowed in the record's current state."""


@dataclass(frozen=True, slots=True)
class DestructionRow:
    id: UUID
    status: str
    reason: str
    notes: str | None
    quantity: int
    warehouse_id: UUID
    warehouse_code: str
    location_id: UUID
    location_code: str
    product_id: UUID
    product_name: str
    batch_id: UUID
    batch_number: str
    expiry_date: date
    requested_by: UUID
    requested_at: datetime
    approved_by: UUID | None
    approved_at: datetime | None
    destroyed_by: UUID | None
    destroyed_at: datetime | None
    destruction_date: date | None
    certificate_reference: str | None
    carried_out_by: str | None
    unit_cost: Decimal | None
    written_off_value: Decimal | None
    stock_movement_id: UUID | None
    cancelled_by: UUID | None
    cancelled_at: datetime | None
    cancellation_reason: str | None


async def list_destructions(
    session: AsyncSession,
    tenant_id: UUID,
    *,
    status: str | None = None,
    warehouse_id: UUID | None = None,
    destruction_id: UUID | None = None,
) -> list[DestructionRow]:
    query = (
        select(StockDestruction, Warehouse, StockLocation, Product, Batch)
        .join(
            Warehouse,
            (Warehouse.tenant_id == StockDestruction.tenant_id)
            & (Warehouse.id == StockDestruction.warehouse_id),
        )
        .join(
            StockLocation,
            (StockLocation.tenant_id == StockDestruction.tenant_id)
            & (StockLocation.id == StockDestruction.location_id),
        )
        .join(
            Product,
            (Product.tenant_id == StockDestruction.tenant_id)
            & (Product.id == StockDestruction.product_id),
        )
        .join(
            Batch,
            (Batch.tenant_id == StockDestruction.tenant_id)
            & (Batch.id == StockDestruction.batch_id),
        )
        .where(StockDestruction.tenant_id == tenant_id)
        .order_by(StockDestruction.created_at.desc(), StockDestruction.id.desc())
    )
    if status is not None:
        query = query.where(StockDestruction.status == status)
    if warehouse_id is not None:
        query = query.where(StockDestruction.warehouse_id == warehouse_id)
    if destruction_id is not None:
        query = query.where(StockDestruction.id == destruction_id)
    rows = (await session.execute(query)).all()
    return [
        DestructionRow(
            id=record.id,
            status=record.status,
            reason=record.reason,
            notes=record.notes,
            quantity=record.quantity,
            warehouse_id=warehouse.id,
            warehouse_code=warehouse.warehouse_code,
            location_id=location.id,
            location_code=location.location_code,
            product_id=product.id,
            product_name=product.commercial_name,
            batch_id=batch.id,
            batch_number=batch.batch_number,
            expiry_date=batch.expiry_date,
            requested_by=record.requested_by,
            requested_at=record.created_at,
            approved_by=record.approved_by,
            approved_at=record.approved_at,
            destroyed_by=record.destroyed_by,
            destroyed_at=record.destroyed_at,
            destruction_date=record.destruction_date,
            certificate_reference=record.certificate_reference,
            carried_out_by=record.carried_out_by,
            unit_cost=record.unit_cost,
            written_off_value=(
                record.unit_cost * record.quantity
                if record.unit_cost is not None and record.status == DestructionStatus.DESTROYED
                else None
            ),
            stock_movement_id=record.stock_movement_id,
            cancelled_by=record.cancelled_by,
            cancelled_at=record.cancelled_at,
            cancellation_reason=record.cancellation_reason,
        )
        for record, warehouse, location, product, batch in rows
    ]


async def _held_for_destruction(
    session: AsyncSession, tenant_id: UUID, location_id: UUID, batch_id: UUID
) -> int:
    held = await session.scalar(
        select(func.coalesce(func.sum(StockDestruction.quantity), 0)).where(
            StockDestruction.tenant_id == tenant_id,
            StockDestruction.location_id == location_id,
            StockDestruction.batch_id == batch_id,
            StockDestruction.status.in_(OPEN_STATUSES),
        )
    )
    return int(held or 0)


async def raise_expired_stock_actions(
    session: AsyncSession, tenant_id: UUID, actions: ActionService, today: date
) -> int:
    """One Action per depot holding expired stock nobody has put forward.

    Expired stock already cannot be sold, so the risk is not a sale: it is a
    lot that sits on the books for months and is then found by an inspector,
    or picked by hand. Stock already covered by an open destruction request
    is not counted, because someone is dealing with it.
    """
    rows = (
        await session.execute(
            select(
                InventoryBalance.batch_id,
                StockLocation.warehouse_id,
                StockLocation.location_type,
                func.sum(InventoryBalance.quantity),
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
                InventoryBalance.quantity > 0,
                Batch.expiry_date < today,
            )
            .group_by(
                InventoryBalance.batch_id, StockLocation.warehouse_id, StockLocation.location_type
            )
        )
    ).all()
    on_hand: dict[tuple[UUID, UUID], int] = defaultdict(int)
    on_pick_face: dict[tuple[UUID, UUID], int] = defaultdict(int)
    for batch_id, warehouse_id, location_type, quantity in rows:
        on_hand[(batch_id, warehouse_id)] += int(quantity)
        if location_type in PICKABLE_PURPOSES:
            on_pick_face[(batch_id, warehouse_id)] += int(quantity)
    if not on_hand:
        return 0

    covered: dict[tuple[UUID, UUID], int] = defaultdict(int)
    for batch_id, warehouse_id, quantity in (
        await session.execute(
            select(
                StockDestruction.batch_id,
                StockDestruction.warehouse_id,
                func.sum(StockDestruction.quantity),
            )
            .where(
                StockDestruction.tenant_id == tenant_id,
                StockDestruction.status.in_(OPEN_STATUSES),
            )
            .group_by(StockDestruction.batch_id, StockDestruction.warehouse_id)
        )
    ).all():
        covered[(batch_id, warehouse_id)] += int(quantity)

    names = {
        batch_id: (batch_number, expiry, product_name)
        for batch_id, batch_number, expiry, product_name in (
            await session.execute(
                select(Batch.id, Batch.batch_number, Batch.expiry_date, Product.commercial_name)
                .join(
                    Product,
                    (Product.tenant_id == Batch.tenant_id) & (Product.id == Batch.product_id),
                )
                .where(
                    Batch.tenant_id == tenant_id,
                    Batch.id.in_({batch_id for batch_id, _ in on_hand}),
                )
            )
        ).all()
    }
    depots = dict(
        (
            await session.execute(
                select(Warehouse.id, Warehouse.warehouse_code).where(
                    Warehouse.tenant_id == tenant_id
                )
            )
        ).all()
    )

    raised = 0
    for (batch_id, warehouse_id), quantity in sorted(on_hand.items(), key=lambda item: str(item)):
        outstanding = quantity - covered[(batch_id, warehouse_id)]
        if outstanding <= 0:
            continue
        batch_number, expiry, product_name = names[batch_id]
        depot = depots[warehouse_id]
        shelf = on_pick_face[(batch_id, warehouse_id)]
        where = (
            f" Dont {shelf} encore en zone de préparation : à retirer en quarantaine."
            if shelf
            else ""
        )
        result = await actions.raise_action(
            tenant_id=tenant_id,
            trigger=ActionTrigger.EXPIRED_STOCK_ON_HAND,
            dedupe_key=f"expired-stock:{batch_id}:{warehouse_id}",
            title=(
                f"{product_name} lot {batch_number} périmé à {depot} : "
                f"{outstanding} sans demande de destruction"
            )[:200],
            description=(
                f"Lot périmé depuis le {expiry.isoformat()}. {outstanding} unité(s) en stock à "
                f"{depot} sans demande de destruction ouverte.{where}"
            ),
            source_type="batch",
            source_id=batch_id,
        )
        raised += int(result.created)
    return raised


class DestructionService:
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

    async def request(
        self,
        tenant_id: UUID,
        *,
        location_id: UUID,
        batch_id: UUID,
        quantity: int,
        reason: DestructionReason,
        notes: str | None,
        today: date,
    ) -> StockDestruction:
        location = await self.session.scalar(
            select(StockLocation).where(
                StockLocation.tenant_id == tenant_id, StockLocation.id == location_id
            )
        )
        batch = await self.session.scalar(
            select(Batch).where(Batch.tenant_id == tenant_id, Batch.id == batch_id)
        )
        if location is None or batch is None:
            raise DestructionNotFound
        notes = notes.strip() if notes else None
        if reason == DestructionReason.OTHER and not notes:
            raise DestructionConflict("Say why when the reason is 'other'.")
        if reason == DestructionReason.EXPIRED and batch.expiry_date >= today:
            raise DestructionConflict("This lot has not expired.")
        if reason == DestructionReason.REJECTED and batch.quality_status != "rejected":
            raise DestructionConflict("This lot has not been rejected.")
        if (
            reason not in (DestructionReason.EXPIRED, DestructionReason.REJECTED)
            and location.location_type not in SEGREGATED_PURPOSES
        ):
            raise DestructionConflict(
                "Move the stock to a quarantine or returns location before asking to destroy it."
            )
        balance = await self.session.scalar(
            select(InventoryBalance)
            .where(
                InventoryBalance.tenant_id == tenant_id,
                InventoryBalance.location_id == location_id,
                InventoryBalance.batch_id == batch_id,
            )
            .with_for_update()
        )
        held = await _held_for_destruction(self.session, tenant_id, location_id, batch_id)
        if balance is None or balance.quantity - held < quantity:
            raise DestructionConflict(
                "There is not that much of this lot in this location that is not already "
                "put forward for destruction."
            )
        record = StockDestruction(
            tenant_id=tenant_id,
            warehouse_id=location.warehouse_id,
            location_id=location_id,
            product_id=batch.product_id,
            batch_id=batch_id,
            quantity=quantity,
            reason=reason.value,
            notes=notes,
            status=DestructionStatus.REQUESTED.value,
            requested_by=self.actor_user_id,
        )
        self.session.add(record)
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.INVENTORY_DESTRUCTION_REQUESTED, record.id)
        return record

    async def approve(self, tenant_id: UUID, destruction_id: UUID) -> StockDestruction:
        record = await self._lock(tenant_id, destruction_id)
        if record.status != DestructionStatus.REQUESTED:
            raise DestructionConflict("Only a request waiting for sign-off can be approved.")
        if record.requested_by == self.actor_user_id:
            raise DestructionConflict("The person who asked cannot sign off their own request.")
        record.status = DestructionStatus.APPROVED.value
        record.approved_by = self.actor_user_id
        record.approved_at = utc_now()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.INVENTORY_DESTRUCTION_APPROVED, record.id)
        return record

    async def record_destroyed(
        self,
        tenant_id: UUID,
        destruction_id: UUID,
        *,
        destruction_date: date,
        certificate_reference: str,
        carried_out_by: str | None,
        today: date,
    ) -> StockDestruction:
        record = await self._lock(tenant_id, destruction_id)
        if record.status != DestructionStatus.APPROVED:
            raise DestructionConflict("Only a signed-off request can be recorded as destroyed.")
        if destruction_date > today:
            raise DestructionConflict("The destruction date cannot be in the future.")
        balance = await self.session.scalar(
            select(InventoryBalance)
            .where(
                InventoryBalance.tenant_id == tenant_id,
                InventoryBalance.location_id == record.location_id,
                InventoryBalance.batch_id == record.batch_id,
            )
            .with_for_update()
        )
        if balance is None or balance.quantity < record.quantity:
            raise DestructionConflict(
                "The stock is no longer in the location it was put forward from."
            )
        balance.quantity -= record.quantity
        # The destroyed units are taken from stock that was not for sale first.
        balance.available_quantity = min(balance.available_quantity, balance.quantity)
        reference = certificate_reference.strip()
        movement = StockMovement(
            tenant_id=tenant_id,
            product_id=record.product_id,
            batch_id=record.batch_id,
            source_location_id=record.location_id,
            quantity=record.quantity,
            movement_type=MovementType.DESTRUCTION.value,
            movement_group_id=record.id,
            reference=reference[:120],
            reason=f"Destruction ({record.reason})",
            actor_user_id=self.actor_user_id,
        )
        self.session.add(movement)
        await self.session.flush()
        costs = await _unit_costs(self.session, tenant_id, [record.batch_id])
        record.status = DestructionStatus.DESTROYED.value
        record.destroyed_by = self.actor_user_id
        record.destroyed_at = utc_now()
        record.destruction_date = destruction_date
        record.certificate_reference = reference
        record.carried_out_by = carried_out_by.strip() if carried_out_by else None
        record.unit_cost = costs.get(record.batch_id)
        record.stock_movement_id = movement.id
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.INVENTORY_DESTRUCTION_RECORDED, record.id)
        return record

    async def cancel(self, tenant_id: UUID, destruction_id: UUID, reason: str) -> StockDestruction:
        record = await self._lock(tenant_id, destruction_id)
        if record.status not in OPEN_STATUSES:
            raise DestructionConflict("Only an open request can be cancelled.")
        record.status = DestructionStatus.CANCELLED.value
        record.cancelled_by = self.actor_user_id
        record.cancelled_at = utc_now()
        record.cancellation_reason = reason.strip()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.INVENTORY_DESTRUCTION_CANCELLED, record.id)
        return record

    async def _lock(self, tenant_id: UUID, destruction_id: UUID) -> StockDestruction:
        record = await self.session.scalar(
            select(StockDestruction)
            .where(StockDestruction.tenant_id == tenant_id, StockDestruction.id == destruction_id)
            .with_for_update()
        )
        if record is None:
            raise DestructionNotFound
        return record

    async def _record(self, tenant_id: UUID, action: AuditActionCode, target_id: UUID) -> None:
        if not self.request_id:
            return
        await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=action,
            target_type="stock_destruction",
            target_id=target_id,
            request_id=self.request_id,
        )
