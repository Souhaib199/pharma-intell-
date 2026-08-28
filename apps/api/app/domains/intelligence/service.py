from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, distinct, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.catalog.models import Product, ProductStatus
from app.domains.fulfillment.models import Fulfillment, FulfillmentLine, FulfillmentStatus
from app.domains.intelligence.schemas import DateRangeKey, IntelligenceRange
from app.domains.inventory.models import (
    Batch,
    BatchQualityStatus,
    InventoryBalance,
    StockLocation,
    Warehouse,
)
from app.domains.logistics.models import Delivery, DeliveryStatus, Vehicle, VehicleStatus
from app.domains.orders.models import (
    InventoryReservation,
    ReservationStatus,
    SalesOrder,
    SalesOrderLine,
)
from app.domains.pharmacies.models import Pharmacy, PharmacyStatus
from app.domains.purchasing.models import PurchaseOrder, PurchaseOrderStatus
from app.domains.quality.models import InspectionStatus, QualityInspection
from app.domains.receivables.models import (
    Invoice,
    InvoiceStatus,
    Payment,
    PaymentAllocation,
    PaymentStatus,
)
from app.domains.tenants.models import Tenant


@dataclass(frozen=True, slots=True)
class DateRange:
    key: DateRangeKey
    start: date
    end: date

    @property
    def start_at(self) -> datetime:
        return datetime.combine(self.start, time.min, UTC)

    @property
    def end_at(self) -> datetime:
        return datetime.combine(self.end, time.max, UTC)

    def read(self) -> IntelligenceRange:
        return IntelligenceRange(key=self.key, start=self.start, end=self.end)


def resolve_date_range(key: DateRangeKey, start: date | None, end: date | None) -> DateRange:
    today = utc_now().date()
    if key == DateRangeKey.TODAY:
        start, end = today, today
    elif key == DateRangeKey.LAST_7_DAYS:
        start, end = today - timedelta(days=6), today
    elif key == DateRangeKey.LAST_30_DAYS:
        start, end = today - timedelta(days=29), today
    elif key == DateRangeKey.THIS_MONTH:
        start, end = today.replace(day=1), today
    elif key == DateRangeKey.PREVIOUS_MONTH:
        end = today.replace(day=1) - timedelta(days=1)
        start = end.replace(day=1)
    elif start is None or end is None:
        raise ValueError("Custom ranges require both date_from and date_to.")
    if start is None or end is None or start > end or (end - start).days > 366 or end > today:
        raise ValueError("Date range must be ordered, bounded to 366 days, and not in the future.")
    return DateRange(key, start, end)


ZERO = Decimal("0")


