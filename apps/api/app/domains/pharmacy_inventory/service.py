from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.catalog.models import Product
from app.domains.fulfillment.models import FulfillmentLine
from app.domains.logistics.models import Delivery, DeliveryStatus
from app.domains.notifications.models import NotificationSeverity
from app.domains.notifications.service import NotificationService
from app.domains.pharmacy_inventory.models import (
    PharmacyInventoryBalance,
    PharmacyInventoryBatch,
    PharmacyInventoryCondition,
    PharmacyInventorySettings,
    PharmacyProduct,
    PharmacyReorderPolicy,
    PharmacyStockMovement,
    PharmacyStockMovementType,
    PharmacyStockOutputType,
    PharmacyStockReceipt,
    PharmacyStockReceiptLine,
)
from app.domains.pharmacy_inventory.schemas import (
    PharmacyInventorySettingsUpdate,
    PharmacyProductCreate,
    PharmacyReorderPolicyUpsert,
    PharmacyStockAdjustmentCreate,
    PharmacyStockInputCreate,
    PharmacyStockOutputCreate,
)


class PharmacyInventoryNotFound(Exception):
    pass


class PharmacyInventoryConflict(Exception):
    pass


class PharmacyInventoryValidation(Exception):
    pass


@dataclass(frozen=True, slots=True)
class DeliveryImportResult:
    receipt_id: UUID
    fulfillment_id: UUID
    imported_lines: int
    duplicate: bool


