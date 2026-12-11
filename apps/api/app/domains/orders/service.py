"""Tenant-scoped pricing, ordering, and reservation use cases."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.actions.service import ActionService
from app.domains.actions.triggers import ActionTrigger
from app.domains.audit.actions import AuditActionCode
from app.domains.audit.models import AuditEvent
from app.domains.catalog.models import Product, ProductStatus
from app.domains.credit_control.models import CreditOrderOverride, CustomerCreditHold
from app.domains.credit_control.service import customer_exposure
from app.domains.fulfillment.models import Fulfillment
from app.domains.inventory.models import (
    Batch,
    BatchQualityStatus,
    BatchStatus,
    InventoryBalance,
    LocationStatus,
    LocationType,
    StockLocation,
)
from app.domains.notifications.models import NotificationSeverity
from app.domains.notifications.service import NotificationService
from app.domains.orders.models import (
    AllocationStatus,
    InventoryReservation,
    OrderNumberCounter,
    OrderStatus,
    ProductPrice,
    ReservationStatus,
    SalesOrder,
    SalesOrderLine,
)
from app.domains.orders.schemas import (
    OrderCreate,
    OrderUpdate,
    PriceCreate,
    PriceUpdate,
)
from app.domains.pharmacies.models import Pharmacy, PharmacyStatus
from app.domains.receivables.models import Invoice, InvoiceStatus
from app.domains.tenants.models import Tenant
from app.services.audit import AuditService

PAGE_SIZE_MAX = 100


class OrdersNotFound(Exception):
    """An order or pricing resource is absent or outside the current tenant."""


class OrdersConflict(Exception):
    """An ordering operation conflicts with the current state."""


class CustomerCreditHoldConflict(OrdersConflict):
    """A new order is blocked by a manually placed customer credit hold."""


class InsufficientStock(OrdersConflict):
    def __init__(self, requested: int, available: int) -> None:
        self.requested = requested
        self.available = available
        super().__init__(f"Insufficient stock: {available} available for {requested} requested.")


@dataclass(frozen=True, slots=True)
class PriceRecord:
    price: ProductPrice
    product: Product


@dataclass(frozen=True, slots=True)
class OrderLineRecord:
    line: SalesOrderLine
    product: Product
    available_quantity: int | None = None


@dataclass(frozen=True, slots=True)
class ReservationRecord:
    reservation: InventoryReservation
    batch: Batch
    location: StockLocation


@dataclass(frozen=True, slots=True)
class OrderRecord:
    order: SalesOrder
    pharmacy: Pharmacy
    lines: list[OrderLineRecord]
    reservations: list[ReservationRecord]


@dataclass(frozen=True, slots=True)
class OrderPageResult:
    items: list[OrderRecord]
    page: int
    page_size: int
    total: int


@dataclass(frozen=True, slots=True)
class PricePageResult:
    items: list[PriceRecord]
    page: int
    page_size: int
    total: int


@dataclass(frozen=True, slots=True)
class AvailabilityResult:
    product_id: UUID
    on_hand: int
    reserved: int
    quarantined: int
    released_usable: int
    available: int


class OrderService:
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
        self.notifications = NotificationService(session, actor_user_id) if actor_user_id else None

    async def create_price(self, tenant_id: UUID, data: PriceCreate) -> ProductPrice:
        await self._active_product(tenant_id, data.product_id)
        await self._ensure_price_range_available(
            tenant_id,
            data.product_id,
            data.currency_code,
            data.effective_from,
            data.effective_to,
        )
        price = ProductPrice(tenant_id=tenant_id, **data.model_dump())
        self.session.add(price)
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.PRICE_CREATED, price.id)
        return price

    async def update_price(
        self, tenant_id: UUID, price_id: UUID, data: PriceUpdate
    ) -> ProductPrice:
        price = await self._get_price(tenant_id, price_id)
        values = data.model_dump(exclude_unset=True)
        effective_from = values.get("effective_from", price.effective_from)
        effective_to = values.get("effective_to", price.effective_to)
        if effective_to is not None and effective_to < effective_from:
            raise ValueError("The price effective date range is invalid.")
        if "effective_from" in values or "effective_to" in values:
            await self._ensure_price_range_available(
                tenant_id,
                price.product_id,
                price.currency_code,
                effective_from,
                effective_to,
                excluding=price.id,
            )
        for field, value in values.items():
            setattr(price, field, value)
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.PRICE_UPDATED, price.id)
        return price

    async def get_price(self, tenant_id: UUID, price_id: UUID) -> PriceRecord:
        result = await self.session.execute(
            select(ProductPrice, Product)
            .join(
                Product,
                and_(
                    Product.tenant_id == ProductPrice.tenant_id,
                    Product.id == ProductPrice.product_id,
                ),
            )
            .where(ProductPrice.tenant_id == tenant_id, ProductPrice.id == price_id)
        )
        row = result.first()
        if row is None:
            raise OrdersNotFound
        return PriceRecord(row[0], row[1])

    async def list_prices(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        product_id: UUID | None = None,
        active: bool | None = None,
    ) -> PricePageResult:
        self._validate_pagination(page, page_size)
        statement = (
            select(ProductPrice, Product)
            .join(
                Product,
                and_(
                    Product.tenant_id == ProductPrice.tenant_id,
                    Product.id == ProductPrice.product_id,
                ),
            )
            .where(ProductPrice.tenant_id == tenant_id)
        )
        if product_id is not None:
            statement = statement.where(ProductPrice.product_id == product_id)
        if active is not None:
            statement = statement.where(ProductPrice.active == active)
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        result = await self.session.execute(
            statement.order_by(ProductPrice.effective_from.desc(), ProductPrice.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return PricePageResult(
            [PriceRecord(row[0], row[1]) for row in result.all()], page, page_size, total
        )

    async def create_order(
        self, tenant_id: UUID, actor_user_id: UUID, data: OrderCreate
    ) -> OrderRecord:
        pharmacy = await self._active_pharmacy(tenant_id, data.pharmacy_id)
        tenant = await self.session.get(Tenant, tenant_id)
        if tenant is None:
            raise OrdersNotFound
        products = await self._active_products(tenant_id, [line.product_id for line in data.lines])
        missing = {line.product_id for line in data.lines} - set(products)
        if missing:
            raise OrdersNotFound
        prices = await self._prices_for_products(
            tenant_id, list(products), tenant.default_currency_code, date.today()
        )
        if len(prices) != len(products):
            raise OrdersConflict("A current price is required for every order product.")
        order = SalesOrder(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy.id,
            order_number=await self._next_order_number(tenant_id),
            currency_code=tenant.default_currency_code,
            created_by=actor_user_id,
            customer_reference=data.customer_reference,
            notes=data.notes,
        )
        self.session.add(order)
        await self.session.flush()
        subtotal = Decimal("0")
        for requested in data.lines:
            unit_price = prices[requested.product_id].unit_price
            line_subtotal = (unit_price * requested.quantity).quantize(Decimal("0.01"))
            self.session.add(
                SalesOrderLine(
                    tenant_id=tenant_id,
                    order_id=order.id,
                    product_id=requested.product_id,
                    requested_quantity=requested.quantity,
                    unit_price=unit_price,
                    line_subtotal=line_subtotal,
                )
            )
            subtotal += line_subtotal
        order.subtotal = subtotal
        order.grand_total = subtotal
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.ORDER_CREATED, order.id)
        return await self.get_order(tenant_id, order.id)

    async def update_order(self, tenant_id: UUID, order_id: UUID, data: OrderUpdate) -> OrderRecord:
        record = await self.get_order(tenant_id, order_id)
        if record.order.status != OrderStatus.DRAFT.value:
            raise OrdersConflict("Only draft orders can be updated.")
        values = data.model_dump(exclude_unset=True)
        if "customer_reference" in values:
            record.order.customer_reference = values["customer_reference"]
        if "notes" in values:
            record.order.notes = values["notes"]
        if data.lines is not None:
            lines = data.lines
            products = await self._active_products(tenant_id, [line.product_id for line in lines])
            tenant = await self.session.get(Tenant, tenant_id)
            if tenant is None:
                raise OrdersNotFound
            prices = await self._prices_for_products(
                tenant_id, list(products), tenant.default_currency_code, date.today()
            )
            if len(products) != len(prices):
                raise OrdersConflict("A current price is required for every order product.")
            await self.session.execute(
                delete(SalesOrderLine).where(
                    SalesOrderLine.tenant_id == tenant_id, SalesOrderLine.order_id == order_id
                )
            )
            subtotal = Decimal("0")
            for requested in lines:
                unit_price = prices[requested.product_id].unit_price
                line_subtotal = (unit_price * requested.quantity).quantize(Decimal("0.01"))
                self.session.add(
                    SalesOrderLine(
                        tenant_id=tenant_id,
                        order_id=order_id,
                        product_id=requested.product_id,
                        requested_quantity=requested.quantity,
                        unit_price=unit_price,
                        line_subtotal=line_subtotal,
                    )
                )
                subtotal += line_subtotal
            record.order.subtotal = subtotal
            record.order.grand_total = subtotal
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.ORDER_UPDATED, order_id)
        return await self.get_order(tenant_id, order_id)

    async def get_order(self, tenant_id: UUID, order_id: UUID) -> OrderRecord:
        order_result = await self.session.execute(
            select(SalesOrder, Pharmacy)
            .join(
                Pharmacy,
                and_(
                    Pharmacy.tenant_id == SalesOrder.tenant_id,
                    Pharmacy.id == SalesOrder.pharmacy_id,
                ),
            )
            .where(SalesOrder.tenant_id == tenant_id, SalesOrder.id == order_id)
        )
        order_row = order_result.first()
        if order_row is None:
            raise OrdersNotFound
        lines_result = await self.session.execute(
            select(SalesOrderLine, Product)
            .join(
                Product,
                and_(
                    Product.tenant_id == SalesOrderLine.tenant_id,
                    Product.id == SalesOrderLine.product_id,
                ),
            )
            .where(SalesOrderLine.tenant_id == tenant_id, SalesOrderLine.order_id == order_id)
            .order_by(SalesOrderLine.created_at, SalesOrderLine.id)
        )
        reservations_result = await self.session.execute(
            select(InventoryReservation, Batch, StockLocation)
            .join(
                Batch,
                and_(
                    Batch.tenant_id == InventoryReservation.tenant_id,
                    Batch.product_id == InventoryReservation.product_id,
                    Batch.id == InventoryReservation.batch_id,
                ),
            )
            .join(
                StockLocation,
                and_(
                    StockLocation.tenant_id == InventoryReservation.tenant_id,
                    StockLocation.id == InventoryReservation.location_id,
                ),
            )
            .where(
                InventoryReservation.tenant_id == tenant_id,
                InventoryReservation.order_id == order_id,
            )
            .order_by(Batch.expiry_date, Batch.id)
        )
        line_rows = lines_result.all()
        # What is actually on the shelf for each line, now. The desk needs
        # this before it confirms, not after it allocates: the whole point
        # of showing it is to catch an order that cannot be filled while
        # the pharmacy is still on the telephone.
        sellable = await self._sellable_by_product(
            tenant_id, [row[0].product_id for row in line_rows]
        )
        return OrderRecord(
            order_row[0],
            order_row[1],
            [
                OrderLineRecord(line, product, sellable.get(line.product_id, 0))
                for line, product in line_rows
            ],
            [ReservationRecord(row[0], row[1], row[2]) for row in reservations_result.all()],
        )

    async def _sellable_by_product(
        self, tenant_id: UUID, product_ids: list[UUID]
    ) -> dict[UUID, int]:
        """Sellable units per product: all three gates passed, not expired.

        One grouped query rather than one per line. `available_quantity` is
        the column that already encodes received, released and put away, so
        this adds only the conditions that sit outside a balance row.
        """
        if not product_ids:
            return {}
        rows = await self.session.execute(
            select(
                InventoryBalance.product_id,
                func.coalesce(func.sum(InventoryBalance.available_quantity), 0),
            )
            .join(
                Batch,
                and_(
                    Batch.tenant_id == InventoryBalance.tenant_id,
                    Batch.product_id == InventoryBalance.product_id,
                    Batch.id == InventoryBalance.batch_id,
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
                InventoryBalance.tenant_id == tenant_id,
                InventoryBalance.product_id.in_(product_ids),
                InventoryBalance.available_quantity > 0,
                StockLocation.status == LocationStatus.ACTIVE.value,
                Batch.status == BatchStatus.ACTIVE.value,
                Batch.expiry_date >= date.today(),
            )
            .group_by(InventoryBalance.product_id)
        )
        return {product_id: int(total) for product_id, total in rows.all()}

    async def list_orders(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        status: OrderStatus | None = None,
    ) -> OrderPageResult:
        self._validate_pagination(page, page_size)
        statement = (
            select(SalesOrder, Pharmacy)
            .join(
                Pharmacy,
                and_(
                    Pharmacy.tenant_id == SalesOrder.tenant_id,
                    Pharmacy.id == SalesOrder.pharmacy_id,
                ),
            )
            .where(SalesOrder.tenant_id == tenant_id)
        )
        if status is not None:
            statement = statement.where(SalesOrder.status == status.value)
        if search and (term := search.strip()):
            pattern = f"%{term}%"
            statement = statement.where(
                or_(
                    SalesOrder.order_number.ilike(pattern),
                    Pharmacy.customer_code.ilike(pattern),
                    Pharmacy.legal_name.ilike(pattern),
                )
            )
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        result = await self.session.execute(
            statement.order_by(SalesOrder.created_at.desc(), SalesOrder.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        records = [await self.get_order(tenant_id, row[0].id) for row in result.all()]
        return OrderPageResult(records, page, page_size, total)

    async def submit_order(self, tenant_id: UUID, order_id: UUID) -> OrderRecord:
        record = await self.get_order(tenant_id, order_id)
        if record.order.status != OrderStatus.DRAFT.value or not record.lines:
            raise OrdersConflict("Only non-empty draft orders can be submitted.")
        if await self._credit_hold_blocks(tenant_id, record.order.id, record.pharmacy.id):
            raise CustomerCreditHoldConflict
        record.order.status = OrderStatus.SUBMITTED.value
        record.order.submitted_at = utc_now()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.ORDER_SUBMITTED, order_id)
        await self._notify(
            tenant_id,
            "order.submitted",
            order_id,
            "New order submitted",
            "A pharmacy submitted a new order for review.",
            NotificationSeverity.INFO,
            "orders.read",
        )
        await self._notify_portal(
            tenant_id,
            record.pharmacy.id,
            "order_submitted",
            order_id,
            "Order submitted",
            "Your order was submitted for review.",
            NotificationSeverity.INFO,
        )
        return await self.get_order(tenant_id, order_id)

    async def confirm_order(self, tenant_id: UUID, order_id: UUID) -> OrderRecord:
        record = await self.get_order(tenant_id, order_id)
        if record.order.status != OrderStatus.SUBMITTED.value:
            raise OrdersConflict("Only submitted orders can be confirmed.")
        if await self._credit_hold_blocks(tenant_id, record.order.id, record.pharmacy.id):
            raise CustomerCreditHoldConflict
        record.order.status = OrderStatus.CONFIRMED.value
        record.order.confirmed_at = utc_now()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.ORDER_CONFIRMED, order_id)
        await self._raise_if_over_credit_limit(tenant_id, record)
        await self._notify(
            tenant_id,
            "order.confirmed",
            order_id,
            "Order confirmed",
            "A submitted pharmacy order was confirmed.",
            NotificationSeverity.SUCCESS,
            "orders.read",
        )
        await self._notify_portal(
            tenant_id,
            record.pharmacy.id,
            "order_confirmed",
            order_id,
            "Order confirmed",
            "Your order was confirmed by the distributor.",
            NotificationSeverity.SUCCESS,
        )
        return await self.get_order(tenant_id, order_id)

    async def _raise_if_over_credit_limit(self, tenant_id: UUID, record: OrderRecord) -> None:
        """Tell the comptable when a confirmed order takes a customer past their limit.

        It does not refuse the order. Whether going over the limit should
        stop the sale, and who may let it through, is the business's call;
        the credit hold already exists for when the answer is "stop".
        """
        limit = record.pharmacy.credit_limit
        if limit is None:
            return
        before = await customer_exposure(
            self.session, tenant_id, record.pharmacy.id, exclude_order_id=record.order.id
        )
        after = before + record.order.grand_total
        if after <= limit:
            return
        actions = ActionService(self.session, self.actor_user_id, notifications=self.notifications)
        name = record.pharmacy.trade_name or record.pharmacy.legal_name
        await actions.raise_action(
            tenant_id=tenant_id,
            trigger=ActionTrigger.CREDIT_LIMIT_EXCEEDED,
            dedupe_key=f"credit-limit:{record.order.id}",
            title=(
                f"{name} : la commande {record.order.order_number} porte l'encours à "
                f"{after} {record.order.currency_code}, au-delà du plafond de {limit}"
            ),
            description=(
                f"Encours avant la commande : {before}. Commande : {record.order.grand_total}. "
                f"La commande est confirmée; décider s'il faut la retenir ou bloquer le client."
            ),
            source_type="sales_order",
            source_id=record.order.id,
        )

    async def _credit_hold_blocks(self, tenant_id: UUID, order_id: UUID, pharmacy_id: UUID) -> bool:
        hold = await self.session.scalar(
            select(CustomerCreditHold.id).where(
                CustomerCreditHold.tenant_id == tenant_id,
                CustomerCreditHold.pharmacy_id == pharmacy_id,
                CustomerCreditHold.status == "active",
            )
        )
        override = await self.session.scalar(
            select(CreditOrderOverride.id).where(
                CreditOrderOverride.tenant_id == tenant_id, CreditOrderOverride.order_id == order_id
            )
        )
        return hold is not None and override is None

    async def allocate_order(self, tenant_id: UUID, order_id: UUID) -> OrderRecord:
        await self._lock_order(tenant_id, order_id)
        record = await self.get_order(tenant_id, order_id)
        if record.order.status != OrderStatus.CONFIRMED.value:
            raise OrdersConflict("Only confirmed orders can be allocated.")
        if record.order.allocation_status == AllocationStatus.ALLOCATED.value:
            return record
        today = datetime.now(UTC).date()
        allocations: list[tuple[SalesOrderLine, UUID, UUID, int]] = []
        for line_record in sorted(record.lines, key=lambda item: item.line.product_id.int):
            candidates = await self._locked_candidates(
                tenant_id, line_record.line.product_id, today
            )
            reserved = await self._active_reservations_by_balance(
                tenant_id, line_record.line.product_id
            )
            remaining = line_record.line.requested_quantity
            total_available = sum(
                max(balance.available_quantity - reserved.get((batch.id, location.id), 0), 0)
                for balance, batch, location in candidates
            )
            if total_available < remaining:
                raise InsufficientStock(line_record.line.requested_quantity, total_available)
            for balance, batch, location in candidates:
                available = max(
                    balance.available_quantity - reserved.get((batch.id, location.id), 0), 0
                )
                if available <= 0:
                    continue
                quantity = min(remaining, available)
                allocations.append((line_record.line, batch.id, location.id, quantity))
                remaining -= quantity
                if remaining == 0:
                    break
        for line, batch_id, location_id, quantity in allocations:
            self.session.add(
                InventoryReservation(
                    tenant_id=tenant_id,
                    order_id=order_id,
                    order_line_id=line.id,
                    product_id=line.product_id,
                    batch_id=batch_id,
                    location_id=location_id,
                    quantity=quantity,
                )
            )
        record.order.allocation_status = AllocationStatus.ALLOCATED.value
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.ORDER_ALLOCATED, order_id)
        return await self.get_order(tenant_id, order_id)

    async def cancel_order(self, tenant_id: UUID, order_id: UUID) -> OrderRecord:
        await self._lock_order(tenant_id, order_id)
        record = await self.get_order(tenant_id, order_id)
        if record.order.status == OrderStatus.CANCELLED.value:
            return record
        has_fulfillment = await self.session.scalar(
            select(Fulfillment.id).where(
                Fulfillment.tenant_id == tenant_id,
                Fulfillment.order_id == order_id,
                Fulfillment.status != "cancelled",
            )
        )
        has_issued_invoice = await self.session.scalar(
            select(Invoice.id).where(
                Invoice.tenant_id == tenant_id,
                Invoice.order_id == order_id,
                Invoice.status != InvoiceStatus.DRAFT.value,
            )
        )
        if has_fulfillment is not None or has_issued_invoice is not None:
            raise OrdersConflict(
                "Fulfilled or invoiced orders require a controlled reversal workflow."
            )
        await self.session.execute(
            update(InventoryReservation)
            .where(
                InventoryReservation.tenant_id == tenant_id,
                InventoryReservation.order_id == order_id,
                InventoryReservation.status == ReservationStatus.ACTIVE.value,
            )
            .values(status=ReservationStatus.RELEASED.value, released_at=utc_now())
        )
        record.order.status = OrderStatus.CANCELLED.value
        record.order.cancelled_at = utc_now()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.ORDER_CANCELLED, order_id)
        await self._notify(
            tenant_id,
            "order.cancelled",
            order_id,
            "Order cancelled",
            "A pharmacy order was cancelled.",
            NotificationSeverity.WARNING,
            "orders.read",
        )
        await self._notify_portal(
            tenant_id,
            record.pharmacy.id,
            "order_cancelled",
            order_id,
            "Order cancelled",
            "Your order was cancelled by the distributor.",
            NotificationSeverity.WARNING,
        )
        return await self.get_order(tenant_id, order_id)

    async def _notify(
        self,
        tenant_id: UUID,
        event_type: str,
        entity_id: UUID,
        title: str,
        message: str,
        severity: NotificationSeverity,
        permission: str,
    ) -> None:
        if self.notifications is None:
            return
        await self.notifications.emit(
            tenant_id=tenant_id,
            event_type=event_type,
            aggregate_type="sales_order",
            aggregate_id=entity_id,
            deduplication_key=f"{event_type}:{entity_id}",
            notification_type=event_type,
            title=title,
            message=message,
            severity=severity,
            required_permission=permission,
            entity_type="order",
            entity_id=entity_id,
        )

    async def _notify_portal(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        notification_type: str,
        entity_id: UUID,
        title: str,
        message: str,
        severity: NotificationSeverity,
    ) -> None:
        if self.notifications is None or not self.request_id:
            return
        await self.notifications.emit_portal_for_pharmacy(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            event_type=notification_type,
            aggregate_type="sales_order",
            aggregate_id=entity_id,
            notification_type=notification_type,
            title=title,
            message=message,
            severity=severity,
            entity_type="order",
            entity_id=entity_id,
        )

    async def credit_position(
        self, tenant_id: UUID, pharmacy_id: UUID
    ) -> tuple[Decimal | None, Decimal, bool]:
        """The limit, what is owed or committed, and whether a hold stands.

        For the person taking the order to see before confirming. Going over
        the limit is still only reported on confirmation, as before.
        """
        pharmacy = await self.session.scalar(
            select(Pharmacy).where(Pharmacy.tenant_id == tenant_id, Pharmacy.id == pharmacy_id)
        )
        if pharmacy is None:
            raise OrdersNotFound
        exposure = await customer_exposure(self.session, tenant_id, pharmacy_id)
        hold = await self.session.scalar(
            select(CustomerCreditHold.id).where(
                CustomerCreditHold.tenant_id == tenant_id,
                CustomerCreditHold.pharmacy_id == pharmacy_id,
                CustomerCreditHold.status == "active",
            )
        )
        return pharmacy.credit_limit, exposure, hold is not None

    async def get_product_availability(
        self, tenant_id: UUID, product_id: UUID
    ) -> AvailabilityResult:
        await self._active_product(tenant_id, product_id)
        physical_filters = (
            InventoryBalance.tenant_id == tenant_id,
            InventoryBalance.product_id == product_id,
            InventoryBalance.quantity > 0,
            StockLocation.status == LocationStatus.ACTIVE.value,
        )
        on_hand = int(
            await self.session.scalar(
                select(func.coalesce(func.sum(InventoryBalance.quantity), 0))
                .join(
                    Batch,
                    and_(
                        Batch.tenant_id == InventoryBalance.tenant_id,
                        Batch.product_id == InventoryBalance.product_id,
                        Batch.id == InventoryBalance.batch_id,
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
                    *physical_filters,
                )
            )
            or 0
        )
        quarantined = int(
            await self.session.scalar(
                select(
                    func.coalesce(
                        func.sum(InventoryBalance.quantity - InventoryBalance.available_quantity), 0
                    )
                )
                .join(
                    Batch,
                    and_(
                        Batch.tenant_id == InventoryBalance.tenant_id,
                        Batch.product_id == InventoryBalance.product_id,
                        Batch.id == InventoryBalance.batch_id,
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
                    *physical_filters,
                    Batch.quality_status.in_(
                        [
                            BatchQualityStatus.QUARANTINED.value,
                            BatchQualityStatus.UNDER_REVIEW.value,
                        ]
                    ),
                )
            )
            or 0
        )
        released_usable = int(
            await self.session.scalar(
                select(func.coalesce(func.sum(InventoryBalance.available_quantity), 0))
                .join(
                    Batch,
                    and_(
                        Batch.tenant_id == InventoryBalance.tenant_id,
                        Batch.product_id == InventoryBalance.product_id,
                        Batch.id == InventoryBalance.batch_id,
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
                    InventoryBalance.tenant_id == tenant_id,
                    InventoryBalance.product_id == product_id,
                    InventoryBalance.available_quantity > 0,
                    StockLocation.status == LocationStatus.ACTIVE.value,
                    Batch.status == BatchStatus.ACTIVE.value,
                    Batch.expiry_date >= date.today(),
                )
            )
            or 0
        )
        reserved = int(
            await self.session.scalar(
                select(func.coalesce(func.sum(InventoryReservation.quantity), 0)).where(
                    InventoryReservation.tenant_id == tenant_id,
                    InventoryReservation.product_id == product_id,
                    InventoryReservation.status == ReservationStatus.ACTIVE.value,
                )
            )
            or 0
        )
        return AvailabilityResult(
            product_id,
            on_hand,
            reserved,
            quarantined,
            released_usable,
            max(released_usable - reserved, 0),
        )

    async def _get_price(self, tenant_id: UUID, price_id: UUID) -> ProductPrice:
        price = await self.session.scalar(
            select(ProductPrice).where(
                ProductPrice.tenant_id == tenant_id, ProductPrice.id == price_id
            )
        )
        if price is None:
            raise OrdersNotFound
        return price

    async def _lock_order(self, tenant_id: UUID, order_id: UUID) -> SalesOrder:
        order = await self.session.scalar(
            select(SalesOrder)
            .where(SalesOrder.tenant_id == tenant_id, SalesOrder.id == order_id)
            .with_for_update()
        )
        if order is None:
            raise OrdersNotFound
        return order

    async def _active_product(self, tenant_id: UUID, product_id: UUID) -> Product:
        product = await self.session.scalar(
            select(Product).where(
                Product.tenant_id == tenant_id,
                Product.id == product_id,
                Product.status == ProductStatus.ACTIVE.value,
            )
        )
        if product is None:
            raise OrdersNotFound
        return product

    async def _active_products(
        self, tenant_id: UUID, product_ids: list[UUID]
    ) -> dict[UUID, Product]:
        result = await self.session.execute(
            select(Product).where(
                Product.tenant_id == tenant_id,
                Product.id.in_(product_ids),
                Product.status == ProductStatus.ACTIVE.value,
            )
        )
        return {product.id: product for product in result.scalars().all()}

    async def _active_pharmacy(self, tenant_id: UUID, pharmacy_id: UUID) -> Pharmacy:
        pharmacy = await self.session.scalar(
            select(Pharmacy).where(
                Pharmacy.tenant_id == tenant_id,
                Pharmacy.id == pharmacy_id,
                Pharmacy.status == PharmacyStatus.ACTIVE.value,
            )
        )
        if pharmacy is None:
            raise OrdersNotFound
        return pharmacy

    async def _prices_for_products(
        self,
        tenant_id: UUID,
        products: list[UUID] | list[Product],
        currency_code: str,
        on_date: date,
    ) -> dict[UUID, ProductPrice]:
        product_ids = [item if isinstance(item, UUID) else item.id for item in products]
        result = await self.session.execute(
            select(ProductPrice)
            .where(
                ProductPrice.tenant_id == tenant_id,
                ProductPrice.product_id.in_(product_ids),
                ProductPrice.currency_code == currency_code,
                ProductPrice.active.is_(True),
                ProductPrice.effective_from <= on_date,
                or_(ProductPrice.effective_to.is_(None), ProductPrice.effective_to >= on_date),
            )
            .order_by(ProductPrice.effective_from.desc(), ProductPrice.id.desc())
        )
        prices: dict[UUID, ProductPrice] = {}
        for price in result.scalars().all():
            prices.setdefault(price.product_id, price)
        return prices

    async def _ensure_price_range_available(
        self,
        tenant_id: UUID,
        product_id: UUID,
        currency_code: str,
        effective_from: date,
        effective_to: date | None,
        *,
        excluding: UUID | None = None,
    ) -> None:
        result = await self.session.execute(
            select(ProductPrice).where(
                ProductPrice.tenant_id == tenant_id,
                ProductPrice.product_id == product_id,
                ProductPrice.currency_code == currency_code,
                ProductPrice.active.is_(True),
                *([ProductPrice.id != excluding] if excluding else []),
            )
        )
        for existing in result.scalars().all():
            if existing.effective_to is not None and existing.effective_to < effective_from:
                continue
            if effective_to is not None and existing.effective_from > effective_to:
                continue
            raise OrdersConflict("The effective price range overlaps an existing active price.")

    async def _next_order_number(self, tenant_id: UUID) -> str:
        year = datetime.now(UTC).year
        statement = (
            insert(OrderNumberCounter)
            .values(tenant_id=tenant_id, counter_year=year, next_value=1)
            .on_conflict_do_update(
                index_elements=[OrderNumberCounter.tenant_id, OrderNumberCounter.counter_year],
                set_={"next_value": OrderNumberCounter.next_value + 1},
            )
            .returning(OrderNumberCounter.next_value)
        )
        result = await self.session.execute(statement)
        sequence = int(result.scalar_one())
        return f"ORD-{year}-{sequence:06d}"

    async def _locked_candidates(
        self, tenant_id: UUID, product_id: UUID, today: date
    ) -> list[tuple[InventoryBalance, Batch, StockLocation]]:
        result = await self.session.execute(
            select(InventoryBalance, Batch, StockLocation)
            .join(
                Batch,
                and_(
                    Batch.tenant_id == InventoryBalance.tenant_id,
                    Batch.product_id == InventoryBalance.product_id,
                    Batch.id == InventoryBalance.batch_id,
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
                InventoryBalance.tenant_id == tenant_id,
                InventoryBalance.product_id == product_id,
                InventoryBalance.available_quantity > 0,
                Batch.status == BatchStatus.ACTIVE.value,
                Batch.expiry_date >= today,
                StockLocation.status == LocationStatus.ACTIVE.value,
                StockLocation.location_type.not_in(
                    (LocationType.QUARANTINE.value, LocationType.RETURNS.value)
                ),
            )
            .order_by(
                Batch.expiry_date,
                Batch.received_date.nulls_last(),
                Batch.created_at,
                Batch.id,
            )
            .with_for_update()
        )
        return list(result.all())

    async def _active_reservations_by_balance(
        self, tenant_id: UUID, product_id: UUID
    ) -> dict[tuple[UUID, UUID], int]:
        result = await self.session.execute(
            select(
                InventoryReservation.batch_id,
                InventoryReservation.location_id,
                func.sum(InventoryReservation.quantity),
            )
            .where(
                InventoryReservation.tenant_id == tenant_id,
                InventoryReservation.product_id == product_id,
                InventoryReservation.status == ReservationStatus.ACTIVE.value,
            )
            .group_by(InventoryReservation.batch_id, InventoryReservation.location_id)
        )
        return {(row[0], row[1]): int(row[2]) for row in result.all()}

    async def _record(
        self, tenant_id: UUID, action_code: AuditActionCode, target_id: UUID
    ) -> AuditEvent | None:
        if self.actor_user_id is None or not self.request_id:
            return None
        return await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=action_code,
            target_type=action_code.value.split(".")[0],
            target_id=target_id,
            request_id=self.request_id,
        )

    @staticmethod
    def _validate_pagination(page: int, page_size: int) -> None:
        if page < 1 or page_size < 1 or page_size > PAGE_SIZE_MAX:
            raise ValueError("Invalid pagination parameters.")
