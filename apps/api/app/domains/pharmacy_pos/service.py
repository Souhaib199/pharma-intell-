"""Atomic pharmacy-private retail sale operations."""

from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.pharmacies.models import Pharmacy
from app.domains.pharmacy_inventory.models import (
    PharmacyInventoryBalance,
    PharmacyInventoryBatch,
    PharmacyProduct,
    PharmacyStockMovement,
    PharmacyStockMovementType,
)
from app.domains.pharmacy_pos.models import (
    RetailClosing,
    RetailSale,
    RetailSaleBatchAllocation,
    RetailSaleLine,
    RetailSalePayment,
    RetailSalePaymentMethod,
    RetailSaleSequence,
    RetailSaleStatus,
)
from app.services.audit import AuditService

CENT = Decimal("0.01")


class PharmacyPOSNotFound(Exception):
    """A POS record is absent or outside the current pharmacy."""


class PharmacyPOSConflict(Exception):
    """A POS action conflicts with current stock or sale state."""


class PharmacyPOSValidation(Exception):
    """A POS input is outside the supported contract."""


def money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


class PharmacyPOSService:
    def __init__(self, session: AsyncSession, actor_user_id: UUID, request_id: str) -> None:
        self.session = session
        self.actor_user_id = actor_user_id
        self.request_id = request_id

    async def search(self, tenant_id: UUID, pharmacy_id: UUID, term: str | None) -> list[dict]:
        today = date.today()
        statement = (
            select(PharmacyProduct, func.coalesce(func.sum(PharmacyInventoryBalance.quantity), 0))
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
                PharmacyProduct.retail_price.is_not(None),
                PharmacyInventoryBatch.expiry_date >= today,
                PharmacyInventoryBatch.disposed_at.is_(None),
                PharmacyInventoryBalance.quantity > 0,
            )
            .group_by(PharmacyProduct.id)
            .order_by(PharmacyProduct.name)
            .limit(50)
        )
        if term and term.strip():
            pattern = f"%{term.strip()}%"
            statement = statement.where(
                (PharmacyProduct.name.ilike(pattern))
                | (PharmacyProduct.barcode_gtin == term.strip())
            )
        rows = await self.session.execute(statement)
        result = []
        warning_date = today + timedelta(days=30)
        for product, quantity in rows.all():
            nearest = await self.session.scalar(
                select(func.min(PharmacyInventoryBatch.expiry_date))
                .join(
                    PharmacyInventoryBalance,
                    and_(
                        PharmacyInventoryBalance.batch_id == PharmacyInventoryBatch.id,
                        PharmacyInventoryBalance.tenant_id == tenant_id,
                        PharmacyInventoryBalance.pharmacy_id == pharmacy_id,
                        PharmacyInventoryBalance.pharmacy_product_id == product.id,
                        PharmacyInventoryBalance.quantity > 0,
                    ),
                )
                .where(
                    PharmacyInventoryBatch.tenant_id == tenant_id,
                    PharmacyInventoryBatch.pharmacy_id == pharmacy_id,
                    PharmacyInventoryBatch.pharmacy_product_id == product.id,
                    PharmacyInventoryBatch.expiry_date >= today,
                    PharmacyInventoryBatch.disposed_at.is_(None),
                )
            )
            result.append(
                {
                    "id": product.id,
                    "name": product.name,
                    "barcode_gtin": product.barcode_gtin,
                    "dosage_form": product.dosage_form,
                    "pack_size": product.pack_size,
                    "stock_unit": product.stock_unit,
                    "retail_price": product.retail_price,
                    "available_quantity": int(quantity),
                    "near_expiry": nearest is not None and nearest <= warning_date,
                }
            )
        return result

    async def complete_sale(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        lines: list[dict],
        payment_method: str,
        idempotency_key: str,
        can_discount: bool,
    ) -> RetailSale:
        existing = await self.session.scalar(
            select(RetailSale)
            .where(
                RetailSale.tenant_id == tenant_id,
                RetailSale.pharmacy_id == pharmacy_id,
                RetailSale.idempotency_key == idempotency_key,
            )
            .with_for_update()
        )
        if existing is not None:
            return existing
        if not lines or len(lines) > 100:
            raise PharmacyPOSValidation("A sale must contain between one and 100 lines.")
        if payment_method not in {method.value for method in RetailSalePaymentMethod}:
            raise PharmacyPOSValidation("Unsupported payment method.")
        normalized: dict[UUID, Decimal] = {}
        discounts: dict[UUID, Decimal] = {}
        for item in lines:
            product_id = item["product_id"]
            if product_id in normalized:
                raise PharmacyPOSValidation("A product may appear only once in a sale.")
            quantity = int(item["quantity"])
            discount = money(Decimal(item.get("discount", 0)))
            if quantity < 1 or quantity > 1_000_000 or discount < 0:
                raise PharmacyPOSValidation("Sale quantities and discounts are invalid.")
            if discount and not can_discount:
                raise PharmacyPOSConflict("Discount permission is required.")
            normalized[product_id] = Decimal(quantity)
            discounts[product_id] = discount

        products = list(
            (
                await self.session.execute(
                    select(PharmacyProduct)
                    .where(
                        PharmacyProduct.tenant_id == tenant_id,
                        PharmacyProduct.pharmacy_id == pharmacy_id,
                        PharmacyProduct.id.in_(normalized),
                        PharmacyProduct.active.is_(True),
                        PharmacyProduct.retail_price.is_not(None),
                    )
                    .order_by(PharmacyProduct.id)
                    .with_for_update()
                )
            ).scalars()
        )
        if len(products) != len(normalized):
            raise PharmacyPOSNotFound("One or more sellable products were not found.")

        now = utc_now()
        sale = RetailSale(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            sale_number=await self._next_sale_number(tenant_id, pharmacy_id, now.year),
            source="walk_in",
            status=RetailSaleStatus.DRAFT.value,
            idempotency_key=idempotency_key,
            created_by_portal_user_id=self.actor_user_id,
        )
        self.session.add(sale)
        await self.session.flush()
        await AuditService(self.session).record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=AuditActionCode.POS_SALE_CREATED,
            target_type="pharmacy_retail_sale",
            target_id=sale.id,
            request_id=self.request_id,
        )
        total_subtotal = Decimal("0")
        total_discount = Decimal("0")
        for product in products:
            quantity = int(normalized[product.id])
            subtotal = money(product.retail_price * quantity)
            discount = discounts[product.id]
            if discount > subtotal:
                raise PharmacyPOSValidation("A discount cannot exceed its line subtotal.")
            line = RetailSaleLine(
                tenant_id=tenant_id,
                pharmacy_id=pharmacy_id,
                sale_id=sale.id,
                pharmacy_product_id=product.id,
                product_name_snapshot=product.name,
                barcode_snapshot=product.barcode_gtin,
                quantity=quantity,
                unit_price=product.retail_price,
                discount=discount,
                line_total=subtotal - discount,
            )
            self.session.add(line)
            await self.session.flush()
            allocations = await self._allocate(
                product, quantity, sale.id, line.id, tenant_id, pharmacy_id
            )
            from app.domains.pharmacy_inventory.service import PharmacyInventoryService

            await PharmacyInventoryService(
                self.session, actor_user_id=self.actor_user_id, request_id=self.request_id
            )._refresh_conditions(tenant_id, pharmacy_id, product.id)
            costs = [allocation.unit_cost_snapshot for allocation in allocations]
            if all(cost is not None for cost in costs):
                line.cost_total_snapshot = sum(
                    allocation.unit_cost_snapshot * allocation.quantity
                    for allocation in allocations
                )
                line.cost_complete = True
            total_subtotal += subtotal
            total_discount += discount
            if discount:
                await AuditService(self.session).record_event(
                    tenant_id=tenant_id,
                    actor_user_id=self.actor_user_id,
                    action_code=AuditActionCode.POS_DISCOUNT_APPLIED,
                    target_type="pharmacy_retail_sale_line",
                    target_id=line.id,
                    request_id=self.request_id,
                )
        sale.subtotal = total_subtotal
        sale.discount_total = total_discount
        sale.total = total_subtotal - total_discount
        sale.payment_status = "paid"
        sale.status = RetailSaleStatus.COMPLETED.value
        sale.completed_at = now
        self.session.add(
            RetailSalePayment(
                tenant_id=tenant_id,
                pharmacy_id=pharmacy_id,
                sale_id=sale.id,
                method=payment_method,
                amount=sale.total,
            )
        )
        await self.session.flush()
        await AuditService(self.session).record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=AuditActionCode.POS_SALE_COMPLETED,
            target_type="pharmacy_retail_sale",
            target_id=sale.id,
            request_id=self.request_id,
        )
        return sale

    async def complete_marketplace_sale(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        reservation_id: UUID,
        product_id: UUID,
        quantity: int,
        unit_price: Decimal,
        idempotency_key: str,
    ) -> RetailSale:
        """Record marketplace revenue while allocating stock exactly once."""
        existing = await self.session.scalar(
            select(RetailSale)
            .where(
                RetailSale.tenant_id == tenant_id,
                RetailSale.pharmacy_id == pharmacy_id,
                RetailSale.marketplace_reservation_id == reservation_id,
            )
            .with_for_update()
        )
        if existing is not None:
            return existing
        if quantity < 1 or unit_price < 0:
            raise PharmacyPOSValidation("Marketplace sale quantity and price are invalid.")
        product = await self.session.scalar(
            select(PharmacyProduct)
            .where(
                PharmacyProduct.tenant_id == tenant_id,
                PharmacyProduct.pharmacy_id == pharmacy_id,
                PharmacyProduct.id == product_id,
                PharmacyProduct.active.is_(True),
            )
            .with_for_update()
        )
        if product is None:
            raise PharmacyPOSNotFound("The marketplace product was not found.")
        now = utc_now()
        sale = RetailSale(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            sale_number=await self._next_sale_number(tenant_id, pharmacy_id, now.year),
            source="marketplace",
            status=RetailSaleStatus.DRAFT.value,
            idempotency_key=idempotency_key,
            marketplace_reservation_id=reservation_id,
            created_by_portal_user_id=self.actor_user_id,
        )
        self.session.add(sale)
        await self.session.flush()
        line_total = money(unit_price * quantity)
        line = RetailSaleLine(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            sale_id=sale.id,
            pharmacy_product_id=product.id,
            product_name_snapshot=product.name,
            barcode_snapshot=product.barcode_gtin,
            quantity=quantity,
            unit_price=unit_price,
            discount=Decimal("0"),
            line_total=line_total,
        )
        self.session.add(line)
        await self.session.flush()
        allocations = await self._allocate(
            product, quantity, sale.id, line.id, tenant_id, pharmacy_id
        )
        if all(allocation.unit_cost_snapshot is not None for allocation in allocations):
            line.cost_total_snapshot = sum(
                allocation.unit_cost_snapshot * allocation.quantity for allocation in allocations
            )
            line.cost_complete = True
        sale.subtotal = line_total
        sale.total = line_total
        sale.payment_status = "recorded"
        sale.status = RetailSaleStatus.COMPLETED.value
        sale.completed_at = now
        self.session.add(
            RetailSalePayment(
                tenant_id=tenant_id,
                pharmacy_id=pharmacy_id,
                sale_id=sale.id,
                method=RetailSalePaymentMethod.OTHER.value,
                amount=line_total,
            )
        )
        await self.session.flush()
        return sale

    async def _next_sale_number(self, tenant_id: UUID, pharmacy_id: UUID, year: int) -> str:
        pharmacy = await self.session.scalar(
            select(Pharmacy)
            .where(Pharmacy.tenant_id == tenant_id, Pharmacy.id == pharmacy_id)
            .with_for_update()
        )
        if pharmacy is None:
            raise PharmacyPOSNotFound("Pharmacy not found.")
        sequence = await self.session.scalar(
            select(RetailSaleSequence)
            .where(
                RetailSaleSequence.tenant_id == tenant_id,
                RetailSaleSequence.pharmacy_id == pharmacy_id,
                RetailSaleSequence.business_year == year,
            )
            .with_for_update()
        )
        if sequence is None:
            sequence = RetailSaleSequence(
                tenant_id=tenant_id, pharmacy_id=pharmacy_id, business_year=year, next_number=1
            )
            self.session.add(sequence)
            await self.session.flush()
        number = sequence.next_number
        sequence.next_number += 1
        return f"POS-{year}-{number:06d}"

    async def _allocate(
        self,
        product: PharmacyProduct,
        quantity: int,
        sale_id: UUID,
        sale_line_id: UUID,
        tenant_id: UUID,
        pharmacy_id: UUID,
    ) -> list[RetailSaleBatchAllocation]:
        rows = list(
            (
                await self.session.execute(
                    select(PharmacyInventoryBatch, PharmacyInventoryBalance)
                    .join(
                        PharmacyInventoryBalance,
                        and_(
                            PharmacyInventoryBalance.tenant_id == PharmacyInventoryBatch.tenant_id,
                            PharmacyInventoryBalance.pharmacy_id
                            == PharmacyInventoryBatch.pharmacy_id,
                            PharmacyInventoryBalance.pharmacy_product_id
                            == PharmacyInventoryBatch.pharmacy_product_id,
                            PharmacyInventoryBalance.batch_id == PharmacyInventoryBatch.id,
                        ),
                    )
                    .where(
                        PharmacyInventoryBatch.tenant_id == tenant_id,
                        PharmacyInventoryBatch.pharmacy_id == pharmacy_id,
                        PharmacyInventoryBatch.pharmacy_product_id == product.id,
                        PharmacyInventoryBatch.expiry_date >= date.today(),
                        PharmacyInventoryBatch.disposed_at.is_(None),
                        PharmacyInventoryBalance.quantity > 0,
                    )
                    .order_by(PharmacyInventoryBatch.expiry_date, PharmacyInventoryBatch.id)
                    .with_for_update()
                )
            ).all()
        )
        if sum(balance.quantity for _, balance in rows) < quantity:
            raise PharmacyPOSConflict("The requested quantity is not available in pharmacy stock.")
        remaining = quantity
        allocations: list[RetailSaleBatchAllocation] = []
        for batch, balance in rows:
            taken = min(remaining, balance.quantity)
            if taken <= 0:
                continue
            balance.quantity -= taken
            movement = PharmacyStockMovement(
                tenant_id=tenant_id,
                pharmacy_id=pharmacy_id,
                pharmacy_product_id=product.id,
                batch_id=batch.id,
                quantity=taken,
                direction="out",
                movement_type=PharmacyStockMovementType.SALE.value,
                reference=f"retail-sale:{sale_id}",
                reason="Pharmacy retail sale",
                actor_portal_user_id=self.actor_user_id,
                retail_sale_id=sale_id,
                retail_sale_line_id=sale_line_id,
            )
            self.session.add(movement)
            await self.session.flush()
            allocation = RetailSaleBatchAllocation(
                tenant_id=tenant_id,
                pharmacy_id=pharmacy_id,
                sale_id=sale_id,
                sale_line_id=sale_line_id,
                pharmacy_product_id=product.id,
                batch_id=batch.id,
                quantity=taken,
                unit_cost_snapshot=batch.unit_cost,
            )
            self.session.add(allocation)
            allocations.append(allocation)
            remaining -= taken
            if remaining == 0:
                break
        await self.session.flush()
        return allocations

    async def list_sales(
        self, tenant_id: UUID, pharmacy_id: UUID, limit: int = 50
    ) -> list[RetailSale]:
        result = await self.session.execute(
            select(RetailSale)
            .where(RetailSale.tenant_id == tenant_id, RetailSale.pharmacy_id == pharmacy_id)
            .order_by(RetailSale.created_at.desc())
            .limit(min(limit, 100))
        )
        return list(result.scalars().all())

    async def get_sale(self, tenant_id: UUID, pharmacy_id: UUID, sale_id: UUID) -> RetailSale:
        sale = await self.session.scalar(
            select(RetailSale).where(
                RetailSale.tenant_id == tenant_id,
                RetailSale.pharmacy_id == pharmacy_id,
                RetailSale.id == sale_id,
            )
        )
        if sale is None:
            raise PharmacyPOSNotFound("Sale not found.")
        return sale

    async def sale_read(self, sale: RetailSale) -> dict:
        lines = list(
            (
                await self.session.execute(
                    select(RetailSaleLine)
                    .where(
                        RetailSaleLine.tenant_id == sale.tenant_id,
                        RetailSaleLine.pharmacy_id == sale.pharmacy_id,
                        RetailSaleLine.sale_id == sale.id,
                    )
                    .order_by(RetailSaleLine.created_at)
                )
            ).scalars()
        )
        payment = await self.session.scalar(
            select(RetailSalePayment).where(
                RetailSalePayment.tenant_id == sale.tenant_id,
                RetailSalePayment.pharmacy_id == sale.pharmacy_id,
                RetailSalePayment.sale_id == sale.id,
            )
        )
        return {
            "id": sale.id,
            "sale_number": sale.sale_number,
            "source": sale.source,
            "status": sale.status,
            "subtotal": sale.subtotal,
            "discount_total": sale.discount_total,
            "total": sale.total,
            "payment_status": sale.payment_status,
            "created_at": sale.created_at,
            "completed_at": sale.completed_at,
            "voided_at": sale.voided_at,
            "void_reason": sale.void_reason,
            "lines": [
                {
                    "id": line.id,
                    "product_id": line.pharmacy_product_id,
                    "product_name": line.product_name_snapshot,
                    "barcode": line.barcode_snapshot,
                    "quantity": line.quantity,
                    "unit_price": line.unit_price,
                    "discount": line.discount,
                    "line_total": line.line_total,
                    "cost_available": line.cost_complete,
                }
                for line in lines
            ],
            "payment": {"method": payment.method, "amount": payment.amount} if payment else None,
        }

    async def void_sale(
        self, tenant_id: UUID, pharmacy_id: UUID, sale_id: UUID, reason: str
    ) -> RetailSale:
        if len(reason.strip()) < 3:
            raise PharmacyPOSValidation("A void reason is required.")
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
            raise PharmacyPOSNotFound("Sale not found.")
        if sale.status == RetailSaleStatus.VOIDED.value:
            return sale
        if sale.status != RetailSaleStatus.COMPLETED.value:
            raise PharmacyPOSConflict("Only completed sales can be voided.")
        allocations = list(
            (
                await self.session.execute(
                    select(RetailSaleBatchAllocation)
                    .where(
                        RetailSaleBatchAllocation.tenant_id == tenant_id,
                        RetailSaleBatchAllocation.pharmacy_id == pharmacy_id,
                        RetailSaleBatchAllocation.sale_id == sale.id,
                    )
                    .order_by(RetailSaleBatchAllocation.batch_id)
                )
            ).scalars()
        )
        for allocation in allocations:
            balance = await self.session.scalar(
                select(PharmacyInventoryBalance)
                .where(
                    PharmacyInventoryBalance.tenant_id == tenant_id,
                    PharmacyInventoryBalance.pharmacy_id == pharmacy_id,
                    PharmacyInventoryBalance.pharmacy_product_id == allocation.pharmacy_product_id,
                    PharmacyInventoryBalance.batch_id == allocation.batch_id,
                )
                .with_for_update()
            )
            if balance is None:
                raise PharmacyPOSConflict("The original stock balance is unavailable.")
            balance.quantity += allocation.quantity
            self.session.add(
                PharmacyStockMovement(
                    tenant_id=tenant_id,
                    pharmacy_id=pharmacy_id,
                    pharmacy_product_id=allocation.pharmacy_product_id,
                    batch_id=allocation.batch_id,
                    quantity=allocation.quantity,
                    direction="in",
                    movement_type=PharmacyStockMovementType.ADJUSTMENT_IN.value,
                    reference=f"retail-sale:{sale.sale_number}:void",
                    reason=reason.strip()[:500],
                    actor_portal_user_id=self.actor_user_id,
                    retail_sale_id=sale.id,
                    retail_sale_line_id=allocation.sale_line_id,
                )
            )
        sale.status = RetailSaleStatus.VOIDED.value
        sale.payment_status = "voided"
        sale.voided_at = utc_now()
        sale.void_reason = reason.strip()[:500]
        await self.session.flush()
        await AuditService(self.session).record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=AuditActionCode.POS_SALE_VOIDED,
            target_type="pharmacy_retail_sale",
            target_id=sale.id,
            request_id=self.request_id,
        )
        return sale

    async def summary(self, tenant_id: UUID, pharmacy_id: UUID, business_date: date) -> dict:
        start = datetime.combine(business_date, datetime.min.time())
        end = start + timedelta(days=1)
        completed = select(RetailSale).where(
            RetailSale.tenant_id == tenant_id,
            RetailSale.pharmacy_id == pharmacy_id,
            RetailSale.completed_at >= start,
            RetailSale.completed_at < end,
        )
        sales = list((await self.session.execute(completed)).scalars().all())
        active = [sale for sale in sales if sale.status == RetailSaleStatus.COMPLETED.value]
        voids = [sale for sale in sales if sale.status == RetailSaleStatus.VOIDED.value]
        payments = list(
            (
                await self.session.execute(
                    select(RetailSalePayment, RetailSale)
                    .join(RetailSale, RetailSale.id == RetailSalePayment.sale_id)
                    .where(
                        RetailSalePayment.tenant_id == tenant_id,
                        RetailSalePayment.pharmacy_id == pharmacy_id,
                        RetailSale.completed_at >= start,
                        RetailSale.completed_at < end,
                    )
                )
            ).all()
        )
        cash = sum(
            (payment.amount for payment, sale in payments if payment.method == "cash"), Decimal("0")
        )
        card = sum(
            (payment.amount for payment, sale in payments if payment.method == "card"), Decimal("0")
        )
        return {
            "business_date": business_date,
            "sales_count": len(active),
            "gross_sales": sum((sale.total for sale in active), Decimal("0")),
            "discounts": sum((sale.discount_total for sale in active), Decimal("0")),
            "voids": sum((sale.total for sale in voids), Decimal("0")),
            "cash_expected": cash,
            "card_recorded": card,
        }

    async def close_day(
        self, tenant_id: UUID, pharmacy_id: UUID, business_date: date, actual_cash: Decimal | None
    ) -> RetailClosing:
        existing = await self.session.scalar(
            select(RetailClosing).where(
                RetailClosing.tenant_id == tenant_id,
                RetailClosing.pharmacy_id == pharmacy_id,
                RetailClosing.business_date == business_date,
            )
        )
        if existing is not None:
            raise PharmacyPOSConflict("This business date is already closed.")
        summary = await self.summary(tenant_id, pharmacy_id, business_date)
        summary.pop("business_date")
        actual = money(actual_cash) if actual_cash is not None else None
        closing = RetailClosing(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            business_date=business_date,
            actual_cash=actual,
            variance=actual - summary["cash_expected"] if actual is not None else None,
            closed_by_portal_user_id=self.actor_user_id,
            **summary,
        )
        self.session.add(closing)
        await self.session.flush()
        await AuditService(self.session).record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=AuditActionCode.POS_CLOSING_COMPLETED,
            target_type="pharmacy_retail_closing",
            target_id=closing.id,
            request_id=self.request_id,
        )
        return closing
