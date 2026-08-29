"""Institutional commercial use cases over shared order, stock, and finance records."""

from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.catalog.models import Manufacturer, Product, ProductStatus
from app.domains.fulfillment.models import Fulfillment, FulfillmentLine, FulfillmentStatus
from app.domains.institutional.authorization import InstitutionalContext
from app.domains.institutional.commercial import (
    CommercialAccountStatus,
    InstitutionalCommercialAccount,
    InstitutionalCustomerPrice,
    InstitutionalDeliveryDestination,
    InstitutionalOrderLink,
    InstitutionalPriceList,
    InstitutionalPriceListAssignment,
    InstitutionalPriceListItem,
    InstitutionalReceipt,
    InstitutionalReceiptStatus,
)
from app.domains.institutional.commercial_schemas import (
    CommercialAccountUpdate,
    CommercialFulfillRequest,
    CommercialPaymentCreate,
    CustomerPriceCreate,
    DeliveryDestinationCreate,
    InstitutionalReceiptCreate,
    PriceAssignmentCreate,
    PriceListCreate,
    PriceListItemCreate,
    ProcurementConvertRequest,
)
from app.domains.institutional.models import (
    InstitutionInventoryBalance,
    InstitutionInventoryBatch,
    InstitutionInventoryItem,
    InstitutionInventoryLocation,
    InstitutionInventoryMovement,
    InstitutionProcurementLine,
    InstitutionProcurementRequest,
)
from app.domains.inventory.models import (
    Batch,
    BatchQualityStatus,
    BatchStatus,
    InventoryBalance,
    MovementType,
    StockLocation,
    StockMovement,
    Warehouse,
    WarehouseStatus,
)
from app.domains.logistics.models import Delivery, DeliveryStatus
from app.domains.notifications.models import (
    Notification,
    NotificationAudience,
    NotificationSeverity,
)
from app.domains.notifications.service import NotificationService
from app.domains.orders.models import (
    AllocationStatus,
    InventoryReservation,
    OrderStatus,
    ProductPrice,
    ReservationStatus,
    SalesOrder,
    SalesOrderLine,
)
from app.domains.receivables.models import (
    CreditNote,
    CreditNoteStatus,
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    Payment,
    PaymentAllocation,
    PaymentStatus,
)
from app.domains.returns.models import CustomerReturn, ReturnLine
from app.domains.tenants.models import Tenant
from app.services.audit import AuditService


class InstitutionalCommercialNotFound(Exception):
    pass


class InstitutionalCommercialConflict(Exception):
    pass


