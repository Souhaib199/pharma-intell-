"""Pharmacy-private physical stock count workflow."""

from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.pharmacy_inventory.models import (
    PharmacyInventoryBalance,
    PharmacyInventoryBatch,
    PharmacyProduct,
    PharmacyStockCount,
    PharmacyStockCountLine,
    PharmacyStockMovement,
    PharmacyStockMovementType,
    StockCountStatus,
    StockCountType,
)


class StockCountNotFound(Exception):
    pass


class StockCountConflict(Exception):
    pass


class StockCountValidation(Exception):
    pass


class StockCountService:
    def __init__(self, session: AsyncSession, actor_user_id: UUID, request_id: str) -> None:
        self.session = session
        self.actor_user_id = actor_user_id
        self.request_id = request_id

    async def create_count(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        count_type: str,
        product_ids: list[UUID] | None,
        notes: str | None,
    ) -> PharmacyStockCount:
        if count_type not in {StockCountType.FULL.value, StockCountType.CYCLE.value}:
            raise StockCountValidation("Unsupported stock count type.")
        if count_type == StockCountType.CYCLE.value and not product_ids:
            raise StockCountValidation("A cycle count requires at least one product.")
        count = PharmacyStockCount(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            status=StockCountStatus.IN_PROGRESS.value,
            count_type=count_type,
            created_by=self.actor_user_id,
            started_at=utc_now(),
            notes=notes.strip()[:500] if notes else None,
        )
        self.session.add(count)
        await self.session.flush()
        statement = (
            select(PharmacyProduct, PharmacyInventoryBalance, PharmacyInventoryBatch)
            .join(
                PharmacyInventoryBalance,
                and_(
                    PharmacyInventoryBalance.tenant_id == PharmacyProduct.tenant_id,
                    PharmacyInventoryBalance.pharmacy_id == PharmacyProduct.pharmacy_id,
                    PharmacyInventoryBalance.pharmacy_product_id == PharmacyProduct.id,
                ),
            )
            .join(
                PharmacyInventoryBatch,
                and_(
                    PharmacyInventoryBatch.tenant_id == PharmacyInventoryBalance.tenant_id,
                    PharmacyInventoryBatch.pharmacy_id == PharmacyInventoryBalance.pharmacy_id,
                    PharmacyInventoryBatch.pharmacy_product_id
                    == PharmacyInventoryBalance.pharmacy_product_id,
                    PharmacyInventoryBatch.id == PharmacyInventoryBalance.batch_id,
                ),
            )
            .where(
                PharmacyProduct.tenant_id == tenant_id,
                PharmacyProduct.pharmacy_id == pharmacy_id,
                PharmacyProduct.active.is_(True),
                PharmacyInventoryBalance.quantity >= 0,
            )
            .order_by(PharmacyProduct.name, PharmacyInventoryBatch.expiry_date)
        )
        if product_ids:
            statement = statement.where(PharmacyProduct.id.in_(product_ids))
        rows = await self.session.execute(statement)
        for product, balance, batch in rows.all():
            self.session.add(
                PharmacyStockCountLine(
                    tenant_id=tenant_id,
                    pharmacy_id=pharmacy_id,
                    count_id=count.id,
                    pharmacy_product_id=product.id,
                    batch_id=batch.id,
                    system_quantity_snapshot=balance.quantity,
                )
            )
        await self.session.flush()
        return count

    async def get_count(
        self, tenant_id: UUID, pharmacy_id: UUID, count_id: UUID
    ) -> PharmacyStockCount:
        count = await self.session.scalar(
            select(PharmacyStockCount).where(
                PharmacyStockCount.tenant_id == tenant_id,
                PharmacyStockCount.pharmacy_id == pharmacy_id,
                PharmacyStockCount.id == count_id,
            )
        )
        if count is None:
            raise StockCountNotFound("Stock count not found.")
        return count

    async def list_counts(
        self, tenant_id: UUID, pharmacy_id: UUID, page: int, page_size: int
    ) -> tuple[list[PharmacyStockCount], int]:
        if page < 1 or page_size < 1 or page_size > 100:
            raise StockCountValidation("Invalid page.")
        total = await self.session.scalar(
            select(func.count(PharmacyStockCount.id)).where(
                PharmacyStockCount.tenant_id == tenant_id,
                PharmacyStockCount.pharmacy_id == pharmacy_id,
            )
        )
        rows = await self.session.execute(
            select(PharmacyStockCount)
            .where(
                PharmacyStockCount.tenant_id == tenant_id,
                PharmacyStockCount.pharmacy_id == pharmacy_id,
            )
            .order_by(PharmacyStockCount.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(rows.scalars().all()), int(total or 0)

    async def complete_count(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        count_id: UUID,
        lines: list[dict],
    ) -> PharmacyStockCount:
        count = await self.session.scalar(
            select(PharmacyStockCount)
            .where(
                PharmacyStockCount.tenant_id == tenant_id,
                PharmacyStockCount.pharmacy_id == pharmacy_id,
                PharmacyStockCount.id == count_id,
            )
            .with_for_update()
        )
        if count is None:
            raise StockCountNotFound("Stock count not found.")
        if count.status == StockCountStatus.COMPLETED.value:
            return count
        if count.status != StockCountStatus.IN_PROGRESS.value:
            raise StockCountConflict("This stock count cannot be completed.")
        values = {item["line_id"]: item for item in lines}
        if len(values) != len(lines):
            raise StockCountValidation("Stock count lines must be unique.")
        db_lines = list(
            (
                await self.session.execute(
                    select(PharmacyStockCountLine)
                    .where(
                        PharmacyStockCountLine.tenant_id == tenant_id,
                        PharmacyStockCountLine.pharmacy_id == pharmacy_id,
                        PharmacyStockCountLine.count_id == count.id,
                    )
                    .with_for_update()
                )
            ).scalars()
        )
        if not db_lines or set(values) != {line.id for line in db_lines}:
            raise StockCountValidation("Every stock count line requires a physical quantity.")
        for line in db_lines:
            item = values[line.id]
            counted = int(item["counted_quantity"])
            if counted < 0:
                raise StockCountValidation("Counted quantity cannot be negative.")
            balance = await self.session.scalar(
                select(PharmacyInventoryBalance)
                .where(
                    PharmacyInventoryBalance.tenant_id == tenant_id,
                    PharmacyInventoryBalance.pharmacy_id == pharmacy_id,
                    PharmacyInventoryBalance.pharmacy_product_id == line.pharmacy_product_id,
                    PharmacyInventoryBalance.batch_id == line.batch_id,
                )
                .with_for_update()
            )
            current = balance.quantity if balance is not None else 0
            variance = counted - current
            line.system_quantity_at_completion = current
            line.counted_quantity = counted
            line.variance = variance
            line.reason = (item.get("reason") or "STOCK_COUNT").strip()[:500]
            if variance == 0:
                continue
            if balance is None:
                if variance < 0:
                    raise StockCountConflict("A stock count cannot reduce a missing balance.")
                balance = PharmacyInventoryBalance(
                    tenant_id=tenant_id,
                    pharmacy_id=pharmacy_id,
                    pharmacy_product_id=line.pharmacy_product_id,
                    batch_id=line.batch_id,
                    quantity=0,
                )
                self.session.add(balance)
                await self.session.flush()
            balance.quantity = counted
            movement = PharmacyStockMovement(
                tenant_id=tenant_id,
                pharmacy_id=pharmacy_id,
                pharmacy_product_id=line.pharmacy_product_id,
                batch_id=line.batch_id,
                quantity=abs(variance),
                direction="in" if variance > 0 else "out",
                movement_type=(
                    PharmacyStockMovementType.ADJUSTMENT_IN.value
                    if variance > 0
                    else PharmacyStockMovementType.ADJUSTMENT_OUT.value
                ),
                reference=f"stock-count:{count.id}",
                reason=line.reason,
                actor_portal_user_id=self.actor_user_id,
                stock_count_line_id=line.id,
            )
            self.session.add(movement)
            await self.session.flush()
            line.adjustment_movement_id = movement.id
        count.status = StockCountStatus.COMPLETED.value
        count.completed_at = utc_now()
        await self.session.flush()
        return count

    async def read(self, count: PharmacyStockCount) -> dict:
        rows = await self.session.execute(
            select(PharmacyStockCountLine, PharmacyProduct)
            .join(PharmacyProduct, PharmacyProduct.id == PharmacyStockCountLine.pharmacy_product_id)
            .where(
                PharmacyStockCountLine.tenant_id == count.tenant_id,
                PharmacyStockCountLine.pharmacy_id == count.pharmacy_id,
                PharmacyStockCountLine.count_id == count.id,
            )
            .order_by(PharmacyProduct.name, PharmacyStockCountLine.id)
        )
        return {
            "id": count.id,
            "pharmacy_id": count.pharmacy_id,
            "status": count.status,
            "count_type": count.count_type,
            "created_by": count.created_by,
            "started_at": count.started_at,
            "completed_at": count.completed_at,
            "notes": count.notes,
            "lines": [
                {
                    "id": line.id,
                    "product_id": line.pharmacy_product_id,
                    "product_name": product.name,
                    "batch_id": line.batch_id,
                    "system_quantity_snapshot": line.system_quantity_snapshot,
                    "system_quantity_at_completion": line.system_quantity_at_completion,
                    "counted_quantity": line.counted_quantity,
                    "variance": line.variance,
                    "reason": line.reason,
                    "adjustment_movement_id": line.adjustment_movement_id,
                }
                for line, product in rows.all()
            ],
        }
