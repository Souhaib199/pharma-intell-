"""Tenant-scoped, dependency-aware hard deletion for safe owner operations."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.audit.actions import AuditActionCode
from app.domains.catalog.models import Manufacturer, Product, ProductSupplier, Supplier
from app.domains.fulfillment.models import Fulfillment, FulfillmentLine
from app.domains.inventory.models import (
    Batch,
    InventoryBalance,
    StockLocation,
    StockMovement,
    Warehouse,
)
from app.domains.logistics.models import Delivery, Vehicle
from app.domains.orders.models import (
    InventoryReservation,
    ProductPrice,
    SalesOrder,
    SalesOrderLine,
)
from app.domains.pharmacies.models import Pharmacy
from app.domains.purchasing.models import (
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseReceipt,
    PurchaseReceiptLine,
)
from app.domains.receivables.models import Invoice, Payment
from app.services.audit import AuditService


class DeletionNotFound(Exception):
    """The resource is absent or outside the current tenant."""


class DeletionBlocked(Exception):
    """The resource has a dependency or is not in a deletable state."""


@dataclass(frozen=True, slots=True)
class ReferenceCheck:
    label: str
    model: Any
    conditions: tuple[Any, ...]


class DeletionService:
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

    async def delete_pharmacy(self, tenant_id: UUID, pharmacy_id: UUID) -> None:
        await self._delete(
            Pharmacy,
            tenant_id,
            pharmacy_id,
            AuditActionCode.PHARMACY_DELETED,
            "pharmacy",
            (
                ReferenceCheck(
                    "sales orders", SalesOrder, (SalesOrder.pharmacy_id == pharmacy_id,)
                ),
                ReferenceCheck("invoices", Invoice, (Invoice.pharmacy_id == pharmacy_id,)),
                ReferenceCheck("payments", Payment, (Payment.pharmacy_id == pharmacy_id,)),
                ReferenceCheck("deliveries", Delivery, (Delivery.pharmacy_id == pharmacy_id,)),
            ),
        )

    async def delete_manufacturer(self, tenant_id: UUID, manufacturer_id: UUID) -> None:
        await self._delete(
            Manufacturer,
            tenant_id,
            manufacturer_id,
            AuditActionCode.MANUFACTURER_DELETED,
            "manufacturer",
            (ReferenceCheck("products", Product, (Product.manufacturer_id == manufacturer_id,)),),
        )

    async def delete_supplier(self, tenant_id: UUID, supplier_id: UUID) -> None:
        await self._delete(
            Supplier,
            tenant_id,
            supplier_id,
            AuditActionCode.SUPPLIER_DELETED,
            "supplier",
            (
                ReferenceCheck(
                    "product supplier links",
                    ProductSupplier,
                    (ProductSupplier.supplier_id == supplier_id,),
                ),
                ReferenceCheck("batches", Batch, (Batch.supplier_id == supplier_id,)),
                ReferenceCheck(
                    "purchase orders", PurchaseOrder, (PurchaseOrder.supplier_id == supplier_id,)
                ),
                ReferenceCheck(
                    "purchase receipts",
                    PurchaseReceipt,
                    (PurchaseReceipt.supplier_id == supplier_id,),
                ),
            ),
        )

    async def delete_product(self, tenant_id: UUID, product_id: UUID) -> None:
        await self._delete(
            Product,
            tenant_id,
            product_id,
            AuditActionCode.PRODUCT_DELETED,
            "product",
            (
                ReferenceCheck(
                    "product supplier links",
                    ProductSupplier,
                    (ProductSupplier.product_id == product_id,),
                ),
                ReferenceCheck("batches", Batch, (Batch.product_id == product_id,)),
                ReferenceCheck(
                    "inventory balances",
                    InventoryBalance,
                    (InventoryBalance.product_id == product_id,),
                ),
                ReferenceCheck(
                    "stock movements", StockMovement, (StockMovement.product_id == product_id,)
                ),
                ReferenceCheck(
                    "reservations",
                    InventoryReservation,
                    (InventoryReservation.product_id == product_id,),
                ),
                ReferenceCheck(
                    "sales order lines", SalesOrderLine, (SalesOrderLine.product_id == product_id,)
                ),
                ReferenceCheck(
                    "fulfillment lines",
                    FulfillmentLine,
                    (FulfillmentLine.product_id == product_id,),
                ),
                ReferenceCheck(
                    "purchase order lines",
                    PurchaseOrderLine,
                    (PurchaseOrderLine.product_id == product_id,),
                ),
                ReferenceCheck(
                    "purchase receipt lines",
                    PurchaseReceiptLine,
                    (PurchaseReceiptLine.product_id == product_id,),
                ),
                ReferenceCheck(
                    "pricing records", ProductPrice, (ProductPrice.product_id == product_id,)
                ),
            ),
        )

    async def delete_warehouse(self, tenant_id: UUID, warehouse_id: UUID) -> None:
        await self._delete(
            Warehouse,
            tenant_id,
            warehouse_id,
            AuditActionCode.WAREHOUSE_DELETED,
            "warehouse",
            (
                ReferenceCheck(
                    "stock locations", StockLocation, (StockLocation.warehouse_id == warehouse_id,)
                ),
                ReferenceCheck(
                    "fulfillments", Fulfillment, (Fulfillment.warehouse_id == warehouse_id,)
                ),
                ReferenceCheck(
                    "purchase receipts",
                    PurchaseReceipt,
                    (PurchaseReceipt.warehouse_id == warehouse_id,),
                ),
            ),
        )

    async def delete_location(self, tenant_id: UUID, location_id: UUID) -> None:
        await self._delete(
            StockLocation,
            tenant_id,
            location_id,
            AuditActionCode.LOCATION_DELETED,
            "location",
            (
                ReferenceCheck(
                    "inventory balances",
                    InventoryBalance,
                    (InventoryBalance.location_id == location_id,),
                ),
                ReferenceCheck(
                    "stock movements",
                    StockMovement,
                    (StockMovement.source_location_id == location_id,),
                ),
                ReferenceCheck(
                    "stock movements",
                    StockMovement,
                    (StockMovement.destination_location_id == location_id,),
                ),
                ReferenceCheck(
                    "fulfillment lines",
                    FulfillmentLine,
                    (FulfillmentLine.location_id == location_id,),
                ),
                ReferenceCheck(
                    "reservations",
                    InventoryReservation,
                    (InventoryReservation.location_id == location_id,),
                ),
                ReferenceCheck(
                    "purchase receipts",
                    PurchaseReceipt,
                    (PurchaseReceipt.location_id == location_id,),
                ),
            ),
        )

    async def delete_vehicle(self, tenant_id: UUID, vehicle_id: UUID) -> None:
        await self._delete(
            Vehicle,
            tenant_id,
            vehicle_id,
            AuditActionCode.VEHICLE_DELETED,
            "vehicle",
            (ReferenceCheck("deliveries", Delivery, (Delivery.vehicle_id == vehicle_id,)),),
        )

    async def delete_price(self, tenant_id: UUID, price_id: UUID) -> None:
        await self._delete(
            ProductPrice,
            tenant_id,
            price_id,
            AuditActionCode.PRICE_DELETED,
            "price",
            (),
        )

    async def delete_order(self, tenant_id: UUID, order_id: UUID) -> None:
        order = await self._get(SalesOrder, tenant_id, order_id)
        if order.status != "draft":
            raise DeletionBlocked(
                "Only draft orders with no downstream history can be permanently deleted. "
                "Cancel this order instead."
            )
        await self._assert_unreferenced(
            (
                ReferenceCheck(
                    "reservations",
                    InventoryReservation,
                    (InventoryReservation.order_id == order_id,),
                ),
                ReferenceCheck("fulfillments", Fulfillment, (Fulfillment.order_id == order_id,)),
                ReferenceCheck("deliveries", Delivery, (Delivery.order_id == order_id,)),
                ReferenceCheck("invoices", Invoice, (Invoice.order_id == order_id,)),
            ),
            tenant_id,
        )
        await self._finish_delete(order, tenant_id, AuditActionCode.ORDER_DELETED, "order")

    async def delete_purchase_order(self, tenant_id: UUID, order_id: UUID) -> None:
        order = await self._get(PurchaseOrder, tenant_id, order_id)
        if order.status != "draft":
            raise DeletionBlocked(
                "Only draft purchase orders with no receiving history can be permanently deleted. "
                "Cancel this purchase order instead."
            )
        await self._assert_unreferenced(
            (
                ReferenceCheck(
                    "purchase receipts",
                    PurchaseReceipt,
                    (PurchaseReceipt.purchase_order_id == order_id,),
                ),
            ),
            tenant_id,
        )
        await self._finish_delete(
            order, tenant_id, AuditActionCode.PURCHASE_ORDER_DELETED, "purchase_order"
        )

    async def _delete(
        self,
        model: Any,
        tenant_id: UUID,
        record_id: UUID,
        action_code: AuditActionCode,
        target_type: str,
        checks: tuple[ReferenceCheck, ...],
    ) -> None:
        record = await self._get(model, tenant_id, record_id)
        await self._assert_unreferenced(checks, tenant_id)
        await self._finish_delete(record, tenant_id, action_code, target_type)

    async def _get(self, model: Any, tenant_id: UUID, record_id: UUID) -> Any:
        result = await self.session.execute(
            select(model)
            .where(model.tenant_id == tenant_id, model.id == record_id)
            .with_for_update()
        )
        record = result.scalar_one_or_none()
        if record is None:
            raise DeletionNotFound
        return record

    async def _assert_unreferenced(
        self, checks: tuple[ReferenceCheck, ...], tenant_id: UUID
    ) -> None:
        for check in checks:
            if await self.session.scalar(
                select(exists().where(check.model.tenant_id == tenant_id, *check.conditions))
            ):
                raise DeletionBlocked(
                    "This record cannot be permanently deleted because it is referenced by "
                    "business history. You can deactivate/archive it instead."
                )

    async def _finish_delete(
        self, record: Any, tenant_id: UUID, action_code: AuditActionCode, target_type: str
    ) -> None:
        if self.actor_user_id is not None and self.request_id:
            await self.audit.record_event(
                tenant_id=tenant_id,
                actor_user_id=self.actor_user_id,
                action_code=action_code,
                target_type=target_type,
                target_id=record.id,
                request_id=self.request_id,
            )
        await self.session.delete(record)
        await self.session.flush()