class InstitutionalCommercialService:
    def __init__(
        self, session: AsyncSession, context: InstitutionalContext, request_id: str | None = None
    ) -> None:
        self.session = session
        self.context = context
        self.request_id = request_id
        self.audit = AuditService(session)

    def _require(self, capability: str) -> None:
        self.context.require(capability)

    async def account(self) -> InstitutionalCommercialAccount:
        account = await self.session.scalar(
            select(InstitutionalCommercialAccount).where(
                InstitutionalCommercialAccount.tenant_id == self.context.tenant_id,
                InstitutionalCommercialAccount.workspace_id == self.context.workspace.id,
            )
        )
        if account is None:
            raise InstitutionalCommercialNotFound
        return account

    async def account_read(self) -> InstitutionalCommercialAccount:
        if not {
            "institution.commercial.account.manage",
            "institution.commercial.finance.read",
        }.intersection(self.context.capabilities):
            self.context.require("institution.commercial.finance.read")
        return await self.account()

    async def upsert_account(self, data: CommercialAccountUpdate) -> InstitutionalCommercialAccount:
        self._require("institution.commercial.account.manage")
        account = await self.session.scalar(
            select(InstitutionalCommercialAccount)
            .where(
                InstitutionalCommercialAccount.tenant_id == self.context.tenant_id,
                InstitutionalCommercialAccount.workspace_id == self.context.workspace.id,
            )
            .with_for_update()
        )
        if account is None:
            account = InstitutionalCommercialAccount(
                tenant_id=self.context.tenant_id,
                workspace_id=self.context.workspace.id,
                account_code=data.account_code,
            )
            self.session.add(account)
        for field, value in data.model_dump().items():
            setattr(account, field, value)
        await self.session.flush()
        return account

    async def catalog(self, search: str | None = None) -> list[dict]:
        self._require("institution.commercial.catalog.read")
        await self.account()
        tenant = await self.session.get(Tenant, self.context.tenant_id)
        if tenant is None:
            raise InstitutionalCommercialNotFound
        statement = (
            select(Product, Manufacturer)
            .outerjoin(
                Manufacturer,
                and_(
                    Manufacturer.tenant_id == Product.tenant_id,
                    Manufacturer.id == Product.manufacturer_id,
                ),
            )
            .where(
                Product.tenant_id == self.context.tenant_id,
                Product.status == ProductStatus.ACTIVE.value,
                Product.category.in_(("medicine", "consumable", "medical_device")),
            )
            .order_by(Product.commercial_name)
        )
        if search and (term := search.strip()):
            pattern = f"%{term}%"
            statement = statement.where(
                or_(Product.commercial_name.ilike(pattern), Product.product_code.ilike(pattern))
            )
        rows = (await self.session.execute(statement)).all()
        result = []
        for product, manufacturer in rows:
            price = await self._price(product.id, tenant.default_currency_code)
            result.append(
                {
                    "product_id": product.id,
                    "product_code": product.product_code,
                    "name": product.commercial_name,
                    "manufacturer": manufacturer.name if manufacturer else None,
                    "category": product.category,
                    "dosage_form": product.dosage_form,
                    "availability": await self._available(product.id),
                    "customer_price": price[0] if price else None,
                    "currency_code": tenant.default_currency_code,
                    "price_source": price[1] if price else None,
                }
            )
        return result

    async def create_price_list(self, data: PriceListCreate) -> InstitutionalPriceList:
        self._require("institution.commercial.pricing.manage")
        row = InstitutionalPriceList(
            tenant_id=self.context.tenant_id,
            name=data.name,
            currency_code=data.currency_code.upper(),
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def add_price_list_item(
        self, price_list_id: UUID, data: PriceListItemCreate
    ) -> InstitutionalPriceListItem:
        self._require("institution.commercial.pricing.manage")
        price_list = await self.session.scalar(
            select(InstitutionalPriceList).where(
                InstitutionalPriceList.tenant_id == self.context.tenant_id,
                InstitutionalPriceList.id == price_list_id,
            )
        )
        product = await self.session.scalar(
            select(Product).where(
                Product.tenant_id == self.context.tenant_id,
                Product.id == data.product_id,
                Product.status == ProductStatus.ACTIVE.value,
            )
        )
        if price_list is None or product is None:
            raise InstitutionalCommercialNotFound
        if await self._has_price_overlap(
            InstitutionalPriceListItem,
            {
                "price_list_id": price_list.id,
                "product_id": data.product_id,
            },
            data.valid_from,
            data.valid_until,
        ):
            raise InstitutionalCommercialConflict("Price periods may not overlap.")
        row = InstitutionalPriceListItem(
            tenant_id=self.context.tenant_id, price_list_id=price_list.id, **data.model_dump()
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def assign_price_list(
        self, data: PriceAssignmentCreate
    ) -> InstitutionalPriceListAssignment:
        self._require("institution.commercial.pricing.manage")
        price_list = await self.session.scalar(
            select(InstitutionalPriceList).where(
                InstitutionalPriceList.tenant_id == self.context.tenant_id,
                InstitutionalPriceList.id == data.price_list_id,
                InstitutionalPriceList.active.is_(True),
            )
        )
        if price_list is None:
            raise InstitutionalCommercialNotFound
        if await self._has_price_overlap(
            InstitutionalPriceListAssignment,
            {},
            data.valid_from,
            data.valid_until,
        ):
            raise InstitutionalCommercialConflict("Price-list assignments may not overlap.")
        row = InstitutionalPriceListAssignment(
            tenant_id=self.context.tenant_id,
            workspace_id=self.context.workspace.id,
            **data.model_dump(),
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def add_customer_price(self, data: CustomerPriceCreate) -> InstitutionalCustomerPrice:
        self._require("institution.commercial.pricing.manage")
        product = await self.session.scalar(
            select(Product).where(
                Product.tenant_id == self.context.tenant_id,
                Product.id == data.product_id,
                Product.status == ProductStatus.ACTIVE.value,
            )
        )
        if product is None:
            raise InstitutionalCommercialNotFound
        values = data.model_dump()
        return await self._add_customer_price(values)

    async def _add_customer_price(self, values: dict) -> InstitutionalCustomerPrice:
        if await self._has_price_overlap(
            InstitutionalCustomerPrice,
            {"product_id": values["product_id"]},
            values["valid_from"],
            values.get("valid_until"),
        ):
            raise InstitutionalCommercialConflict("Customer price periods may not overlap.")
        row = InstitutionalCustomerPrice(
            tenant_id=self.context.tenant_id, workspace_id=self.context.workspace.id, **values
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def destinations(self) -> list[InstitutionalDeliveryDestination]:
        self._require("institution.commercial.orders.read")
        return list(
            (
                await self.session.scalars(
                    select(InstitutionalDeliveryDestination)
                    .where(
                        InstitutionalDeliveryDestination.tenant_id == self.context.tenant_id,
                        InstitutionalDeliveryDestination.workspace_id == self.context.workspace.id,
                        InstitutionalDeliveryDestination.active.is_(True),
                    )
                    .order_by(InstitutionalDeliveryDestination.name)
                )
            ).all()
        )

    async def create_destination(
        self, data: DeliveryDestinationCreate
    ) -> InstitutionalDeliveryDestination:
        self._require("institution.commercial.account.manage")
        row = InstitutionalDeliveryDestination(
            tenant_id=self.context.tenant_id,
            workspace_id=self.context.workspace.id,
            **data.model_dump(),
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def convert_procurement(
        self, request_id: UUID, data: ProcurementConvertRequest
    ) -> SalesOrder:
        self._require("institution.commercial.orders.submit")
        account = await self.account()
        if account.status != CommercialAccountStatus.ACTIVE.value:
            raise InstitutionalCommercialConflict("The commercial account is suspended.")
        if account.credit_hold:
            raise InstitutionalCommercialConflict("The commercial account is on credit hold.")
        request = await self.session.scalar(
            select(InstitutionProcurementRequest)
            .where(
                InstitutionProcurementRequest.tenant_id == self.context.tenant_id,
                InstitutionProcurementRequest.workspace_id == self.context.workspace.id,
                InstitutionProcurementRequest.id == request_id,
            )
            .with_for_update()
        )
        if request is None:
            raise InstitutionalCommercialNotFound
        existing = await self.session.scalar(
            select(InstitutionalOrderLink).where(
                InstitutionalOrderLink.tenant_id == self.context.tenant_id,
                InstitutionalOrderLink.procurement_request_id == request.id,
            )
        )
        if existing is not None:
            return await self._order(existing.order_id)
        if request.status != "approved":
            raise InstitutionalCommercialConflict(
                "Only approved procurement requests can become orders."
            )
        destination = None
        if data.delivery_destination_id is not None:
            destination = await self.session.scalar(
                select(InstitutionalDeliveryDestination).where(
                    InstitutionalDeliveryDestination.tenant_id == self.context.tenant_id,
                    InstitutionalDeliveryDestination.workspace_id == self.context.workspace.id,
                    InstitutionalDeliveryDestination.id == data.delivery_destination_id,
                    InstitutionalDeliveryDestination.active.is_(True),
                )
            )
            if destination is None:
                raise InstitutionalCommercialNotFound
        tenant = await self.session.get(Tenant, self.context.tenant_id)
        lines = list(
            (
                await self.session.scalars(
                    select(InstitutionProcurementLine).where(
                        InstitutionProcurementLine.tenant_id == self.context.tenant_id,
                        InstitutionProcurementLine.workspace_id == self.context.workspace.id,
                        InstitutionProcurementLine.request_id == request.id,
                    )
                )
            ).all()
        )
        order_lines: list[tuple[InstitutionProcurementLine, Product, Decimal]] = []
        for line in lines:
            item = (
                await self.session.scalar(
                    select(InstitutionInventoryItem).where(
                        InstitutionInventoryItem.tenant_id == self.context.tenant_id,
                        InstitutionInventoryItem.workspace_id == self.context.workspace.id,
                        InstitutionInventoryItem.id == line.item_id,
                    )
                )
                if line.item_id
                else None
            )
            if item is None or item.product_id is None:
                raise InstitutionalCommercialConflict(
                    "Every procurement line needs a mapped catalog product."
                )
            product = await self.session.scalar(
                select(Product).where(
                    Product.tenant_id == self.context.tenant_id,
                    Product.id == item.product_id,
                    Product.status == ProductStatus.ACTIVE.value,
                )
            )
            price = await self._price(product.id, tenant.default_currency_code) if product else None
            if product is None or price is None:
                raise InstitutionalCommercialConflict(
                    "A current customer price is required for every line."
                )
            if await self._available(product.id) < int(line.quantity):
                raise InstitutionalCommercialConflict(
                    "One or more requested lines are currently unavailable."
                )
            order_lines.append((line, product, price[0]))
        subtotal = sum(
            (price * line.quantity for line, _product, price in order_lines), Decimal("0")
        ).quantize(Decimal("0.01"))
        if (
            account.credit_limit is not None
            and await self._exposure() + subtotal > account.credit_limit
        ):
            raise InstitutionalCommercialConflict(
                "The order would exceed the configured credit limit."
            )
        order = SalesOrder(
            tenant_id=self.context.tenant_id,
            pharmacy_id=None,
            customer_workspace_id=self.context.workspace.id,
            order_number=await self._next_order_number(),
            status=OrderStatus.SUBMITTED.value,
            allocation_status=AllocationStatus.UNALLOCATED.value,
            currency_code=tenant.default_currency_code,
            subtotal=subtotal,
            grand_total=subtotal,
            created_by=self.context.user_id,
        )
        self.session.add(order)
        await self.session.flush()
        for line, product, price in order_lines:
            self.session.add(
                SalesOrderLine(
                    tenant_id=self.context.tenant_id,
                    order_id=order.id,
                    product_id=product.id,
                    requested_quantity=int(line.quantity),
                    unit_price=price,
                    line_subtotal=(price * line.quantity).quantize(Decimal("0.01")),
                )
            )
        self.session.add(
            InstitutionalOrderLink(
                tenant_id=self.context.tenant_id,
                workspace_id=self.context.workspace.id,
                procurement_request_id=request.id,
                order_id=order.id,
            )
        )
        request.status = "ordering"
        await self._event(
            "procurement.converted_to_order",
            order.id,
            f"institution:procurement:{request.id}",
        )
        await self.session.flush()
        return order

    async def confirm_order(self, order_id: UUID) -> SalesOrder:
        self._require("institution.commercial.orders.confirm")
        order = await self._order(order_id)
        if order.status != OrderStatus.SUBMITTED.value:
            raise InstitutionalCommercialConflict("Only submitted orders can be confirmed.")
        order.status = OrderStatus.CONFIRMED.value
        order.confirmed_at = utc_now()
        await self._event("order_confirmed", order.id, f"institution:order-confirmed:{order.id}")
        await self.session.flush()
        return order

    async def list_orders(self) -> list[SalesOrder]:
        self._require("institution.commercial.orders.read")
        return list(
            (
                await self.session.scalars(
                    select(SalesOrder)
                    .where(
                        SalesOrder.tenant_id == self.context.tenant_id,
                        SalesOrder.customer_workspace_id == self.context.workspace.id,
                    )
                    .order_by(SalesOrder.created_at.desc())
                )
            ).all()
        )

    async def order_read(self, order_id: UUID) -> dict:
        self._require("institution.commercial.orders.read")
        order = await self._order(order_id)
        lines = list(
            (
                await self.session.scalars(
                    select(SalesOrderLine)
                    .where(
                        SalesOrderLine.tenant_id == self.context.tenant_id,
                        SalesOrderLine.order_id == order.id,
                    )
                    .order_by(SalesOrderLine.id)
                )
            ).all()
        )
        products = {
            p.id: p
            for p in (
                await self.session.scalars(
                    select(Product).where(
                        Product.tenant_id == self.context.tenant_id,
                        Product.id.in_([line.product_id for line in lines]),
                    )
                )
            ).all()
        }
        link = await self.session.scalar(
            select(InstitutionalOrderLink).where(
                InstitutionalOrderLink.tenant_id == self.context.tenant_id,
                InstitutionalOrderLink.order_id == order.id,
            )
        )
        return {
            "id": order.id,
            "order_number": order.order_number,
            "status": order.status,
            "currency_code": order.currency_code,
            "subtotal": order.subtotal,
            "grand_total": order.grand_total,
            "source_procurement_request_id": link.procurement_request_id,
            "delivery_destination_id": (
                await self.session.scalar(
                    select(Delivery.delivery_destination_id)
                    .where(
                        Delivery.tenant_id == self.context.tenant_id,
                        Delivery.order_id == order.id,
                        Delivery.customer_workspace_id == self.context.workspace.id,
                    )
                    .order_by(Delivery.created_at.desc())
                )
            ),
            "lines": [
                {
                    "id": line.id,
                    "product_id": line.product_id,
                    "product_code": products[line.product_id].product_code,
                    "product_name": products[line.product_id].commercial_name,
                    "quantity": line.requested_quantity,
                    "unit_price": line.unit_price,
                    "line_total": line.line_subtotal,
                }
                for line in lines
            ],
            "created_at": order.created_at,
            "updated_at": order.updated_at,
        }

    async def cancel_order(self, order_id: UUID) -> SalesOrder:
        self._require("institution.commercial.orders.submit")
        order = await self._order(order_id)
        if order.status in (OrderStatus.CANCELLED.value,):
            return order
        if order.status not in (OrderStatus.SUBMITTED.value, OrderStatus.CONFIRMED.value):
            raise InstitutionalCommercialConflict(
                "Fulfilled or invoiced orders require a controlled reversal workflow."
            )
        await self.session.execute(
            select(InventoryReservation)
            .where(
                InventoryReservation.tenant_id == self.context.tenant_id,
                InventoryReservation.order_id == order.id,
                InventoryReservation.status == ReservationStatus.ACTIVE.value,
            )
            .with_for_update()
        )
        order.status = OrderStatus.CANCELLED.value
        await self.session.execute(
            InventoryReservation.__table__.update()
            .where(
                InventoryReservation.tenant_id == self.context.tenant_id,
                InventoryReservation.order_id == order.id,
                InventoryReservation.status == ReservationStatus.ACTIVE.value,
            )
            .values(status=ReservationStatus.RELEASED.value, released_at=utc_now())
        )
        await self.session.flush()
        return order

    async def fulfill(self, order_id: UUID, data: CommercialFulfillRequest) -> Fulfillment:
        self._require("institution.commercial.orders.fulfill")
        order = await self._order(order_id)
        if order.status not in (
            OrderStatus.SUBMITTED.value,
            OrderStatus.CONFIRMED.value,
            OrderStatus.PARTIALLY_FULFILLED.value,
        ):
            raise InstitutionalCommercialConflict("The order is not ready for fulfillment.")
        warehouse = await self.session.scalar(
            select(Warehouse).where(
                Warehouse.tenant_id == self.context.tenant_id,
                Warehouse.id == data.warehouse_id,
                Warehouse.status == WarehouseStatus.ACTIVE.value,
            )
        )
        if warehouse is None:
            raise InstitutionalCommercialNotFound
        order_lines = list(
            (
                await self.session.scalars(
                    select(SalesOrderLine).where(
                        SalesOrderLine.tenant_id == self.context.tenant_id,
                        SalesOrderLine.order_id == order.id,
                    )
                )
            ).all()
        )
        requested = (
            {item.order_line_id: item.quantity for item in data.lines}
            if data.lines
            else {line.id: line.requested_quantity for line in order_lines}
        )
        existing_rows = await self.session.execute(
            select(FulfillmentLine.order_line_id, func.sum(FulfillmentLine.quantity))
            .join(Fulfillment, Fulfillment.id == FulfillmentLine.fulfillment_id)
            .where(
                FulfillmentLine.tenant_id == self.context.tenant_id,
                Fulfillment.order_id == order.id,
                Fulfillment.status != FulfillmentStatus.CANCELLED.value,
            )
            .group_by(FulfillmentLine.order_line_id)
        )
        fulfilled = {line_id: int(total or 0) for line_id, total in existing_rows.all()}
        fulfillment = Fulfillment(
            tenant_id=self.context.tenant_id,
            order_id=order.id,
            warehouse_id=warehouse.id,
            status=FulfillmentStatus.PREPARED.value,
            created_by=self.context.user_id,
            prepared_by=self.context.user_id,
            prepared_at=utc_now(),
        )
        self.session.add(fulfillment)
        await self.session.flush()
        total_fulfilled = 0
        for line in order_lines:
            quantity = requested.get(line.id, 0)
            remaining = line.requested_quantity - fulfilled.get(line.id, 0)
            if quantity <= 0:
                continue
            if quantity > remaining:
                raise InstitutionalCommercialConflict(
                    "Fulfillment quantity exceeds the remaining order quantity."
                )
            allocations = await self._allocate(line.product_id, quantity, order.id, line.id)
            for reservation, batch, location in allocations:
                balance = await self.session.scalar(
                    select(InventoryBalance)
                    .where(
                        InventoryBalance.tenant_id == self.context.tenant_id,
                        InventoryBalance.product_id == line.product_id,
                        InventoryBalance.batch_id == batch.id,
                        InventoryBalance.location_id == location.id,
                    )
                    .with_for_update()
                )
                if balance is None or balance.quantity < reservation.quantity:
                    raise InstitutionalCommercialConflict(
                        "Physical stock no longer covers this reservation."
                    )
                balance.quantity -= reservation.quantity
                reservation.status = ReservationStatus.CONSUMED.value
                reservation.consumed_at = utc_now()
                self.session.add(
                    StockMovement(
                        id=uuid4(),
                        tenant_id=self.context.tenant_id,
                        product_id=line.product_id,
                        batch_id=batch.id,
                        source_location_id=location.id,
                        destination_location_id=None,
                        quantity=reservation.quantity,
                        movement_type=MovementType.ORDER_FULFILLMENT.value,
                        movement_group_id=fulfillment.id,
                        reference=order.order_number,
                        reason="Institutional commercial fulfillment",
                        actor_user_id=self.context.user_id,
                        occurred_at=utc_now(),
                    )
                )
                self.session.add(
                    FulfillmentLine(
                        tenant_id=self.context.tenant_id,
                        fulfillment_id=fulfillment.id,
                        reservation_id=reservation.id,
                        order_line_id=line.id,
                        product_id=line.product_id,
                        batch_id=batch.id,
                        location_id=location.id,
                        quantity=reservation.quantity,
                    )
                )
                total_fulfilled += reservation.quantity
        if total_fulfilled == 0:
            raise InstitutionalCommercialConflict(
                "At least one positive fulfillment line is required."
            )
        fulfilled_after = sum(fulfilled.values()) + total_fulfilled
        order.status = (
            OrderStatus.READY.value
            if fulfilled_after >= sum(line.requested_quantity for line in order_lines)
            else OrderStatus.PARTIALLY_FULFILLED.value
        )
        order.allocation_status = AllocationStatus.ALLOCATED.value
        await self._event(
            "order_fulfilled", order.id, f"institution:order-fulfilled:{fulfillment.id}"
        )
        await self.session.flush()
        return fulfillment

    async def create_delivery(self, order_id: UUID, destination_id: UUID | None) -> Delivery:
        self._require("institution.commercial.orders.fulfill")
        order = await self._order(order_id)
        fulfillment = await self.session.scalar(
            select(Fulfillment)
            .where(
                Fulfillment.tenant_id == self.context.tenant_id,
                Fulfillment.order_id == order.id,
                Fulfillment.status == FulfillmentStatus.PREPARED.value,
            )
            .order_by(Fulfillment.created_at.desc())
        )
        if fulfillment is None:
            raise InstitutionalCommercialNotFound
        destination = None
        if destination_id is not None:
            destination = await self.session.scalar(
                select(InstitutionalDeliveryDestination).where(
                    InstitutionalDeliveryDestination.tenant_id == self.context.tenant_id,
                    InstitutionalDeliveryDestination.workspace_id == self.context.workspace.id,
                    InstitutionalDeliveryDestination.id == destination_id,
                    InstitutionalDeliveryDestination.active.is_(True),
                )
            )
            if destination is None:
                raise InstitutionalCommercialNotFound
        delivery = Delivery(
            tenant_id=self.context.tenant_id,
            delivery_number=f"DEL-{date.today():%Y}-{str(uuid4()).replace('-', '')[:8].upper()}",
            fulfillment_id=fulfillment.id,
            order_id=order.id,
            pharmacy_id=None,
            customer_workspace_id=self.context.workspace.id,
            delivery_destination_id=destination.id if destination else None,
            created_by=self.context.user_id,
        )
        self.session.add(delivery)
        await self.session.flush()
        return delivery

    async def set_delivery_status(self, delivery_id: UUID, status: str) -> Delivery:
        self._require("institution.commercial.orders.fulfill")
        delivery = await self.session.scalar(
            select(Delivery)
            .where(
                Delivery.tenant_id == self.context.tenant_id,
                Delivery.customer_workspace_id == self.context.workspace.id,
                Delivery.id == delivery_id,
            )
            .with_for_update()
        )
        if delivery is None:
            raise InstitutionalCommercialNotFound
        if status not in {DeliveryStatus.DISPATCHED.value, DeliveryStatus.DELIVERED.value}:
            raise InstitutionalCommercialConflict(
                "Only dispatch and delivery transitions are supported here."
            )
        if delivery.status == status:
            return delivery
        if (
            status == DeliveryStatus.DELIVERED.value
            and delivery.status != DeliveryStatus.DISPATCHED.value
        ):
            raise InstitutionalCommercialConflict("A delivery must be dispatched before delivery.")
        delivery.status = status
        now = utc_now()
        if status == DeliveryStatus.DISPATCHED.value:
            delivery.dispatched_at = now
        else:
            delivery.delivered_at = now
        order = await self._order(delivery.order_id)
        requested_total = int(
            await self.session.scalar(
                select(func.coalesce(func.sum(SalesOrderLine.requested_quantity), 0)).where(
                    SalesOrderLine.tenant_id == self.context.tenant_id,
                    SalesOrderLine.order_id == order.id,
                )
            )
            or 0
        )
        fulfilled_total = int(
            await self.session.scalar(
                select(func.coalesce(func.sum(FulfillmentLine.quantity), 0))
                .join(Fulfillment, Fulfillment.id == FulfillmentLine.fulfillment_id)
                .where(
                    FulfillmentLine.tenant_id == self.context.tenant_id,
                    Fulfillment.order_id == order.id,
                    Fulfillment.status != FulfillmentStatus.CANCELLED.value,
                )
            )
            or 0
        )
        if status == DeliveryStatus.DISPATCHED.value:
            order.status = (
                OrderStatus.DISPATCHED.value
                if fulfilled_total >= requested_total
                else OrderStatus.PARTIALLY_FULFILLED.value
            )
        elif fulfilled_total >= requested_total:
            order.status = OrderStatus.DELIVERED.value
        await self._event(
            "order_delivered" if status == DeliveryStatus.DELIVERED.value else "order_dispatched",
            order.id,
            f"institution:delivery:{delivery.id}:{status}",
        )
        await self.session.flush()
        return delivery

    async def receive(self, data: InstitutionalReceiptCreate) -> InstitutionalReceipt:
        self._require("institution.inventory.manage")
        line = await self.session.scalar(
            select(FulfillmentLine)
            .join(Fulfillment, Fulfillment.id == FulfillmentLine.fulfillment_id)
            .join(SalesOrder, SalesOrder.id == Fulfillment.order_id)
            .join(Delivery, Delivery.fulfillment_id == Fulfillment.id)
            .where(
                FulfillmentLine.tenant_id == self.context.tenant_id,
                FulfillmentLine.id == data.fulfillment_line_id,
                SalesOrder.customer_workspace_id == self.context.workspace.id,
                Delivery.tenant_id == self.context.tenant_id,
                Delivery.customer_workspace_id == self.context.workspace.id,
                Delivery.status == DeliveryStatus.DELIVERED.value,
            )
            .with_for_update()
        )
        location = await self.session.scalar(
            select(InstitutionInventoryLocation).where(
                InstitutionInventoryLocation.tenant_id == self.context.tenant_id,
                InstitutionInventoryLocation.workspace_id == self.context.workspace.id,
                InstitutionInventoryLocation.id == data.inventory_location_id,
                InstitutionInventoryLocation.active.is_(True),
            )
        )
        if line is None or location is None:
            raise InstitutionalCommercialNotFound
        existing = await self.session.scalar(
            select(InstitutionalReceipt).where(
                InstitutionalReceipt.tenant_id == self.context.tenant_id,
                InstitutionalReceipt.workspace_id == self.context.workspace.id,
                InstitutionalReceipt.idempotency_key == data.idempotency_key,
            )
        )
        if existing is not None:
            if existing.fulfillment_line_id != line.id:
                raise InstitutionalCommercialConflict("Receipt idempotency key is already in use.")
            return existing
        if data.received_quantity > line.quantity or data.damaged_quantity > data.received_quantity:
            raise InstitutionalCommercialConflict(
                "Receipt quantities exceed the delivered quantity."
            )
        received_to_date = Decimal(
            await self.session.scalar(
                select(func.coalesce(func.sum(InstitutionalReceipt.received_quantity), 0)).where(
                    InstitutionalReceipt.tenant_id == self.context.tenant_id,
                    InstitutionalReceipt.workspace_id == self.context.workspace.id,
                    InstitutionalReceipt.fulfillment_line_id == line.id,
                )
            )
            or 0
        )
        if received_to_date + data.received_quantity > line.quantity:
            raise InstitutionalCommercialConflict(
                "Receipt quantity exceeds the remaining delivered quantity."
            )
        product = await self.session.scalar(
            select(Product).where(
                Product.tenant_id == self.context.tenant_id,
                Product.id == line.product_id,
            )
        )
        item = await self.session.scalar(
            select(InstitutionInventoryItem).where(
                InstitutionInventoryItem.tenant_id == self.context.tenant_id,
                InstitutionInventoryItem.workspace_id == self.context.workspace.id,
                InstitutionInventoryItem.product_id == line.product_id,
            )
        )
        if product is None:
            raise InstitutionalCommercialNotFound
        if item is None:
            item = InstitutionInventoryItem(
                tenant_id=self.context.tenant_id,
                workspace_id=self.context.workspace.id,
                code=product.product_code,
                name=product.commercial_name,
                category=product.category,
                product_id=product.id,
            )
            self.session.add(item)
            await self.session.flush()
        source_batch = await self.session.scalar(
            select(Batch).where(
                Batch.tenant_id == self.context.tenant_id,
                Batch.id == line.batch_id,
            )
        )
        if source_batch is None:
            raise InstitutionalCommercialNotFound
        batch = await self.session.scalar(
            select(InstitutionInventoryBatch).where(
                InstitutionInventoryBatch.tenant_id == self.context.tenant_id,
                InstitutionInventoryBatch.workspace_id == self.context.workspace.id,
                InstitutionInventoryBatch.item_id == item.id,
                InstitutionInventoryBatch.lot_number == source_batch.batch_number,
            )
        )
        if batch is None:
            batch = InstitutionInventoryBatch(
                tenant_id=self.context.tenant_id,
                workspace_id=self.context.workspace.id,
                item_id=item.id,
                lot_number=source_batch.batch_number,
                expiry_date=source_batch.expiry_date,
                received_date=date.today(),
                status="usable"
                if source_batch.quality_status == BatchQualityStatus.RELEASED.value
                and data.damaged_quantity == 0
                else "quarantine",
                source_reference=str(line.id),
            )
            self.session.add(batch)
            await self.session.flush()
        balance = await self.session.scalar(
            select(InstitutionInventoryBalance)
            .where(
                InstitutionInventoryBalance.tenant_id == self.context.tenant_id,
                InstitutionInventoryBalance.workspace_id == self.context.workspace.id,
                InstitutionInventoryBalance.location_id == data.inventory_location_id,
                InstitutionInventoryBalance.batch_id == batch.id,
            )
            .with_for_update()
        )
        if balance is None:
            balance = InstitutionInventoryBalance(
                tenant_id=self.context.tenant_id,
                workspace_id=self.context.workspace.id,
                location_id=data.inventory_location_id,
                batch_id=batch.id,
                quantity=0,
            )
            self.session.add(balance)
        usable = data.received_quantity - data.damaged_quantity
        balance.quantity += usable
        receipt = InstitutionalReceipt(
            tenant_id=self.context.tenant_id,
            workspace_id=self.context.workspace.id,
            fulfillment_line_id=line.id,
            inventory_location_id=data.inventory_location_id,
            expected_quantity=Decimal(line.quantity),
            received_quantity=data.received_quantity,
            damaged_quantity=data.damaged_quantity,
            idempotency_key=data.idempotency_key,
            status=InstitutionalReceiptStatus.DISCREPANCY.value
            if data.damaged_quantity or data.received_quantity != line.quantity
            else InstitutionalReceiptStatus.RECEIVED.value,
            note=data.note,
            received_by=self.context.user_id,
            received_at=utc_now(),
        )
        self.session.add(receipt)
        if usable > 0:
            self.session.add(
                InstitutionInventoryMovement(
                    tenant_id=self.context.tenant_id,
                    workspace_id=self.context.workspace.id,
                    item_id=item.id,
                    batch_id=batch.id,
                    to_location_id=data.inventory_location_id,
                    actor_portal_user_id=self.context.user_id,
                    movement_type="receipt",
                    quantity=usable,
                    reference=f"fulfillment:{line.id}",
                )
            )
        await self._event(
            "delivery_discrepancy"
            if receipt.status == InstitutionalReceiptStatus.DISCREPANCY.value
            else "receipt_available",
            receipt.id,
            f"institution:receipt:{data.idempotency_key}",
        )
        await self.session.flush()
        return receipt

    async def finance(self) -> dict:
        self._require("institution.commercial.finance.read")
        account = await self.account()
        rows = await self.session.execute(
            select(Invoice)
            .where(
                Invoice.tenant_id == self.context.tenant_id,
                Invoice.customer_workspace_id == self.context.workspace.id,
                Invoice.status.not_in((InvoiceStatus.DRAFT.value, InvoiceStatus.VOID.value)),
            )
            .order_by(Invoice.issue_date.desc(), Invoice.id.desc())
        )
        invoices = list(rows.scalars())
        result = []
        total_invoiced = Decimal("0")
        total_paid = Decimal("0")
        overdue = Decimal("0")
        for invoice in invoices:
            paid = Decimal(
                await self.session.scalar(
                    select(func.coalesce(func.sum(PaymentAllocation.amount), 0)).where(
                        PaymentAllocation.tenant_id == self.context.tenant_id,
                        PaymentAllocation.invoice_id == invoice.id,
                    )
                )
                or 0
            )
            credits = Decimal(
                await self.session.scalar(
                    select(func.coalesce(func.sum(CreditNote.total), 0)).where(
                        CreditNote.tenant_id == self.context.tenant_id,
                        CreditNote.invoice_id == invoice.id,
                        CreditNote.status == CreditNoteStatus.ISSUED.value,
                    )
                )
                or 0
            )
            outstanding = max(invoice.grand_total - paid - credits, Decimal("0"))
            total_invoiced += invoice.grand_total
            total_paid += paid
            if invoice.due_date < date.today() and outstanding > 0:
                overdue += outstanding
            result.append(
                {
                    "id": invoice.id,
                    "invoice_number": invoice.invoice_number,
                    "order_id": invoice.order_id,
                    "status": invoice.status,
                    "currency_code": invoice.currency_code,
                    "grand_total": invoice.grand_total,
                    "amount_paid": paid,
                    "outstanding": outstanding,
                    "due_date": invoice.due_date,
                }
            )
        credit_notes = list(
            (
                await self.session.scalars(
                    select(CreditNote).where(
                        CreditNote.tenant_id == self.context.tenant_id,
                        CreditNote.workspace_id == self.context.workspace.id,
                        CreditNote.status == CreditNoteStatus.ISSUED.value,
                    )
                )
            ).all()
        )
        return {
            "account": account,
            "invoices": result,
            "total_invoiced": total_invoiced,
            "total_paid": total_paid,
            "outstanding": max(
                total_invoiced
                - total_paid
                - sum((note.total for note in credit_notes), Decimal("0")),
                Decimal("0"),
            ),
            "overdue": overdue,
            "credit_notes": credit_notes,
        }

    async def analytics(self) -> dict:
        self._require("institution.commercial.finance.read")
        workspace_id = self.context.workspace.id
        order_scope = (
            SalesOrder.tenant_id == self.context.tenant_id,
            SalesOrder.customer_workspace_id == workspace_id,
        )
        procurement_spend = Decimal(
            await self.session.scalar(
                select(func.coalesce(func.sum(SalesOrder.grand_total), 0)).where(
                    *order_scope,
                    SalesOrder.status.not_in(
                        (OrderStatus.DRAFT.value, OrderStatus.CANCELLED.value)
                    ),
                )
            )
            or 0
        )
        orders_in_progress = int(
            await self.session.scalar(
                select(func.count(SalesOrder.id)).where(
                    *order_scope,
                    SalesOrder.status.in_(
                        (
                            OrderStatus.SUBMITTED.value,
                            OrderStatus.CONFIRMED.value,
                            OrderStatus.PARTIALLY_FULFILLED.value,
                            OrderStatus.READY.value,
                            OrderStatus.DISPATCHED.value,
                        )
                    ),
                )
            )
            or 0
        )
        deliveries = int(
            await self.session.scalar(
                select(func.count(Delivery.id))
                .join(SalesOrder, SalesOrder.id == Delivery.order_id)
                .where(
                    Delivery.tenant_id == self.context.tenant_id,
                    Delivery.customer_workspace_id == workspace_id,
                    SalesOrder.customer_workspace_id == workspace_id,
                )
            )
            or 0
        )
        receipts = int(
            await self.session.scalar(
                select(func.count(InstitutionalReceipt.id)).where(
                    InstitutionalReceipt.tenant_id == self.context.tenant_id,
                    InstitutionalReceipt.workspace_id == workspace_id,
                )
            )
            or 0
        )
        returns = int(
            await self.session.scalar(
                select(func.count(CustomerReturn.id)).where(
                    CustomerReturn.tenant_id == self.context.tenant_id,
                    CustomerReturn.customer_workspace_id == workspace_id,
                )
            )
            or 0
        )
        returned_quantity = int(
            await self.session.scalar(
                select(func.coalesce(func.sum(ReturnLine.quantity), 0))
                .join(CustomerReturn, CustomerReturn.id == ReturnLine.return_id)
                .where(
                    ReturnLine.tenant_id == self.context.tenant_id,
                    CustomerReturn.customer_workspace_id == workspace_id,
                )
            )
            or 0
        )
        discrepancies = int(
            await self.session.scalar(
                select(func.count(InstitutionalReceipt.id)).where(
                    InstitutionalReceipt.tenant_id == self.context.tenant_id,
                    InstitutionalReceipt.workspace_id == workspace_id,
                    InstitutionalReceipt.status == InstitutionalReceiptStatus.DISCREPANCY.value,
                )
            )
            or 0
        )
        finance = await self.finance()
        return {
            "workspace_id": workspace_id,
            "procurement_spend": procurement_spend,
            "orders_in_progress": orders_in_progress,
            "deliveries": deliveries,
            "receipts": receipts,
            "outstanding": finance["outstanding"],
            "returns": returns,
            "returned_quantity": returned_quantity,
            "discrepancies": discrepancies,
        }

    async def create_invoice(self, order_id: UUID) -> Invoice:
        self._require("institution.commercial.finance.manage")
        order = await self._order(order_id)
        if order.status not in (
            OrderStatus.READY.value,
            OrderStatus.DISPATCHED.value,
            OrderStatus.DELIVERED.value,
        ):
            raise InstitutionalCommercialConflict("Only fulfilled orders can be invoiced.")
        if await self.session.scalar(
            select(Invoice.id).where(
                Invoice.tenant_id == self.context.tenant_id,
                Invoice.order_id == order.id,
            )
        ):
            raise InstitutionalCommercialConflict("This order already has an invoice.")
        account = await self.account()
        from app.domains.receivables.service import ReceivablesService

        due_date = date.fromordinal(date.today().toordinal() + account.payment_terms_days)
        invoice = Invoice(
            id=uuid4(),
            tenant_id=self.context.tenant_id,
            invoice_number=await ReceivablesService(self.session)._next_number(
                self.context.tenant_id, "invoice", "INV"
            ),
            order_id=order.id,
            pharmacy_id=None,
            customer_workspace_id=self.context.workspace.id,
            pharmacy_code_snapshot=account.account_code,
            pharmacy_name_snapshot=self.context.workspace.display_name,
            pharmacy_address_snapshot=None,
            status=InvoiceStatus.DRAFT.value,
            currency_code=order.currency_code,
            subtotal=order.subtotal,
            grand_total=order.grand_total,
            due_date=due_date,
            created_by=self.context.user_id,
        )
        self.session.add(invoice)
        lines = list(
            (
                await self.session.scalars(
                    select(SalesOrderLine).where(
                        SalesOrderLine.tenant_id == self.context.tenant_id,
                        SalesOrderLine.order_id == order.id,
                    )
                )
            ).all()
        )
        products = {
            product.id: product
            for product in (
                await self.session.scalars(
                    select(Product).where(
                        Product.tenant_id == self.context.tenant_id,
                        Product.id.in_([line.product_id for line in lines]),
                    )
                )
            ).all()
        }
        for line in lines:
            product = products[line.product_id]
            self.session.add(
                InvoiceLine(
                    id=uuid4(),
                    tenant_id=self.context.tenant_id,
                    invoice_id=invoice.id,
                    product_id=product.id,
                    product_code_snapshot=product.product_code,
                    product_name_snapshot=product.commercial_name,
                    strength_snapshot=product.strength,
                    presentation_snapshot=product.presentation,
                    quantity=line.requested_quantity,
                    unit_price=line.unit_price,
                    line_total=line.line_subtotal,
                )
            )
        await self.session.flush()
        return invoice

    async def issue_invoice(self, invoice_id: UUID) -> Invoice:
        self._require("institution.commercial.finance.manage")
        invoice = await self.session.scalar(
            select(Invoice)
            .where(
                Invoice.tenant_id == self.context.tenant_id,
                Invoice.customer_workspace_id == self.context.workspace.id,
                Invoice.id == invoice_id,
            )
            .with_for_update()
        )
        if invoice is None:
            raise InstitutionalCommercialNotFound
        if invoice.status != InvoiceStatus.DRAFT.value:
            raise InstitutionalCommercialConflict("Only draft invoices can be issued.")
        invoice.status = InvoiceStatus.ISSUED.value
        invoice.issue_date = date.today()
        invoice.issued_at = utc_now()
        await self._event("invoice_issued", invoice.id, f"institution:invoice:{invoice.id}")
        await self.session.flush()
        return invoice

    async def record_payment(self, data: CommercialPaymentCreate) -> dict:
        self._require("institution.commercial.finance.manage")
        invoice = await self.session.scalar(
            select(Invoice)
            .where(
                Invoice.tenant_id == self.context.tenant_id,
                Invoice.customer_workspace_id == self.context.workspace.id,
                Invoice.id == data.invoice_id,
            )
            .with_for_update()
        )
        if invoice is None or invoice.status not in (
            InvoiceStatus.ISSUED.value,
            InvoiceStatus.PARTIALLY_PAID.value,
        ):
            raise InstitutionalCommercialNotFound
        paid = Decimal(
            await self.session.scalar(
                select(func.coalesce(func.sum(PaymentAllocation.amount), 0)).where(
                    PaymentAllocation.tenant_id == self.context.tenant_id,
                    PaymentAllocation.invoice_id == invoice.id,
                )
            )
            or 0
        )
        credits = Decimal(
            await self.session.scalar(
                select(func.coalesce(func.sum(CreditNote.total), 0)).where(
                    CreditNote.tenant_id == self.context.tenant_id,
                    CreditNote.invoice_id == invoice.id,
                    CreditNote.status == CreditNoteStatus.ISSUED.value,
                )
            )
            or 0
        )
        outstanding = max(invoice.grand_total - paid - credits, Decimal("0"))
        if data.amount > outstanding:
            raise InstitutionalCommercialConflict("Payment exceeds invoice outstanding balance.")
        from app.domains.receivables.service import ReceivablesService

        payment = Payment(
            id=uuid4(),
            tenant_id=self.context.tenant_id,
            payment_number=await ReceivablesService(self.session)._next_number(
                self.context.tenant_id, "payment", "PAY"
            ),
            pharmacy_id=None,
            customer_workspace_id=self.context.workspace.id,
            amount=data.amount,
            currency_code=invoice.currency_code,
            payment_method=data.payment_method,
            payment_date=data.payment_date,
            external_reference=data.external_reference,
            received_by=self.context.user_id,
            status=PaymentStatus.RECORDED.value,
        )
        self.session.add(payment)
        self.session.add(
            PaymentAllocation(
                id=uuid4(),
                tenant_id=self.context.tenant_id,
                payment_id=payment.id,
                invoice_id=invoice.id,
                amount=data.amount,
                created_by=self.context.user_id,
            )
        )
        new_outstanding = outstanding - data.amount
        invoice.status = (
            InvoiceStatus.PAID.value if new_outstanding == 0 else InvoiceStatus.PARTIALLY_PAID.value
        )
        await self._event("payment_recorded", payment.id, f"institution:payment:{payment.id}")
        await self.session.flush()
        return {
            "payment_id": payment.id,
            "invoice_id": invoice.id,
            "amount": data.amount,
            "outstanding": new_outstanding,
        }

    async def _price(self, product_id: UUID, currency_code: str) -> tuple[Decimal, str] | None:
        today = date.today()
        customer = await self.session.scalar(
            select(InstitutionalCustomerPrice)
            .where(
                InstitutionalCustomerPrice.tenant_id == self.context.tenant_id,
                InstitutionalCustomerPrice.workspace_id == self.context.workspace.id,
                InstitutionalCustomerPrice.product_id == product_id,
                InstitutionalCustomerPrice.valid_from <= today,
                or_(
                    InstitutionalCustomerPrice.valid_until.is_(None),
                    InstitutionalCustomerPrice.valid_until >= today,
                ),
            )
            .order_by(InstitutionalCustomerPrice.valid_from.desc())
            .limit(1)
        )
        if customer is not None:
            return customer.unit_price, "customer"
        assigned = await self.session.scalar(
            select(InstitutionalPriceListItem)
            .join(
                InstitutionalPriceListAssignment,
                and_(
                    InstitutionalPriceListAssignment.tenant_id
                    == InstitutionalPriceListItem.tenant_id,
                    InstitutionalPriceListAssignment.price_list_id
                    == InstitutionalPriceListItem.price_list_id,
                ),
            )
            .join(
                InstitutionalPriceList,
                and_(
                    InstitutionalPriceList.tenant_id == InstitutionalPriceListItem.tenant_id,
                    InstitutionalPriceList.id == InstitutionalPriceListItem.price_list_id,
                ),
            )
            .where(
                InstitutionalPriceListItem.tenant_id == self.context.tenant_id,
                InstitutionalPriceList.currency_code == currency_code,
                InstitutionalPriceListAssignment.workspace_id == self.context.workspace.id,
                InstitutionalPriceListItem.product_id == product_id,
                InstitutionalPriceListAssignment.valid_from <= today,
                or_(
                    InstitutionalPriceListAssignment.valid_until.is_(None),
                    InstitutionalPriceListAssignment.valid_until >= today,
                ),
                InstitutionalPriceListItem.valid_from <= today,
                or_(
                    InstitutionalPriceListItem.valid_until.is_(None),
                    InstitutionalPriceListItem.valid_until >= today,
                ),
            )
            .order_by(
                InstitutionalPriceListItem.valid_from.desc(),
                InstitutionalPriceListAssignment.valid_from.desc(),
            )
            .limit(1)
        )
        if assigned is not None:
            return assigned.unit_price, "price_list"
        standard = await self.session.scalar(
            select(ProductPrice)
            .where(
                ProductPrice.tenant_id == self.context.tenant_id,
                ProductPrice.product_id == product_id,
                ProductPrice.currency_code == currency_code,
                ProductPrice.effective_from <= today,
                or_(ProductPrice.effective_to.is_(None), ProductPrice.effective_to >= today),
                ProductPrice.active.is_(True),
            )
            .order_by(ProductPrice.effective_from.desc())
            .limit(1)
        )
        return (standard.unit_price, "standard") if standard else None

    async def _available(self, product_id: UUID) -> int:
        stock = int(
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
                .join(
                    StockLocation,
                    and_(
                        StockLocation.tenant_id == InventoryBalance.tenant_id,
                        StockLocation.id == InventoryBalance.location_id,
                    ),
                )
                .where(
                    InventoryBalance.tenant_id == self.context.tenant_id,
                    InventoryBalance.product_id == product_id,
                    Batch.status == BatchStatus.ACTIVE.value,
                    Batch.quality_status == BatchQualityStatus.RELEASED.value,
                    Batch.expiry_date >= date.today(),
                    StockLocation.status == "active",
                )
            )
            or 0
        )
        reserved = int(
            await self.session.scalar(
                select(func.coalesce(func.sum(InventoryReservation.quantity), 0)).where(
                    InventoryReservation.tenant_id == self.context.tenant_id,
                    InventoryReservation.product_id == product_id,
                    InventoryReservation.status == ReservationStatus.ACTIVE.value,
                )
            )
            or 0
        )
        return max(stock - reserved, 0)

    async def _has_price_overlap(
        self,
        model: type,
        scope: dict,
        valid_from: date,
        valid_until: date | None,
    ) -> bool:
        conditions = [model.tenant_id == self.context.tenant_id]
        if model in (InstitutionalPriceListAssignment, InstitutionalCustomerPrice):
            conditions.append(model.workspace_id == self.context.workspace.id)
        for field, value in scope.items():
            conditions.append(getattr(model, field) == value)
        conditions.extend(
            (
                model.valid_from <= (valid_until or date.max),
                or_(model.valid_until.is_(None), model.valid_until >= valid_from),
            )
        )
        return (await self.session.scalar(select(model.id).where(*conditions).limit(1))) is not None

    async def _allocate(
        self, product_id: UUID, quantity: int, order_id: UUID, order_line_id: UUID
    ) -> list[tuple[InventoryReservation, Batch, StockLocation]]:
        rows = await self.session.execute(
            select(InventoryBalance, Batch, StockLocation)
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
                InventoryBalance.tenant_id == self.context.tenant_id,
                InventoryBalance.product_id == product_id,
                Batch.status == BatchStatus.ACTIVE.value,
                Batch.quality_status == BatchQualityStatus.RELEASED.value,
                Batch.expiry_date >= date.today(),
                StockLocation.status == "active",
            )
            .order_by(Batch.expiry_date, Batch.id)
            .with_for_update()
        )
        result = []
        remaining = quantity
        for balance, batch, location in rows.all():
            reserved = int(
                await self.session.scalar(
                    select(func.coalesce(func.sum(InventoryReservation.quantity), 0)).where(
                        InventoryReservation.tenant_id == self.context.tenant_id,
                        InventoryReservation.batch_id == batch.id,
                        InventoryReservation.location_id == location.id,
                        InventoryReservation.status == ReservationStatus.ACTIVE.value,
                    )
                )
                or 0
            )
            available = max(int(balance.quantity) - reserved, 0)
            if available <= 0:
                continue
            take = min(remaining, available)
            reservation = InventoryReservation(
                tenant_id=self.context.tenant_id,
                order_id=order_id,
                order_line_id=order_line_id,
                product_id=product_id,
                batch_id=batch.id,
                location_id=location.id,
                quantity=take,
            )
            self.session.add(reservation)
            await self.session.flush()
            result.append((reservation, batch, location))
            remaining -= take
            if remaining == 0:
                return result
        raise InstitutionalCommercialConflict(
            "Insufficient released, non-expired distributor stock."
        )

    async def _order(self, order_id: UUID) -> SalesOrder:
        order = await self.session.scalar(
            select(SalesOrder).where(
                SalesOrder.tenant_id == self.context.tenant_id,
                SalesOrder.id == order_id,
                SalesOrder.customer_workspace_id == self.context.workspace.id,
            )
        )
        if order is None:
            raise InstitutionalCommercialNotFound
        return order

    async def _next_order_number(self) -> str:
        from app.domains.orders.service import OrderService

        return await OrderService(self.session)._next_order_number(self.context.tenant_id)

    async def _exposure(self) -> Decimal:
        invoice_rows = await self.session.scalars(
            select(Invoice).where(
                Invoice.tenant_id == self.context.tenant_id,
                Invoice.customer_workspace_id == self.context.workspace.id,
                Invoice.status.in_(
                    (InvoiceStatus.ISSUED.value, InvoiceStatus.PARTIALLY_PAID.value)
                ),
            )
        )
        invoices = Decimal("0")
        for invoice in invoice_rows.all():
            paid = Decimal(
                await self.session.scalar(
                    select(func.coalesce(func.sum(PaymentAllocation.amount), 0)).where(
                        PaymentAllocation.tenant_id == self.context.tenant_id,
                        PaymentAllocation.invoice_id == invoice.id,
                    )
                )
                or 0
            )
            credits = Decimal(
                await self.session.scalar(
                    select(func.coalesce(func.sum(CreditNote.total), 0)).where(
                        CreditNote.tenant_id == self.context.tenant_id,
                        CreditNote.invoice_id == invoice.id,
                        CreditNote.status == CreditNoteStatus.ISSUED.value,
                    )
                )
                or 0
            )
            invoices += max(invoice.grand_total - paid - credits, Decimal("0"))
        orders = Decimal(
            await self.session.scalar(
                select(func.coalesce(func.sum(SalesOrder.grand_total), 0)).where(
                    SalesOrder.tenant_id == self.context.tenant_id,
                    SalesOrder.customer_workspace_id == self.context.workspace.id,
                    SalesOrder.status.in_(
                        (
                            OrderStatus.CONFIRMED.value,
                            OrderStatus.PREPARING.value,
                            OrderStatus.PARTIALLY_FULFILLED.value,
                            OrderStatus.READY.value,
                            OrderStatus.DISPATCHED.value,
                            OrderStatus.DELIVERED.value,
                        )
                    ),
                    ~select(Invoice.id)
                    .where(
                        Invoice.tenant_id == self.context.tenant_id,
                        Invoice.order_id == SalesOrder.id,
                    )
                    .exists(),
                )
            )
            or 0
        )
        return invoices + orders

    async def _event(self, event_type: str, aggregate_id: UUID, key: str) -> None:
        finance_events = {"invoice_issued", "payment_recorded"}
        inventory_events = {"receipt_available"}
        labels = {
            "procurement.converted_to_order": (
                "Procurement converted",
                "An approved procurement request is now a commercial order.",
            ),
            "order_confirmed": ("Order confirmed", "Your institutional order was confirmed."),
            "order_fulfilled": (
                "Fulfillment updated",
                "Your institutional order fulfillment was updated.",
            ),
            "order_dispatched": ("Order dispatched", "Your institutional order was dispatched."),
            "order_delivered": (
                "Order delivered",
                "Your institutional order was marked delivered.",
            ),
            "invoice_issued": ("Invoice issued", "A new institutional invoice is available."),
            "payment_recorded": (
                "Payment recorded",
                "A payment was recorded against your invoice.",
            ),
            "receipt_available": (
                "Receipt available",
                "A delivery receipt is available for your review.",
            ),
        }
        audit_actions = {
            "procurement.converted_to_order": AuditActionCode.INSTITUTION_ORDER_SUBMITTED,
            "order_confirmed": AuditActionCode.INSTITUTION_ORDER_CONFIRMED,
            "order_dispatched": AuditActionCode.DELIVERY_DISPATCHED,
            "order_delivered": AuditActionCode.DELIVERY_DELIVERED,
            "receipt_available": AuditActionCode.INSTITUTION_DELIVERY_RECEIVED,
            "delivery_discrepancy": AuditActionCode.INSTITUTION_DELIVERY_DISCREPANCY_CREATED,
            "invoice_issued": AuditActionCode.INVOICE_ISSUED,
            "payment_recorded": AuditActionCode.PAYMENT_RECORDED,
        }
        action = audit_actions.get(event_type)
        if action is not None and self.request_id:
            await self.audit.record_event(
                tenant_id=self.context.tenant_id,
                actor_user_id=self.context.user_id,
                action_code=action,
                target_type="institution_order"
                if "order" in event_type
                else action.value.split(".")[0],
                target_id=aggregate_id,
                request_id=self.request_id,
            )
        if event_type == "delivery_discrepancy" and self.request_id:
            await NotificationService(self.session, self.context.user_id).emit(
                tenant_id=self.context.tenant_id,
                event_type=event_type,
                aggregate_type="institutional_receipt",
                aggregate_id=aggregate_id,
                deduplication_key=f"internal:delivery-discrepancy:{aggregate_id}",
                notification_type=event_type,
                title="Institutional delivery discrepancy",
                message="An institutional delivery receipt needs review.",
                severity=NotificationSeverity.WARNING,
                required_permission="commercial.orders.manage",
                entity_type="institutional_receipt",
                entity_id=aggregate_id,
            )
            return
        title, message = labels.get(
            event_type,
            ("Commercial update", "Your institutional commercial workspace was updated."),
        )
        await NotificationService(self.session, self.context.user_id).emit_portal_for_institution(
            tenant_id=self.context.tenant_id,
            workspace_id=self.context.workspace.id,
            event_type=event_type,
            aggregate_type="institutional_commercial",
            aggregate_id=aggregate_id,
            event_key=key,
            title=title,
            message=message,
            severity=NotificationSeverity.INFO,
            required_permission=(
                "institution.commercial.finance.read"
                if event_type in finance_events
                else "institution.inventory.read"
                if event_type in inventory_events
                else "institution.commercial.orders.read"
            ),
        )

    async def notifications(self, page: int = 1, page_size: int = 25) -> dict:
        self._require("institution.commercial.orders.read")
        if page < 1 or page_size < 1 or page_size > 100:
            raise InstitutionalCommercialConflict("Invalid notification pagination.")
        base = select(Notification).where(
            Notification.tenant_id == self.context.tenant_id,
            Notification.audience == NotificationAudience.PORTAL.value,
            Notification.institution_workspace_id == self.context.workspace.id,
            Notification.portal_user_id == self.context.user_id,
            Notification.required_permission.in_(self.context.capabilities),
        )
        total = int(
            await self.session.scalar(select(func.count()).select_from(base.subquery())) or 0
        )
        unread = int(
            await self.session.scalar(
                select(func.count(Notification.id)).where(
                    Notification.tenant_id == self.context.tenant_id,
                    Notification.audience == NotificationAudience.PORTAL.value,
                    Notification.institution_workspace_id == self.context.workspace.id,
                    Notification.portal_user_id == self.context.user_id,
                    Notification.required_permission.in_(self.context.capabilities),
                    Notification.read_at.is_(None),
                )
            )
            or 0
        )
        rows = await self.session.scalars(
            base.order_by(Notification.created_at.desc(), Notification.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return {
            "items": list(rows.all()),
            "page": page,
            "page_size": page_size,
            "total": total,
            "unread_count": unread,
        }

    async def mark_notification_read(self, notification_id: UUID) -> bool:
        self._require("institution.commercial.orders.read")
        result = await self.session.execute(
            update(Notification)
            .where(
                Notification.tenant_id == self.context.tenant_id,
                Notification.id == notification_id,
                Notification.audience == NotificationAudience.PORTAL.value,
                Notification.institution_workspace_id == self.context.workspace.id,
                Notification.portal_user_id == self.context.user_id,
                Notification.required_permission.in_(self.context.capabilities),
                Notification.read_at.is_(None),
            )
            .values(read_at=utc_now(), updated_at=utc_now())
        )
        return bool(result.rowcount)
