"""Pharmacy-private retail return controls."""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.pharmacy_inventory.models import (
    PharmacyInventoryBalance,
    PharmacyInventoryBatch,
    PharmacyStockMovement,
    PharmacyStockMovementType,
)
from app.domains.pharmacy_pos.models import (
    RetailReturn,
    RetailReturnLine,
    RetailReturnRestock,
    RetailReturnStatus,
    RetailSale,
    RetailSaleLine,
    RetailSaleStatus,
)


class RetailReturnNotFound(Exception):
    pass


class RetailReturnConflict(Exception):
    pass


class RetailReturnValidation(Exception):
    pass


def _money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class RetailReturnService:
    def __init__(self, session: AsyncSession, actor_user_id: UUID, request_id: str) -> None:
        self.session = session
        self.actor_user_id = actor_user_id
        self.request_id = request_id

    async def create_return(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        sale_id: UUID,
        lines: list[dict],
        reason: str,
        idempotency_key: str,
        refund_method: str | None,
    ) -> RetailReturn:
        existing = await self.session.scalar(
            select(RetailReturn)
            .where(
                RetailReturn.tenant_id == tenant_id,
                RetailReturn.pharmacy_id == pharmacy_id,
                RetailReturn.idempotency_key == idempotency_key,
            )
            .with_for_update()
        )
        if existing is not None:
            return existing
        if len(reason.strip()) < 3 or not lines:
            raise RetailReturnValidation("A return reason and at least one line are required.")
        if refund_method not in {None, "cash", "card_external", "other"}:
            raise RetailReturnValidation("Unsupported refund method.")
        sale = await self.session.scalar(
            select(RetailSale)
            .where(
                RetailSale.tenant_id == tenant_id,
                RetailSale.pharmacy_id == pharmacy_id,
                RetailSale.id == sale_id,
            )
            .with_for_update()
        )
        if sale is None:
            raise RetailReturnNotFound("Sale not found.")
        if sale.status != RetailSaleStatus.COMPLETED.value:
            raise RetailReturnConflict("Only completed sales can be returned.")
        result = RetailReturn(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            sale_id=sale.id,
            status=RetailReturnStatus.QUARANTINED.value,
            reason=reason.strip()[:500],
            idempotency_key=idempotency_key,
            refund_method=refund_method,
            refund_status="recorded" if refund_method else "not_recorded",
            created_by_portal_user_id=self.actor_user_id,
        )
        self.session.add(result)
        await self.session.flush()
        seen: set[UUID] = set()
        for item in lines:
            sale_line_id = item["sale_line_id"]
            quantity = int(item["quantity"])
            if sale_line_id in seen or quantity < 1:
                raise RetailReturnValidation("Return lines must be unique and positive.")
            seen.add(sale_line_id)
            line = await self.session.scalar(
                select(RetailSaleLine)
                .where(
                    RetailSaleLine.tenant_id == tenant_id,
                    RetailSaleLine.pharmacy_id == pharmacy_id,
                    RetailSaleLine.sale_id == sale.id,
                    RetailSaleLine.id == sale_line_id,
                )
                .with_for_update()
            )
            if line is None:
                raise RetailReturnNotFound("Sale line not found.")
            returned = await self.session.scalar(
                select(func.coalesce(func.sum(RetailReturnLine.quantity), 0))
                .join(RetailReturn, RetailReturn.id == RetailReturnLine.return_id)
                .where(
                    RetailReturnLine.tenant_id == tenant_id,
                    RetailReturnLine.pharmacy_id == pharmacy_id,
                    RetailReturnLine.sale_line_id == line.id,
                    RetailReturn.status != RetailReturnStatus.REJECTED.value,
                )
            )
            if int(returned or 0) + quantity > line.quantity:
                raise RetailReturnConflict("Return quantity exceeds the sold quantity.")
            refund_amount = _money(line.line_total * Decimal(quantity) / Decimal(line.quantity))
            cost_total = None
            if line.cost_complete and line.cost_total_snapshot is not None:
                cost_total = (
                    line.cost_total_snapshot * Decimal(quantity) / Decimal(line.quantity)
                ).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            self.session.add(
                RetailReturnLine(
                    tenant_id=tenant_id,
                    pharmacy_id=pharmacy_id,
                    return_id=result.id,
                    sale_line_id=line.id,
                    pharmacy_product_id=line.pharmacy_product_id,
                    product_name_snapshot=line.product_name_snapshot,
                    quantity=quantity,
                    unit_price=line.unit_price,
                    refund_amount=refund_amount,
                    cost_total_snapshot=cost_total,
                    cost_complete=cost_total is not None,
                )
            )
        await self.session.flush()
        return result

    async def get_return(self, tenant_id: UUID, pharmacy_id: UUID, return_id: UUID) -> RetailReturn:
        result = await self.session.scalar(
            select(RetailReturn).where(
                RetailReturn.tenant_id == tenant_id,
                RetailReturn.pharmacy_id == pharmacy_id,
                RetailReturn.id == return_id,
            )
        )
        if result is None:
            raise RetailReturnNotFound("Return not found.")
        return result

    async def list_returns(
        self, tenant_id: UUID, pharmacy_id: UUID, page: int, page_size: int
    ) -> tuple[list[RetailReturn], int]:
        if page < 1 or page_size < 1 or page_size > 100:
            raise RetailReturnValidation("Invalid page.")
        total = await self.session.scalar(
            select(func.count(RetailReturn.id)).where(
                RetailReturn.tenant_id == tenant_id, RetailReturn.pharmacy_id == pharmacy_id
            )
        )
        rows = await self.session.execute(
            select(RetailReturn)
            .where(RetailReturn.tenant_id == tenant_id, RetailReturn.pharmacy_id == pharmacy_id)
            .order_by(RetailReturn.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(rows.scalars().all()), int(total or 0)

    async def read(self, item: RetailReturn) -> dict:
        lines = list(
            (
                await self.session.execute(
                    select(RetailReturnLine).where(
                        RetailReturnLine.tenant_id == item.tenant_id,
                        RetailReturnLine.pharmacy_id == item.pharmacy_id,
                        RetailReturnLine.return_id == item.id,
                    )
                )
            ).scalars()
        )
        restocks = (
            list(
                (
                    await self.session.execute(
                        select(RetailReturnRestock).where(
                            RetailReturnRestock.tenant_id == item.tenant_id,
                            RetailReturnRestock.pharmacy_id == item.pharmacy_id,
                            RetailReturnRestock.return_line_id.in_([line.id for line in lines]),
                        )
                    )
                ).scalars()
            )
            if lines
            else []
        )
        return {
            "id": item.id,
            "pharmacy_id": item.pharmacy_id,
            "sale_id": item.sale_id,
            "status": item.status,
            "reason": item.reason,
            "refund_method": item.refund_method,
            "refund_status": item.refund_status,
            "created_at": item.created_at,
            "updated_at": item.updated_at,
            "lines": [
                {
                    "id": line.id,
                    "sale_line_id": line.sale_line_id,
                    "product_id": line.pharmacy_product_id,
                    "product_name": line.product_name_snapshot,
                    "quantity": line.quantity,
                    "refund_amount": line.refund_amount,
                    "cost_complete": line.cost_complete,
                }
                for line in lines
            ],
            "restocks": [
                {
                    "id": restock.id,
                    "return_line_id": restock.return_line_id,
                    "batch_id": restock.batch_id,
                    "quantity": restock.quantity,
                    "condition": restock.condition,
                    "created_at": restock.created_at,
                }
                for restock in restocks
            ],
        }

    async def mark_disposal_required(
        self, tenant_id: UUID, pharmacy_id: UUID, return_id: UUID
    ) -> RetailReturn:
        item = await self.session.scalar(
            select(RetailReturn)
            .where(
                RetailReturn.tenant_id == tenant_id,
                RetailReturn.pharmacy_id == pharmacy_id,
                RetailReturn.id == return_id,
            )
            .with_for_update()
        )
        if item is None:
            raise RetailReturnNotFound("Return not found.")
        if item.status not in {
            RetailReturnStatus.QUARANTINED.value,
            RetailReturnStatus.REQUESTED.value,
        }:
            raise RetailReturnConflict("This return is no longer awaiting disposition.")
        item.status = RetailReturnStatus.DISPOSAL_REQUIRED.value
        item.approved_by_portal_user_id = self.actor_user_id
        item.approved_at = utc_now()
        await self.session.flush()
        return item

    async def restock(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        return_id: UUID,
        return_line_id: UUID,
        batch_id: UUID,
        quantity: int,
        condition: str,
        idempotency_key: str,
    ) -> RetailReturn:
        if quantity < 1 or len(condition.strip()) < 2:
            raise RetailReturnValidation("Restock quantity and condition are required.")
        duplicate = await self.session.scalar(
            select(RetailReturnRestock).where(
                RetailReturnRestock.tenant_id == tenant_id,
                RetailReturnRestock.idempotency_key == idempotency_key,
            )
        )
        if duplicate is not None:
            return await self.get_return(tenant_id, pharmacy_id, return_id)
        item = await self.session.scalar(
            select(RetailReturn)
            .where(
                RetailReturn.tenant_id == tenant_id,
                RetailReturn.pharmacy_id == pharmacy_id,
                RetailReturn.id == return_id,
            )
            .with_for_update()
        )
        if item is None:
            raise RetailReturnNotFound("Return not found.")
        if item.status not in {
            RetailReturnStatus.QUARANTINED.value,
            RetailReturnStatus.RESTOCK_APPROVED.value,
        }:
            raise RetailReturnConflict("This return is not eligible for restock.")
        line = await self.session.scalar(
            select(RetailReturnLine)
            .where(
                RetailReturnLine.tenant_id == tenant_id,
                RetailReturnLine.pharmacy_id == pharmacy_id,
                RetailReturnLine.return_id == return_id,
                RetailReturnLine.id == return_line_id,
            )
            .with_for_update()
        )
        if line is None:
            raise RetailReturnNotFound("Return line not found.")
        already = await self.session.scalar(
            select(func.coalesce(func.sum(RetailReturnRestock.quantity), 0)).where(
                RetailReturnRestock.tenant_id == tenant_id,
                RetailReturnRestock.pharmacy_id == pharmacy_id,
                RetailReturnRestock.return_line_id == line.id,
            )
        )
        if int(already or 0) + quantity > line.quantity:
            raise RetailReturnConflict("Restock quantity exceeds the quarantined quantity.")
        batch = await self.session.scalar(
            select(PharmacyInventoryBatch)
            .where(
                PharmacyInventoryBatch.tenant_id == tenant_id,
                PharmacyInventoryBatch.pharmacy_id == pharmacy_id,
                PharmacyInventoryBatch.pharmacy_product_id == line.pharmacy_product_id,
                PharmacyInventoryBatch.id == batch_id,
                PharmacyInventoryBatch.expiry_date >= date.today(),
                PharmacyInventoryBatch.disposed_at.is_(None),
            )
            .with_for_update()
        )
        if batch is None:
            raise RetailReturnConflict("Only an active, non-expired batch can be restocked.")
        balance = await self.session.scalar(
            select(PharmacyInventoryBalance)
            .where(
                PharmacyInventoryBalance.tenant_id == tenant_id,
                PharmacyInventoryBalance.pharmacy_id == pharmacy_id,
                PharmacyInventoryBalance.pharmacy_product_id == line.pharmacy_product_id,
                PharmacyInventoryBalance.batch_id == batch.id,
            )
            .with_for_update()
        )
        if balance is None:
            balance = PharmacyInventoryBalance(
                tenant_id=tenant_id,
                pharmacy_id=pharmacy_id,
                pharmacy_product_id=line.pharmacy_product_id,
                batch_id=batch.id,
                quantity=0,
            )
            self.session.add(balance)
            await self.session.flush()
        balance.quantity += quantity
        movement = PharmacyStockMovement(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            pharmacy_product_id=line.pharmacy_product_id,
            batch_id=batch.id,
            quantity=quantity,
            direction="in",
            movement_type=PharmacyStockMovementType.ADJUSTMENT_IN.value,
            reference=f"retail-return:{return_id}",
            reason=f"Approved retail return restock: {condition.strip()[:450]}",
            actor_portal_user_id=self.actor_user_id,
            retail_return_id=return_id,
            retail_return_line_id=line.id,
        )
        self.session.add(movement)
        await self.session.flush()
        self.session.add(
            RetailReturnRestock(
                tenant_id=tenant_id,
                pharmacy_id=pharmacy_id,
                return_line_id=line.id,
                pharmacy_product_id=line.pharmacy_product_id,
                batch_id=batch.id,
                movement_id=movement.id,
                quantity=quantity,
                condition=condition.strip()[:120],
                idempotency_key=idempotency_key,
                approved_by_portal_user_id=self.actor_user_id,
            )
        )
        item.status = RetailReturnStatus.RESTOCK_APPROVED.value
        item.approved_by_portal_user_id = self.actor_user_id
        item.approved_at = utc_now()
        await self.session.flush()
        return item