class PharmacyInventoryService:
    def __init__(self, session: AsyncSession, actor_user_id: UUID, request_id: str = "") -> None:
        self.session = session
        self.actor_user_id = actor_user_id
        self.request_id = request_id

    async def list_products(
        self, tenant_id: UUID, pharmacy_id: UUID, search: str | None = None
    ) -> list[dict]:
        query = select(PharmacyProduct).where(
            PharmacyProduct.tenant_id == tenant_id,
            PharmacyProduct.pharmacy_id == pharmacy_id,
            PharmacyProduct.active.is_(True),
        )
        if search and (term := search.strip()):
            query = query.where(
                or_(PharmacyProduct.name.ilike(f"%{term}%"), PharmacyProduct.barcode_gtin == term)
            )
        products = list((await self.session.scalars(query.order_by(PharmacyProduct.name))).all())
        return [await self._product_read(tenant_id, pharmacy_id, product) for product in products]

    async def create_product(
        self, tenant_id: UUID, pharmacy_id: UUID, data: PharmacyProductCreate
    ) -> PharmacyProduct:
        if data.catalog_product_id is not None:
            catalog = await self.session.scalar(
                select(Product).where(
                    Product.tenant_id == tenant_id, Product.id == data.catalog_product_id
                )
            )
            if catalog is None:
                raise PharmacyInventoryNotFound
        else:
            catalog = None
        product = PharmacyProduct(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            catalog_product_id=data.catalog_product_id,
            name=data.name.strip(),
            barcode_gtin=data.barcode_gtin,
            manufacturer=data.manufacturer.strip() if data.manufacturer else None,
            dosage_form=data.dosage_form.strip() if data.dosage_form else None,
            pack_size=data.pack_size.strip() if data.pack_size else None,
            stock_unit=data.stock_unit.strip(),
            retail_price=data.retail_price,
        )
        if catalog is not None:
            product.name = data.name.strip() or catalog.commercial_name
            product.manufacturer = product.manufacturer
        self.session.add(product)
        await self.session.flush()
        return product

    async def get_product(self, tenant_id: UUID, pharmacy_id: UUID, product_id: UUID) -> dict:
        product = await self._product(tenant_id, pharmacy_id, product_id)
        return await self._product_read(tenant_id, pharmacy_id, product, detail=True)

    async def summary(self, tenant_id: UUID, pharmacy_id: UUID) -> dict[str, int]:
        products = list(
            (
                await self.session.scalars(
                    select(PharmacyProduct).where(
                        PharmacyProduct.tenant_id == tenant_id,
                        PharmacyProduct.pharmacy_id == pharmacy_id,
                        PharmacyProduct.active.is_(True),
                    )
                )
            ).all()
        )
        low = out = units = expiring = expired = 0
        today = date.today()
        settings = await self._settings(tenant_id, pharmacy_id)
        warning_date = today + timedelta(days=settings.expiry_warning_days)
        for product in products:
            record = await self._product_read(tenant_id, pharmacy_id, product)
            units += record["usable_quantity"]
            if (
                record["reorder_point"] is not None
                and record["usable_quantity"] <= record["reorder_point"]
            ):
                low += 1
            if record["usable_quantity"] == 0:
                out += 1
            batches = await self._batches(tenant_id, pharmacy_id, product.id)
            expiring += sum(
                1
                for batch, balance in batches
                if balance > 0 and today <= batch.expiry_date <= warning_date
            )
            expired += sum(
                1 for batch, balance in batches if balance > 0 and batch.expiry_date < today
            )
        return {
            "products": len(products),
            "units": units,
            "low_stock": low,
            "out_of_stock": out,
            "expiring": expiring,
            "expired": expired,
        }

    async def receive_stock(
        self, tenant_id: UUID, pharmacy_id: UUID, data: PharmacyStockInputCreate
    ) -> tuple[UUID, bool]:
        product = await self._product(tenant_id, pharmacy_id, data.product_id)
        if data.expiry_date < date.today():
            raise PharmacyInventoryValidation(
                "Expired stock cannot be received as available stock."
            )
        key = data.idempotency_key or f"manual:{uuid4()}"
        existing = await self.session.scalar(
            select(PharmacyStockReceipt).where(
                PharmacyStockReceipt.tenant_id == tenant_id,
                PharmacyStockReceipt.idempotency_key == key,
            )
        )
        if existing is not None:
            return existing.id, True
        receipt = PharmacyStockReceipt(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            source_type=data.source_type,
            idempotency_key=key,
            purchase_reference=data.purchase_reference,
            created_by=self.actor_user_id,
        )
        self.session.add(receipt)
        await self.session.flush()
        batch = await self._batch(
            tenant_id,
            pharmacy_id,
            product.id,
            data.lot_number,
            data.expiry_date,
            source_reference=data.purchase_reference,
            unit_cost=data.unit_cost,
        )
        movement = await self._change_balance(
            tenant_id,
            pharmacy_id,
            product.id,
            batch,
            data.quantity,
            "in",
            PharmacyStockMovementType.OPENING_BALANCE
            if data.source_type == "opening_stock"
            else PharmacyStockMovementType.RECEIPT,
            reference=data.purchase_reference,
        )
        self.session.add(
            PharmacyStockReceiptLine(
                tenant_id=tenant_id,
                pharmacy_id=pharmacy_id,
                receipt_id=receipt.id,
                pharmacy_product_id=product.id,
                batch_id=batch.id,
                movement_id=movement.id,
                quantity=data.quantity,
            )
        )
        await self._refresh_conditions(tenant_id, pharmacy_id, product.id)
        return receipt.id, False

    async def output_stock(
        self, tenant_id: UUID, pharmacy_id: UUID, data: PharmacyStockOutputCreate
    ) -> list[UUID]:
        if data.output_type not in {item.value for item in PharmacyStockOutputType}:
            raise PharmacyInventoryValidation("Unsupported stock output type.")
        product = await self._product(tenant_id, pharmacy_id, data.product_id)
        allow_expired = data.output_type == PharmacyStockOutputType.EXPIRED.value
        balances = await self._locked_batches(
            tenant_id, pharmacy_id, product.id, data.batch_id, include_expired=allow_expired
        )
        remaining = data.quantity
        movements: list[UUID] = []
        for batch, balance in balances:
            available = balance.quantity
            if not allow_expired and batch.expiry_date < date.today():
                available = 0
            if available <= 0:
                continue
            quantity = min(remaining, available)
            movement_type = (
                PharmacyStockMovementType.ADJUSTMENT_OUT
                if data.output_type == "adjustment"
                else PharmacyStockMovementType(data.output_type)
            )
            movement = await self._change_balance(
                tenant_id,
                pharmacy_id,
                product.id,
                batch,
                quantity,
                "out",
                movement_type,
                reference=data.reference,
                reason=data.reason,
                locked_balance=balance,
            )
            movements.append(movement.id)
            remaining -= quantity
            if remaining == 0:
                break
        if remaining:
            raise PharmacyInventoryConflict(
                "The requested quantity is not available in this pharmacy."
            )
        await self._refresh_conditions(tenant_id, pharmacy_id, product.id)
        return movements

    async def adjust_stock(
        self, tenant_id: UUID, pharmacy_id: UUID, data: PharmacyStockAdjustmentCreate
    ) -> list[UUID]:
        if data.direction == "in":
            if data.batch_id is None and (not data.lot_number or data.expiry_date is None):
                raise PharmacyInventoryValidation("A batch is required for stock increases.")
            if data.batch_id is not None:
                batch = await self._existing_batch(
                    tenant_id, pharmacy_id, data.product_id, data.batch_id
                )
                input_data = PharmacyStockInputCreate(
                    product_id=data.product_id,
                    lot_number=batch.lot_number,
                    expiry_date=batch.expiry_date,
                    quantity=data.quantity,
                    source_type="adjustment",
                    purchase_reference=data.reason,
                )
            else:
                input_data = PharmacyStockInputCreate(
                    product_id=data.product_id,
                    lot_number=data.lot_number or "",
                    expiry_date=data.expiry_date,
                    quantity=data.quantity,
                    source_type="adjustment",
                    purchase_reference=data.reason,
                )
            receipt_id, _ = await self.receive_stock(tenant_id, pharmacy_id, input_data)
            return [receipt_id]
        return await self.output_stock(
            tenant_id,
            pharmacy_id,
            PharmacyStockOutputCreate(
                product_id=data.product_id,
                batch_id=data.batch_id,
                quantity=data.quantity,
                output_type=PharmacyStockOutputType.ADJUSTMENT.value,
                reason=data.reason,
            ),
        )

    async def import_delivery(
        self, tenant_id: UUID, pharmacy_id: UUID, delivery_id: UUID
    ) -> DeliveryImportResult:
        delivery = await self.session.scalar(
            select(Delivery).where(
                Delivery.tenant_id == tenant_id,
                Delivery.pharmacy_id == pharmacy_id,
                Delivery.id == delivery_id,
            )
        )
        if delivery is None:
            raise PharmacyInventoryNotFound
        if delivery.status != DeliveryStatus.DELIVERED.value:
            raise PharmacyInventoryConflict(
                "Only delivered orders can be imported into private stock."
            )
        existing = await self.session.scalar(
            select(PharmacyStockReceipt).where(
                PharmacyStockReceipt.tenant_id == tenant_id,
                PharmacyStockReceipt.pharmacy_id == pharmacy_id,
                PharmacyStockReceipt.source_fulfillment_id == delivery.fulfillment_id,
            )
        )
        if existing is not None:
            count = await self.session.scalar(
                select(func.count(PharmacyStockReceiptLine.id)).where(
                    PharmacyStockReceiptLine.tenant_id == tenant_id,
                    PharmacyStockReceiptLine.receipt_id == existing.id,
                )
            )
            return DeliveryImportResult(existing.id, delivery.fulfillment_id, int(count or 0), True)
        lines = list(
            (
                await self.session.execute(
                    select(FulfillmentLine, Product)
                    .join(Product, Product.tenant_id == FulfillmentLine.tenant_id)
                    .where(
                        FulfillmentLine.tenant_id == tenant_id,
                        FulfillmentLine.fulfillment_id == delivery.fulfillment_id,
                        Product.id == FulfillmentLine.product_id,
                    )
                    .order_by(FulfillmentLine.id)
                )
            ).all()
        )
        if not lines:
            raise PharmacyInventoryValidation("The delivered order has no importable lines.")
        receipt = PharmacyStockReceipt(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            source_type="delivery_import",
            idempotency_key=f"delivery:{delivery.fulfillment_id}",
            source_fulfillment_id=delivery.fulfillment_id,
            purchase_reference=delivery.delivery_number,
            created_by=self.actor_user_id,
        )
        self.session.add(receipt)
        await self.session.flush()
        for line, catalog in lines:
            product = await self._linked_product(tenant_id, pharmacy_id, catalog)
            source_batch = await self._source_batch(tenant_id, line.product_id, line.batch_id)
            batch = await self._batch(
                tenant_id,
                pharmacy_id,
                product.id,
                source_batch.batch_number,
                source_batch.expiry_date,
                source_reference=delivery.delivery_number,
            )
            movement = await self._change_balance(
                tenant_id,
                pharmacy_id,
                product.id,
                batch,
                line.quantity,
                "in",
                PharmacyStockMovementType.DELIVERY_IMPORT,
                reference=delivery.delivery_number,
            )
            self.session.add(
                PharmacyStockReceiptLine(
                    tenant_id=tenant_id,
                    pharmacy_id=pharmacy_id,
                    receipt_id=receipt.id,
                    pharmacy_product_id=product.id,
                    batch_id=batch.id,
                    movement_id=movement.id,
                    quantity=line.quantity,
                )
            )
            await self._refresh_conditions(tenant_id, pharmacy_id, product.id)
        return DeliveryImportResult(receipt.id, delivery.fulfillment_id, len(lines), False)

    async def list_expiry(
        self, tenant_id: UUID, pharmacy_id: UUID, include_expired: bool = True
    ) -> list[dict]:
        rows = await self.session.execute(
            select(PharmacyInventoryBatch, PharmacyProduct, PharmacyInventoryBalance)
            .join(PharmacyProduct, PharmacyProduct.id == PharmacyInventoryBatch.pharmacy_product_id)
            .join(
                PharmacyInventoryBalance,
                PharmacyInventoryBalance.batch_id == PharmacyInventoryBatch.id,
            )
            .where(
                PharmacyInventoryBatch.tenant_id == tenant_id,
                PharmacyInventoryBatch.pharmacy_id == pharmacy_id,
                PharmacyProduct.tenant_id == tenant_id,
                PharmacyInventoryBalance.tenant_id == tenant_id,
                PharmacyInventoryBalance.pharmacy_id == pharmacy_id,
                PharmacyInventoryBalance.quantity > 0,
                *(() if include_expired else (PharmacyInventoryBatch.expiry_date >= date.today(),)),
            )
            .order_by(PharmacyInventoryBatch.expiry_date, PharmacyProduct.name)
        )
        today = date.today()
        return [
            {
                "id": batch.id,
                "product_id": product.id,
                "product_name": product.name,
                "lot_number": batch.lot_number,
                "expiry_date": batch.expiry_date,
                "received_date": batch.received_date,
                "quantity": balance.quantity,
                "usable_quantity": balance.quantity if batch.expiry_date >= today else 0,
                "disposed_quantity": batch.disposed_quantity,
                "expired": batch.expiry_date < today,
                "days_to_expiry": (batch.expiry_date - today).days,
            }
            for batch, product, balance in rows.all()
        ]

    async def list_movements(
        self, tenant_id: UUID, pharmacy_id: UUID, product_id: UUID | None = None
    ) -> list[dict]:
        query = (
            select(PharmacyStockMovement, PharmacyProduct, PharmacyInventoryBatch)
            .join(PharmacyProduct, PharmacyProduct.id == PharmacyStockMovement.pharmacy_product_id)
            .join(
                PharmacyInventoryBatch, PharmacyInventoryBatch.id == PharmacyStockMovement.batch_id
            )
            .where(
                PharmacyStockMovement.tenant_id == tenant_id,
                PharmacyStockMovement.pharmacy_id == pharmacy_id,
            )
        )
        if product_id is not None:
            query = query.where(PharmacyStockMovement.pharmacy_product_id == product_id)
        rows = await self.session.execute(
            query.order_by(PharmacyStockMovement.occurred_at.desc()).limit(200)
        )
        return [
            {
                "id": movement.id,
                "product_id": product.id,
                "product_name": product.name,
                "batch_id": batch.id,
                "lot_number": batch.lot_number,
                "quantity": movement.quantity,
                "direction": movement.direction,
                "movement_type": movement.movement_type,
                "reference": movement.reference,
                "reason": movement.reason,
                "occurred_at": movement.occurred_at,
            }
            for movement, product, batch in rows.all()
        ]

    async def upsert_policy(
        self, tenant_id: UUID, pharmacy_id: UUID, data: PharmacyReorderPolicyUpsert
    ) -> PharmacyReorderPolicy:
        await self._product(tenant_id, pharmacy_id, data.product_id)
        if data.target_stock < data.reorder_point:
            raise PharmacyInventoryValidation("Target stock must be at least the reorder point.")
        policy = await self.session.scalar(
            select(PharmacyReorderPolicy)
            .where(
                PharmacyReorderPolicy.tenant_id == tenant_id,
                PharmacyReorderPolicy.pharmacy_id == pharmacy_id,
                PharmacyReorderPolicy.pharmacy_product_id == data.product_id,
            )
            .with_for_update()
        )
        if policy is None:
            policy = PharmacyReorderPolicy(
                tenant_id=tenant_id,
                pharmacy_id=pharmacy_id,
                pharmacy_product_id=data.product_id,
                created_by=self.actor_user_id,
            )
            self.session.add(policy)
        policy.reorder_point, policy.target_stock, policy.enabled = (
            data.reorder_point,
            data.target_stock,
            data.enabled,
        )
        await self.session.flush()
        await self._refresh_conditions(tenant_id, pharmacy_id, data.product_id)
        return policy

    async def list_reorder(self, tenant_id: UUID, pharmacy_id: UUID) -> list[dict]:
        rows = await self.session.execute(
            select(PharmacyReorderPolicy, PharmacyProduct)
            .join(PharmacyProduct, PharmacyProduct.id == PharmacyReorderPolicy.pharmacy_product_id)
            .where(
                PharmacyReorderPolicy.tenant_id == tenant_id,
                PharmacyReorderPolicy.pharmacy_id == pharmacy_id,
            )
            .order_by(PharmacyProduct.name)
        )
        result = []
        for policy, product in rows.all():
            data = await self._product_read(tenant_id, pharmacy_id, product)
            result.append(
                {
                    "id": policy.id,
                    "product_id": product.id,
                    "reorder_point": policy.reorder_point,
                    "target_stock": policy.target_stock,
                    "enabled": policy.enabled,
                    "current_usable_quantity": data["usable_quantity"],
                    "product_name": product.name,
                }
            )
        return result

    async def get_settings(self, tenant_id: UUID, pharmacy_id: UUID) -> PharmacyInventorySettings:
        return await self._settings(tenant_id, pharmacy_id)

    async def update_settings(
        self, tenant_id: UUID, pharmacy_id: UUID, data: PharmacyInventorySettingsUpdate
    ) -> PharmacyInventorySettings:
        settings = await self._settings(tenant_id, pharmacy_id)
        settings.expiry_warning_days = data.expiry_warning_days
        settings.market_visibility = data.market_visibility
        settings.slow_moving_days = data.slow_moving_days
        settings.dead_stock_days = data.dead_stock_days
        settings.replenishment_days = data.replenishment_days
        await self.session.flush()
        return settings

    async def _product(
        self, tenant_id: UUID, pharmacy_id: UUID, product_id: UUID
    ) -> PharmacyProduct:
        product = await self.session.scalar(
            select(PharmacyProduct).where(
                PharmacyProduct.tenant_id == tenant_id,
                PharmacyProduct.pharmacy_id == pharmacy_id,
                PharmacyProduct.id == product_id,
            )
        )
        if product is None:
            raise PharmacyInventoryNotFound
        return product

    async def _product_read(
        self, tenant_id: UUID, pharmacy_id: UUID, product: PharmacyProduct, detail: bool = False
    ) -> dict:
        batches = await self._batches(tenant_id, pharmacy_id, product.id)
        total = sum(balance for _, balance in batches)
        usable = sum(balance for batch, balance in batches if batch.expiry_date >= date.today())
        policy = await self.session.scalar(
            select(PharmacyReorderPolicy).where(
                PharmacyReorderPolicy.tenant_id == tenant_id,
                PharmacyReorderPolicy.pharmacy_id == pharmacy_id,
                PharmacyReorderPolicy.pharmacy_product_id == product.id,
            )
        )
        result = {
            "id": product.id,
            "name": product.name,
            "barcode_gtin": product.barcode_gtin,
            "manufacturer": product.manufacturer,
            "dosage_form": product.dosage_form,
            "pack_size": product.pack_size,
            "stock_unit": product.stock_unit,
            "active": product.active,
            "retail_price": product.retail_price,
            "total_quantity": total,
            "usable_quantity": usable,
            "low_stock": policy is not None and policy.enabled and usable <= policy.reorder_point,
            "reorder_point": policy.reorder_point if policy else None,
            "target_stock": policy.target_stock if policy else None,
        }
        if detail:
            result["batches"] = [
                {
                    "id": batch.id,
                    "product_id": product.id,
                    "lot_number": batch.lot_number,
                    "expiry_date": batch.expiry_date,
                    "received_date": batch.received_date,
                    "quantity": balance,
                    "usable_quantity": balance if batch.expiry_date >= date.today() else 0,
                    "disposed_quantity": batch.disposed_quantity,
                    "expired": batch.expiry_date < date.today(),
                    "days_to_expiry": (batch.expiry_date - date.today()).days,
                }
                for batch, balance in batches
            ]
        return result

    async def _batches(
        self, tenant_id: UUID, pharmacy_id: UUID, product_id: UUID
    ) -> list[tuple[PharmacyInventoryBatch, int]]:
        rows = await self.session.execute(
            select(PharmacyInventoryBatch, PharmacyInventoryBalance.quantity)
            .join(
                PharmacyInventoryBalance,
                PharmacyInventoryBalance.batch_id == PharmacyInventoryBatch.id,
            )
            .where(
                PharmacyInventoryBatch.tenant_id == tenant_id,
                PharmacyInventoryBatch.pharmacy_id == pharmacy_id,
                PharmacyInventoryBatch.pharmacy_product_id == product_id,
                PharmacyInventoryBalance.tenant_id == tenant_id,
                PharmacyInventoryBalance.pharmacy_id == pharmacy_id,
            )
        )
        return [(batch, int(quantity)) for batch, quantity in rows.all()]

    async def _batch(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        product_id: UUID,
        lot_number: str,
        expiry_date: date,
        source_reference: str | None = None,
        unit_cost: Decimal | None = None,
    ) -> PharmacyInventoryBatch:
        key = f"{lot_number.strip()}:{expiry_date.isoformat()}"
        batch = await self.session.scalar(
            select(PharmacyInventoryBatch)
            .where(
                PharmacyInventoryBatch.tenant_id == tenant_id,
                PharmacyInventoryBatch.pharmacy_id == pharmacy_id,
                PharmacyInventoryBatch.pharmacy_product_id == product_id,
                PharmacyInventoryBatch.batch_key == key,
            )
            .with_for_update()
        )
        if batch is None:
            batch = PharmacyInventoryBatch(
                tenant_id=tenant_id,
                pharmacy_id=pharmacy_id,
                pharmacy_product_id=product_id,
                lot_number=lot_number.strip(),
                batch_key=key,
                expiry_date=expiry_date,
                received_date=date.today(),
                source_reference=source_reference,
                unit_cost=unit_cost,
            )
            self.session.add(batch)
            await self.session.flush()
        return batch

    async def _existing_batch(
        self, tenant_id: UUID, pharmacy_id: UUID, product_id: UUID, batch_id: UUID
    ) -> PharmacyInventoryBatch:
        batch = await self.session.scalar(
            select(PharmacyInventoryBatch).where(
                PharmacyInventoryBatch.tenant_id == tenant_id,
                PharmacyInventoryBatch.pharmacy_id == pharmacy_id,
                PharmacyInventoryBatch.pharmacy_product_id == product_id,
                PharmacyInventoryBatch.id == batch_id,
            )
        )
        if batch is None:
            raise PharmacyInventoryNotFound
        return batch

    async def _locked_batches(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        product_id: UUID,
        batch_id: UUID | None,
        include_expired: bool,
    ) -> list[tuple[PharmacyInventoryBatch, PharmacyInventoryBalance]]:
        query = (
            select(PharmacyInventoryBatch, PharmacyInventoryBalance)
            .join(
                PharmacyInventoryBalance,
                PharmacyInventoryBalance.batch_id == PharmacyInventoryBatch.id,
            )
            .where(
                PharmacyInventoryBatch.tenant_id == tenant_id,
                PharmacyInventoryBatch.pharmacy_id == pharmacy_id,
                PharmacyInventoryBatch.pharmacy_product_id == product_id,
                PharmacyInventoryBalance.tenant_id == tenant_id,
                PharmacyInventoryBalance.pharmacy_id == pharmacy_id,
            )
        )
        if batch_id is not None:
            query = query.where(PharmacyInventoryBatch.id == batch_id)
        if not include_expired:
            query = query.where(PharmacyInventoryBatch.expiry_date >= date.today())
        rows = await self.session.execute(
            query.order_by(
                PharmacyInventoryBatch.expiry_date, PharmacyInventoryBatch.id
            ).with_for_update()
        )
        return list(rows.all())

    async def _change_balance(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        product_id: UUID,
        batch: PharmacyInventoryBatch,
        quantity: int,
        direction: str,
        movement_type: PharmacyStockMovementType,
        reference: str | None = None,
        reason: str | None = None,
        locked_balance: PharmacyInventoryBalance | None = None,
    ) -> PharmacyStockMovement:
        balance = locked_balance or await self.session.scalar(
            select(PharmacyInventoryBalance)
            .where(
                PharmacyInventoryBalance.tenant_id == tenant_id,
                PharmacyInventoryBalance.pharmacy_id == pharmacy_id,
                PharmacyInventoryBalance.pharmacy_product_id == product_id,
                PharmacyInventoryBalance.batch_id == batch.id,
            )
            .with_for_update()
        )
        if balance is None:
            if direction == "out":
                raise PharmacyInventoryConflict(
                    "The requested quantity is not available in this pharmacy."
                )
            balance = PharmacyInventoryBalance(
                tenant_id=tenant_id,
                pharmacy_id=pharmacy_id,
                pharmacy_product_id=product_id,
                batch_id=batch.id,
                quantity=0,
            )
            self.session.add(balance)
            await self.session.flush()
        if direction == "out" and balance.quantity < quantity:
            raise PharmacyInventoryConflict(
                "The requested quantity is not available in this pharmacy."
            )
        balance.quantity += quantity if direction == "in" else -quantity
        movement = PharmacyStockMovement(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            pharmacy_product_id=product_id,
            batch_id=batch.id,
            quantity=quantity,
            direction=direction,
            movement_type=movement_type.value,
            reference=reference,
            reason=reason,
            actor_portal_user_id=self.actor_user_id,
        )
        self.session.add(movement)
        await self.session.flush()
        return movement

    async def _settings(self, tenant_id: UUID, pharmacy_id: UUID) -> PharmacyInventorySettings:
        settings = await self.session.scalar(
            select(PharmacyInventorySettings)
            .where(
                PharmacyInventorySettings.tenant_id == tenant_id,
                PharmacyInventorySettings.pharmacy_id == pharmacy_id,
            )
            .with_for_update()
        )
        if settings is None:
            settings = PharmacyInventorySettings(tenant_id=tenant_id, pharmacy_id=pharmacy_id)
            self.session.add(settings)
            await self.session.flush()
        return settings

    async def _linked_product(
        self, tenant_id: UUID, pharmacy_id: UUID, catalog: Product
    ) -> PharmacyProduct:
        product = await self.session.scalar(
            select(PharmacyProduct)
            .where(
                PharmacyProduct.tenant_id == tenant_id,
                PharmacyProduct.pharmacy_id == pharmacy_id,
                PharmacyProduct.catalog_product_id == catalog.id,
            )
            .with_for_update()
        )
        if product is None:
            product = PharmacyProduct(
                tenant_id=tenant_id,
                pharmacy_id=pharmacy_id,
                catalog_product_id=catalog.id,
                name=catalog.commercial_name,
                barcode_gtin=catalog.barcode_gtin,
                dosage_form=catalog.dosage_form,
                stock_unit="unit",
            )
            self.session.add(product)
            await self.session.flush()
        return product

    async def _source_batch(self, tenant_id: UUID, product_id: UUID, batch_id: UUID):
        from app.domains.inventory.models import Batch

        batch = await self.session.scalar(
            select(Batch).where(
                Batch.tenant_id == tenant_id, Batch.product_id == product_id, Batch.id == batch_id
            )
        )
        if batch is None:
            raise PharmacyInventoryValidation("The delivered line has no valid distributor batch.")
        return batch

    async def _refresh_conditions(
        self, tenant_id: UUID, pharmacy_id: UUID, product_id: UUID
    ) -> None:
        product = await self._product(tenant_id, pharmacy_id, product_id)
        record = await self._product_read(tenant_id, pharmacy_id, product)
        policy = await self.session.scalar(
            select(PharmacyReorderPolicy).where(
                PharmacyReorderPolicy.tenant_id == tenant_id,
                PharmacyReorderPolicy.pharmacy_id == pharmacy_id,
                PharmacyReorderPolicy.pharmacy_product_id == product_id,
            )
        )
        low = (
            policy is not None
            and policy.enabled
            and record["usable_quantity"] <= policy.reorder_point
        )
        out = record["usable_quantity"] == 0
        for kind, active, title, message, severity in (
            (
                "low_stock",
                low,
                "Low pharmacy stock",
                f"{product.name} is at or below its reorder point.",
                NotificationSeverity.WARNING,
            ),
            (
                "out_of_stock",
                out,
                "Pharmacy stock unavailable",
                f"{product.name} has no usable stock remaining.",
                NotificationSeverity.CRITICAL,
            ),
        ):
            condition = await self.session.scalar(
                select(PharmacyInventoryCondition)
                .where(
                    PharmacyInventoryCondition.tenant_id == tenant_id,
                    PharmacyInventoryCondition.pharmacy_id == pharmacy_id,
                    PharmacyInventoryCondition.pharmacy_product_id == product_id,
                    PharmacyInventoryCondition.condition_type == kind,
                )
                .with_for_update()
            )
            if condition is None:
                condition = PharmacyInventoryCondition(
                    tenant_id=tenant_id,
                    pharmacy_id=pharmacy_id,
                    pharmacy_product_id=product_id,
                    condition_type=kind,
                )
                self.session.add(condition)
                await self.session.flush()
            if active and not condition.active:
                condition.active, condition.cycle, condition.triggered_at, condition.resolved_at = (
                    True,
                    condition.cycle + 1,
                    utc_now(),
                    None,
                )
                await NotificationService(
                    self.session, self.actor_user_id
                ).emit_portal_for_pharmacy(
                    tenant_id=tenant_id,
                    pharmacy_id=pharmacy_id,
                    event_type=f"pharmacy.inventory.{kind}",
                    aggregate_type="pharmacy_product",
                    aggregate_id=product_id,
                    notification_type=f"pharmacy_{kind}",
                    title=title,
                    message=message,
                    severity=severity,
                    entity_type="pharmacy_product",
                    entity_id=product_id,
                    event_key_suffix=str(condition.cycle),
                )
            elif not active and condition.active:
                condition.active, condition.resolved_at = False, utc_now()