class IntelligenceService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def overview(self, tenant_id: UUID, date_range: DateRange) -> dict:
        order_window = and_(
            SalesOrder.tenant_id == tenant_id,
            SalesOrder.created_at.between(date_range.start_at, date_range.end_at),
        )
        submitted = and_(
            SalesOrder.tenant_id == tenant_id,
            SalesOrder.submitted_at.between(date_range.start_at, date_range.end_at),
        )
        confirmed = and_(
            SalesOrder.tenant_id == tenant_id,
            SalesOrder.confirmed_at.between(date_range.start_at, date_range.end_at),
        )
        cancelled = and_(
            SalesOrder.tenant_id == tenant_id,
            SalesOrder.cancelled_at.between(date_range.start_at, date_range.end_at),
        )
        orders = {
            "submitted": await self._count(SalesOrder, submitted),
            "confirmed": await self._count(SalesOrder, confirmed),
            "fulfilled": await self._count(
                Fulfillment,
                Fulfillment.tenant_id == tenant_id,
                Fulfillment.status == FulfillmentStatus.DELIVERED.value,
                Fulfillment.created_at.between(date_range.start_at, date_range.end_at),
            ),
            "cancelled": await self._count(SalesOrder, cancelled),
        }
        confirmed_value = (
            await self.session.scalar(
                select(func.coalesce(func.sum(SalesOrder.grand_total), ZERO)).where(confirmed)
            )
            or ZERO
        )
        average_value = (
            await self.session.scalar(
                select(func.coalesce(func.avg(SalesOrder.grand_total), ZERO)).where(confirmed)
            )
            or ZERO
        )
        fulfilled_value = (
            await self.session.scalar(
                select(func.coalesce(func.sum(SalesOrder.grand_total), ZERO))
                .join(
                    Fulfillment,
                    and_(
                        Fulfillment.tenant_id == SalesOrder.tenant_id,
                        Fulfillment.order_id == SalesOrder.id,
                    ),
                )
                .where(order_window, Fulfillment.status == FulfillmentStatus.DELIVERED.value)
            )
            or ZERO
        )
        commercial = {
            "confirmed_order_value": Decimal(confirmed_value),
            "fulfilled_value": Decimal(fulfilled_value),
            "average_order_value": Decimal(average_value),
        }
        customers = {
            "active_pharmacies": await self._count(
                Pharmacy,
                Pharmacy.tenant_id == tenant_id,
                Pharmacy.status == PharmacyStatus.ACTIVE.value,
            ),
            "ordering_pharmacies": int(
                await self.session.scalar(
                    select(func.count(distinct(SalesOrder.pharmacy_id))).where(submitted)
                )
                or 0
            ),
            "new_pharmacies": await self._count(
                Pharmacy,
                Pharmacy.tenant_id == tenant_id,
                Pharmacy.created_at.between(date_range.start_at, date_range.end_at),
            ),
        }
        inventory = await self._inventory_totals(tenant_id)
        quality = await self._quality_counts(tenant_id)
        finance = await self._finance_totals(tenant_id, date_range)
        open_po = (
            await self.session.scalar(
                select(func.count(PurchaseOrder.id)).where(
                    PurchaseOrder.tenant_id == tenant_id,
                    PurchaseOrder.status.in_(
                        (
                            PurchaseOrderStatus.SUBMITTED.value,
                            PurchaseOrderStatus.APPROVED.value,
                            PurchaseOrderStatus.PARTIALLY_RECEIVED.value,
                        )
                    ),
                )
            )
            or 0
        )
        open_po_value = (
            await self.session.scalar(
                select(func.coalesce(func.sum(PurchaseOrder.subtotal), ZERO)).where(
                    PurchaseOrder.tenant_id == tenant_id,
                    PurchaseOrder.status.in_(
                        (
                            PurchaseOrderStatus.SUBMITTED.value,
                            PurchaseOrderStatus.APPROVED.value,
                            PurchaseOrderStatus.PARTIALLY_RECEIVED.value,
                        )
                    ),
                )
            )
            or ZERO
        )
        logistics = {
            "planned_deliveries": await self._count(
                Delivery,
                Delivery.tenant_id == tenant_id,
                Delivery.status == DeliveryStatus.PLANNED.value,
            ),
            "ready_deliveries": await self._count(
                Delivery,
                Delivery.tenant_id == tenant_id,
                Delivery.status == DeliveryStatus.READY.value,
            ),
            "dispatched_deliveries": await self._count(
                Delivery,
                Delivery.tenant_id == tenant_id,
                Delivery.status == DeliveryStatus.DISPATCHED.value,
            ),
            "delivered_deliveries": await self._count(
                Delivery,
                Delivery.tenant_id == tenant_id,
                Delivery.status == DeliveryStatus.DELIVERED.value,
            ),
            "active_vehicles": await self._count(
                Vehicle,
                Vehicle.tenant_id == tenant_id,
                Vehicle.status == VehicleStatus.AVAILABLE.value,
            ),
            "unavailable_vehicles": await self._count(
                Vehicle,
                Vehicle.tenant_id == tenant_id,
                Vehicle.status.in_(
                    (VehicleStatus.MAINTENANCE.value, VehicleStatus.UNAVAILABLE.value)
                ),
            ),
        }
        currency = (
            await self.session.scalar(
                select(Tenant.default_currency_code).where(Tenant.id == tenant_id)
            )
            or "DZD"
        )
        return {
            "date_range": date_range.read(),
            "currency_code": currency,
            "orders": orders,
            "commercial": commercial,
            "customers": customers,
            "inventory": inventory,
            "quality": quality,
            "finance": finance,
            "purchasing": {
                "open_purchase_orders": int(open_po),
                "open_purchase_order_value": Decimal(open_po_value),
                "partially_received_purchase_orders": await self._count(
                    PurchaseOrder,
                    PurchaseOrder.tenant_id == tenant_id,
                    PurchaseOrder.status == PurchaseOrderStatus.PARTIALLY_RECEIVED.value,
                ),
            },
            "logistics": logistics,
        }

    async def inventory(self, tenant_id: UUID, date_range: DateRange) -> dict:
        totals = await self._inventory_totals(tenant_id)
        today = utc_now().date()
        expiry = {
            "expired": await self._count(
                Batch, Batch.tenant_id == tenant_id, Batch.expiry_date < today
            ),
            "within_30_days": await self._count(
                Batch,
                Batch.tenant_id == tenant_id,
                Batch.expiry_date.between(today, today + timedelta(days=30)),
            ),
            "within_60_days": await self._count(
                Batch,
                Batch.tenant_id == tenant_id,
                Batch.expiry_date.between(today, today + timedelta(days=60)),
            ),
            "within_90_days": await self._count(
                Batch,
                Batch.tenant_id == tenant_id,
                Batch.expiry_date.between(today, today + timedelta(days=90)),
            ),
        }
        warehouse_rows = await self.session.execute(
            select(
                Warehouse.id, Warehouse.name, func.coalesce(func.sum(InventoryBalance.quantity), 0)
            )
            .join(
                StockLocation,
                and_(
                    StockLocation.tenant_id == Warehouse.tenant_id,
                    StockLocation.warehouse_id == Warehouse.id,
                ),
            )
            .join(
                InventoryBalance,
                and_(
                    InventoryBalance.tenant_id == StockLocation.tenant_id,
                    InventoryBalance.location_id == StockLocation.id,
                ),
            )
            .where(Warehouse.tenant_id == tenant_id)
            .group_by(Warehouse.id, Warehouse.name)
            .order_by(Warehouse.name)
        )
        by_warehouse = [
            {"warehouse_id": str(row[0]), "warehouse_name": row[1], "physical_units": int(row[2])}
            for row in warehouse_rows.all()
        ]
        sellable_exists = exists(
            select(InventoryBalance.product_id)
            .join(
                Batch,
                and_(
                    Batch.tenant_id == InventoryBalance.tenant_id,
                    Batch.id == InventoryBalance.batch_id,
                    Batch.product_id == InventoryBalance.product_id,
                ),
            )
            .join(
                StockLocation,
                and_(
                    StockLocation.tenant_id == InventoryBalance.tenant_id,
                    StockLocation.id == InventoryBalance.location_id,
                ),
            )
            .where(
                InventoryBalance.tenant_id == Product.tenant_id,
                InventoryBalance.product_id == Product.id,
                InventoryBalance.quantity > 0,
                Batch.status == "active",
                Batch.quality_status == BatchQualityStatus.RELEASED.value,
                Batch.expiry_date >= today,
                StockLocation.status == "active",
            )
        )
        products = await self.session.execute(
            select(Product.id, Product.product_code, Product.commercial_name)
            .where(
                Product.tenant_id == tenant_id,
                Product.status == ProductStatus.ACTIVE.value,
                ~sellable_exists,
            )
            .order_by(Product.commercial_name)
            .limit(100)
        )
        out_of_stock = [
            {
                "product_id": str(row[0]),
                "product_code": row[1],
                "product_name": row[2],
                "available_units": 0,
            }
            for row in products.all()
        ]
        return {
            "date_range": date_range.read(),
            "totals": totals,
            "expiry": expiry,
            "by_warehouse": by_warehouse,
            "out_of_stock_products": out_of_stock,
        }

    async def products(
        self, tenant_id: UUID, date_range: DateRange, sort: str = "value"
    ) -> list[dict]:
        quantity_ordered = func.coalesce(func.sum(SalesOrderLine.requested_quantity), 0)
        confirmed_value = func.coalesce(func.sum(SalesOrderLine.line_subtotal), ZERO)
        ordering_pharmacies = func.count(distinct(SalesOrder.pharmacy_id))
        fulfilled_quantity = (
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
                FulfillmentLine.product_id == Product.id,
                Fulfillment.status == FulfillmentStatus.DELIVERED.value,
                Fulfillment.delivered_at.between(date_range.start_at, date_range.end_at),
            )
            .correlate(Product)
            .scalar_subquery()
        )
        ordering = {
            "quantity": quantity_ordered,
            "value": confirmed_value,
            "customers": ordering_pharmacies,
        }.get(sort, confirmed_value)
        result = await self.session.execute(
            select(
                Product.id,
                Product.product_code,
                Product.commercial_name,
                quantity_ordered,
                confirmed_value,
                ordering_pharmacies,
                fulfilled_quantity,
            )
            .join(
                SalesOrderLine,
                and_(
                    SalesOrderLine.tenant_id == Product.tenant_id,
                    SalesOrderLine.product_id == Product.id,
                ),
            )
            .join(
                SalesOrder,
                and_(
                    SalesOrder.tenant_id == SalesOrderLine.tenant_id,
                    SalesOrder.id == SalesOrderLine.order_id,
                ),
            )
            .where(
                Product.tenant_id == tenant_id,
                SalesOrder.confirmed_at.between(date_range.start_at, date_range.end_at),
            )
            .group_by(Product.id, Product.product_code, Product.commercial_name)
            .order_by(ordering.desc())
            .limit(100)
        )
        return [
            {
                "product_id": str(row[0]),
                "product_code": row[1],
                "product_name": row[2],
                "quantity_ordered": int(row[3]),
                "quantity_fulfilled": int(row[6]),
                "confirmed_order_value": Decimal(row[4]),
                "ordering_pharmacies": int(row[5]),
            }
            for row in result.all()
        ]

    async def pharmacies(self, tenant_id: UUID, date_range: DateRange) -> list[dict]:
        result = await self.session.execute(
            select(
                Pharmacy.id,
                Pharmacy.customer_code,
                Pharmacy.trade_name,
                Pharmacy.legal_name,
                func.coalesce(func.sum(SalesOrder.grand_total), ZERO),
                func.count(SalesOrder.id),
                func.max(SalesOrder.confirmed_at),
            )
            .outerjoin(
                SalesOrder,
                and_(
                    SalesOrder.tenant_id == Pharmacy.tenant_id,
                    SalesOrder.pharmacy_id == Pharmacy.id,
                    SalesOrder.confirmed_at.between(date_range.start_at, date_range.end_at),
                ),
            )
            .where(Pharmacy.tenant_id == tenant_id)
            .group_by(Pharmacy.id, Pharmacy.customer_code, Pharmacy.trade_name, Pharmacy.legal_name)
            .order_by(func.sum(SalesOrder.grand_total).desc().nullslast())
            .limit(100)
        )
        return [
            {
                "pharmacy_id": str(row[0]),
                "pharmacy_code": row[1],
                "pharmacy_name": row[2] or row[3],
                "confirmed_order_value": Decimal(row[4]),
                "confirmed_orders": int(row[5]),
                "last_order_at": row[6].date() if row[6] else None,
            }
            for row in result.all()
        ]

    async def finance(self, tenant_id: UUID, date_range: DateRange) -> dict:
        return {
            "date_range": date_range.read(),
            **await self._finance_totals(tenant_id, date_range),
        }

    async def quality(self, tenant_id: UUID, date_range: DateRange) -> dict:
        return {
            "date_range": date_range.read(),
            "current_states": await self._quality_counts(tenant_id),
            "completed_in_range": {
                "passed": await self._count(
                    QualityInspection,
                    QualityInspection.tenant_id == tenant_id,
                    QualityInspection.status == InspectionStatus.PASSED.value,
                    QualityInspection.reviewed_at.between(date_range.start_at, date_range.end_at),
                ),
                "failed": await self._count(
                    QualityInspection,
                    QualityInspection.tenant_id == tenant_id,
                    QualityInspection.status == InspectionStatus.FAILED.value,
                    QualityInspection.reviewed_at.between(date_range.start_at, date_range.end_at),
                ),
            },
            "missing_completion": await self._count(
                QualityInspection,
                QualityInspection.tenant_id == tenant_id,
                QualityInspection.status == InspectionStatus.PENDING.value,
            ),
        }

    async def _inventory_totals(self, tenant_id: UUID) -> dict[str, int]:
        today = utc_now().date()
        physical = (
            await self.session.scalar(
                select(func.coalesce(func.sum(InventoryBalance.quantity), 0)).where(
                    InventoryBalance.tenant_id == tenant_id
                )
            )
            or 0
        )
        reserved = (
            await self.session.scalar(
                select(func.coalesce(func.sum(InventoryReservation.quantity), 0)).where(
                    InventoryReservation.tenant_id == tenant_id,
                    InventoryReservation.status == ReservationStatus.ACTIVE.value,
                )
            )
            or 0
        )
        released = (
            await self.session.scalar(
                select(func.coalesce(func.sum(InventoryBalance.quantity), 0))
                .join(
                    Batch,
                    and_(
                        Batch.tenant_id == InventoryBalance.tenant_id,
                        Batch.id == InventoryBalance.batch_id,
                        Batch.product_id == InventoryBalance.product_id,
                    ),
                )
                .where(
                    InventoryBalance.tenant_id == tenant_id,
                    Batch.status == "active",
                    Batch.quality_status == BatchQualityStatus.RELEASED.value,
                    Batch.expiry_date >= today,
                )
            )
            or 0
        )
        quarantined = (
            await self.session.scalar(
                select(func.coalesce(func.sum(InventoryBalance.quantity), 0))
                .join(
                    Batch,
                    and_(
                        Batch.tenant_id == InventoryBalance.tenant_id,
                        Batch.id == InventoryBalance.batch_id,
                        Batch.product_id == InventoryBalance.product_id,
                    ),
                )
                .where(
                    InventoryBalance.tenant_id == tenant_id,
                    Batch.quality_status.in_(
                        (
                            BatchQualityStatus.QUARANTINED.value,
                            BatchQualityStatus.UNDER_REVIEW.value,
                        )
                    ),
                )
            )
            or 0
        )
        rejected = (
            await self.session.scalar(
                select(func.coalesce(func.sum(InventoryBalance.quantity), 0))
                .join(
                    Batch,
                    and_(
                        Batch.tenant_id == InventoryBalance.tenant_id,
                        Batch.id == InventoryBalance.batch_id,
                        Batch.product_id == InventoryBalance.product_id,
                    ),
                )
                .where(
                    InventoryBalance.tenant_id == tenant_id,
                    Batch.quality_status == BatchQualityStatus.REJECTED.value,
                )
            )
            or 0
        )
        return {
            "physical_units": int(physical),
            "sellable_units": int(released),
            "reserved_units": int(reserved),
            "quarantined_units": int(quarantined),
            "rejected_units": int(rejected),
        }

    async def _quality_counts(self, tenant_id: UUID) -> dict[str, int]:
        result = await self.session.execute(
            select(Batch.quality_status, func.count(Batch.id))
            .where(Batch.tenant_id == tenant_id)
            .group_by(Batch.quality_status)
        )
        return {str(key): int(value) for key, value in result.all()}

    async def _finance_totals(
        self, tenant_id: UUID, date_range: DateRange
    ) -> dict[str, Decimal | dict[str, Decimal]]:
        issued = (
            await self.session.scalar(
                select(func.coalesce(func.sum(Invoice.grand_total), ZERO)).where(
                    Invoice.tenant_id == tenant_id,
                    Invoice.status.in_(
                        (
                            InvoiceStatus.ISSUED.value,
                            InvoiceStatus.PARTIALLY_PAID.value,
                            InvoiceStatus.PAID.value,
                        )
                    ),
                    Invoice.issued_at.between(date_range.start_at, date_range.end_at),
                )
            )
            or ZERO
        )
        paid = (
            await self.session.scalar(
                select(func.coalesce(func.sum(Payment.amount), ZERO)).where(
                    Payment.tenant_id == tenant_id,
                    Payment.status == PaymentStatus.RECORDED.value,
                    Payment.payment_date.between(date_range.start, date_range.end),
                )
            )
            or ZERO
        )
        allocations = (
            select(
                PaymentAllocation.invoice_id,
                func.coalesce(func.sum(PaymentAllocation.amount), ZERO).label("paid"),
            )
            .where(PaymentAllocation.tenant_id == tenant_id)
            .group_by(PaymentAllocation.invoice_id)
            .subquery()
        )
        rows = await self.session.execute(
            select(Invoice.grand_total, func.coalesce(allocations.c.paid, ZERO), Invoice.due_date)
            .outerjoin(allocations, allocations.c.invoice_id == Invoice.id)
            .where(
                Invoice.tenant_id == tenant_id,
                Invoice.status.in_(
                    (
                        InvoiceStatus.ISSUED.value,
                        InvoiceStatus.PARTIALLY_PAID.value,
                        InvoiceStatus.PAID.value,
                    )
                ),
            )
        )
        outstanding = ZERO
        overdue = ZERO
        aging = {"not_due": ZERO, "1_30": ZERO, "31_60": ZERO, "61_90": ZERO, "90_plus": ZERO}
        today = utc_now().date()
        for total, paid_amount, due_date in rows.all():
            balance = max(Decimal(total) - Decimal(paid_amount), ZERO)
            outstanding += balance
            if due_date < today:
                overdue += balance
                days = (today - due_date).days
                bucket = (
                    "1_30"
                    if days <= 30
                    else "31_60"
                    if days <= 60
                    else "61_90"
                    if days <= 90
                    else "90_plus"
                )
            else:
                bucket = "not_due"
            aging[bucket] += balance
        return {
            "issued_invoice_value": Decimal(issued),
            "payments_received": Decimal(paid),
            "outstanding_receivables": outstanding,
            "overdue_receivables": overdue,
            "aging": aging,
        }

    async def _count(self, model, *conditions) -> int:
        return int(await self.session.scalar(select(func.count(model.id)).where(*conditions)) or 0)
