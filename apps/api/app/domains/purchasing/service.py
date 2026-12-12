"""Tenant-scoped purchase order and inbound receiving operations."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.audit.models import AuditEvent
from app.domains.catalog.models import (
    Product,
    ProductStatus,
    ProductSupplier,
    Supplier,
    SupplierStatus,
)
from app.domains.inventory.schemas import StockReceiptCreate
from app.domains.inventory.service import InventoryService
from app.domains.purchasing.models import (
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderStatus,
    PurchaseReceipt,
    PurchaseReceiptLine,
)
from app.domains.purchasing.schemas import (
    PurchaseDeliveryCreate,
    PurchaseOrderCreate,
    PurchaseOrderLineCreate,
    PurchaseOrderUpdate,
    PurchaseReceiptCreate,
)
from app.domains.tenants.models import Tenant
from app.services.audit import AuditService

PAGE_SIZE_MAX = 100
MONEY_ZERO = Decimal("0.00")


class PurchasingNotFound(Exception):
    """A purchasing resource is absent or outside the current tenant."""


class PurchasingConflict(Exception):
    """A purchasing operation conflicts with current state."""


class PurchaseOrderSelfApproval(PurchasingConflict):
    """The person who raised a purchase order tried to approve it."""


@dataclass(frozen=True, slots=True)
class PurchaseOrderLineRecord:
    line: PurchaseOrderLine
    product: Product
    received_quantity: int

    @property
    def remaining_quantity(self) -> int:
        return self.line.ordered_quantity - self.received_quantity


@dataclass(frozen=True, slots=True)
class PurchaseOrderRecord:
    order: PurchaseOrder
    supplier: Supplier
    lines: list[PurchaseOrderLineRecord]
    receipts: list[PurchaseReceipt]


@dataclass(frozen=True, slots=True)
class PurchaseReceiptRecord:
    receipt: PurchaseReceipt
    lines: list[PurchaseReceiptLine]


@dataclass(frozen=True, slots=True)
class PurchaseOrderPageResult:
    items: list[PurchaseOrderRecord]
    page: int
    page_size: int
    total: int


@dataclass(frozen=True, slots=True)
class PurchaseReceiptPageResult:
    items: list[PurchaseReceiptRecord]
    page: int
    page_size: int
    total: int


class PurchasingService:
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

    async def create_order(self, tenant_id: UUID, data: PurchaseOrderCreate) -> PurchaseOrderRecord:
        actor = self._require_actor("purchase order creation")
        tenant = await self._get_tenant(tenant_id)
        supplier = await self._get_supplier(tenant_id, data.supplier_id)
        if supplier.status != SupplierStatus.ACTIVE.value:
            raise PurchasingConflict("Purchase orders require an active supplier.")
        lines = await self._build_lines(tenant_id, supplier.id, data.lines)
        order = PurchaseOrder(
            id=uuid4(),
            tenant_id=tenant_id,
            po_number=await self._next_number(tenant_id, "purchase_order", "PO"),
            supplier_id=supplier.id,
            status=PurchaseOrderStatus.DRAFT.value,
            currency_code=tenant.default_currency_code,
            subtotal=sum((line.line_subtotal for line in lines), MONEY_ZERO),
            expected_delivery_date=data.expected_delivery_date,
            supplier_reference=data.supplier_reference,
            internal_note=data.internal_note,
            created_by=actor,
        )
        self.session.add(order)
        for line in lines:
            line.purchase_order_id = order.id
            self.session.add(line)
        try:
            await self.session.flush()
        except IntegrityError as exc:
            await self.session.rollback()
            raise PurchasingConflict("The purchase order could not be created.") from exc
        await self._record(tenant_id, AuditActionCode.PURCHASE_ORDER_CREATED, order.id)
        return await self.get_order(tenant_id, order.id)

    async def update_order(
        self, tenant_id: UUID, order_id: UUID, data: PurchaseOrderUpdate
    ) -> PurchaseOrderRecord:
        order = await self._lock_order(tenant_id, order_id)
        if order.status != PurchaseOrderStatus.DRAFT.value:
            raise PurchasingConflict("Only draft purchase orders can be edited.")
        values = data.model_dump(exclude_unset=True, exclude={"lines"})
        for field, value in values.items():
            setattr(order, field, value)
        if data.lines is not None:
            lines = await self._build_lines(tenant_id, order.supplier_id, data.lines)
            await self.session.execute(
                delete(PurchaseOrderLine).where(
                    PurchaseOrderLine.tenant_id == tenant_id,
                    PurchaseOrderLine.purchase_order_id == order.id,
                )
            )
            order.subtotal = sum((line.line_subtotal for line in lines), MONEY_ZERO)
            for line in lines:
                line.purchase_order_id = order.id
                self.session.add(line)
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.PURCHASE_ORDER_UPDATED, order.id)
        return await self.get_order(tenant_id, order.id)

    async def submit_order(self, tenant_id: UUID, order_id: UUID) -> PurchaseOrderRecord:
        order = await self._lock_order(tenant_id, order_id)
        if order.status != PurchaseOrderStatus.DRAFT.value:
            raise PurchasingConflict("Only draft purchase orders can be submitted.")
        if not await self.session.scalar(
            select(PurchaseOrderLine.id).where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.purchase_order_id == order.id,
            )
        ):
            raise PurchasingConflict("A purchase order must contain at least one line.")
        order.status = PurchaseOrderStatus.SUBMITTED.value
        order.submitted_at = utc_now()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.PURCHASE_ORDER_SUBMITTED, order.id)
        return await self.get_order(tenant_id, order.id)

    async def approve_order(self, tenant_id: UUID, order_id: UUID) -> PurchaseOrderRecord:
        actor = self._require_actor("purchase order approval")
        order = await self._lock_order(tenant_id, order_id)
        if order.status != PurchaseOrderStatus.SUBMITTED.value:
            raise PurchasingConflict("Only submitted purchase orders can be approved.")
        # Maker-checker, enforced here and not only by role templates: a
        # custom role, or one person holding two roles, must still not be
        # able to commit the company's money alone.
        if order.created_by == actor:
            raise PurchaseOrderSelfApproval(
                "The person who raised a purchase order cannot approve it."
            )
        order.status = PurchaseOrderStatus.APPROVED.value
        order.approved_by = actor
        order.approved_at = utc_now()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.PURCHASE_ORDER_APPROVED, order.id)
        return await self.get_order(tenant_id, order.id)

    async def cancel_order(self, tenant_id: UUID, order_id: UUID) -> PurchaseOrderRecord:
        order = await self._lock_order(tenant_id, order_id)
        if order.status in {
            PurchaseOrderStatus.PARTIALLY_RECEIVED.value,
            PurchaseOrderStatus.RECEIVED.value,
            PurchaseOrderStatus.CANCELLED.value,
        }:
            raise PurchasingConflict(
                "This purchase order cannot be cancelled in its current state."
            )
        if await self.session.scalar(
            select(PurchaseReceiptLine.id)
            .join(PurchaseReceipt, PurchaseReceipt.id == PurchaseReceiptLine.receipt_id)
            .where(
                PurchaseReceiptLine.tenant_id == tenant_id,
                PurchaseReceipt.purchase_order_id == order.id,
            )
        ):
            raise PurchasingConflict("A purchase order with receipts cannot be cancelled.")
        order.status = PurchaseOrderStatus.CANCELLED.value
        order.cancelled_at = utc_now()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.PURCHASE_ORDER_CANCELLED, order.id)
        return await self.get_order(tenant_id, order.id)

    async def receive_order(
        self, tenant_id: UUID, order_id: UUID, data: PurchaseReceiptCreate
    ) -> PurchaseReceiptRecord:
        actor = self._require_actor("purchase receipt")
        order = await self._lock_order(tenant_id, order_id)
        existing = await self.session.scalar(
            select(PurchaseReceipt).where(
                PurchaseReceipt.tenant_id == tenant_id,
                PurchaseReceipt.idempotency_key == data.idempotency_key,
            )
        )
        if existing is not None:
            if existing.purchase_order_id != order.id:
                raise PurchasingConflict("This receipt request key has already been used.")
            return await self.get_receipt(tenant_id, existing.id)
        if order.status not in {
            PurchaseOrderStatus.APPROVED.value,
            PurchaseOrderStatus.PARTIALLY_RECEIVED.value,
        }:
            raise PurchasingConflict("Only approved purchase orders can receive stock.")
        line = await self.session.scalar(
            select(PurchaseOrderLine)
            .where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.id == data.purchase_order_line_id,
                PurchaseOrderLine.purchase_order_id == order.id,
            )
            .with_for_update()
        )
        if line is None:
            raise PurchasingNotFound
        received = await self._received_for_line(tenant_id, line.id)
        remaining = line.ordered_quantity - received
        if data.quantity > remaining:
            raise PurchasingConflict(
                f"Receipt exceeds the remaining ordered quantity of {remaining}."
            )
        receipt = PurchaseReceipt(
            id=uuid4(),
            tenant_id=tenant_id,
            receipt_number=await self._next_number(tenant_id, "purchase_receipt", "RCV"),
            purchase_order_id=order.id,
            supplier_id=order.supplier_id,
            warehouse_id=data.warehouse_id,
            location_id=data.location_id,
            received_date=data.received_date or date.today(),
            supplier_document_reference=data.supplier_document_reference,
            idempotency_key=data.idempotency_key,
            received_by=actor,
        )
        self.session.add(receipt)
        await self.session.flush()
        inventory = InventoryService(self.session, actor_user_id=actor, request_id=self.request_id)
        inventory_result = await inventory.receive_stock(
            tenant_id,
            StockReceiptCreate(
                warehouse_id=data.warehouse_id,
                location_id=data.location_id,
                product_id=line.product_id,
                batch_id=data.batch_id,
                batch_number=data.batch_number,
                manufacture_date=data.manufacture_date,
                expiry_date=data.expiry_date,
                supplier_id=order.supplier_id,
                received_date=data.received_date,
                quantity=data.quantity,
                reference=order.po_number,
            ),
        )
        batch_id = inventory_result.movements[0].batch_id
        self.session.add(
            PurchaseReceiptLine(
                id=uuid4(),
                tenant_id=tenant_id,
                receipt_id=receipt.id,
                purchase_order_line_id=line.id,
                product_id=line.product_id,
                batch_id=batch_id,
                quantity=data.quantity,
            )
        )
        total_received = await self._received_for_order(tenant_id, order.id)
        ordered_total = await self.session.scalar(
            select(func.sum(PurchaseOrderLine.ordered_quantity)).where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.purchase_order_id == order.id,
            )
        )
        order.status = (
            PurchaseOrderStatus.RECEIVED.value
            if total_received == int(ordered_total or 0)
            else PurchaseOrderStatus.PARTIALLY_RECEIVED.value
        )
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.PURCHASE_RECEIPT_CREATED, receipt.id)
        return await self.get_receipt(tenant_id, receipt.id)

    async def receive_delivery(
        self, tenant_id: UUID, order_id: UUID, data: PurchaseDeliveryCreate
    ) -> PurchaseReceiptRecord:
        """Receive a whole delivery note in one receipt, or nothing at all.

        Every line becomes a lot in quarantine through the same inventory
        path as a single-line receipt. Any refusal raises before the caller
        commits, so a half-received delivery never reaches stock.
        """
        actor = self._require_actor("purchase receipt")
        order = await self._lock_order(tenant_id, order_id)
        existing = await self.session.scalar(
            select(PurchaseReceipt).where(
                PurchaseReceipt.tenant_id == tenant_id,
                PurchaseReceipt.idempotency_key == data.idempotency_key,
            )
        )
        if existing is not None:
            if existing.purchase_order_id != order.id:
                raise PurchasingConflict("This receipt request key has already been used.")
            return await self.get_receipt(tenant_id, existing.id)
        if order.status not in {
            PurchaseOrderStatus.APPROVED.value,
            PurchaseOrderStatus.PARTIALLY_RECEIVED.value,
        }:
            raise PurchasingConflict("Only approved purchase orders can receive stock.")

        # Lock in a stable order so two deliveries on one order cannot
        # deadlock each other.
        entries = sorted(data.lines, key=lambda item: str(item.purchase_order_line_id))
        order_lines: dict[UUID, PurchaseOrderLine] = {}
        for entry in entries:
            line = await self.session.scalar(
                select(PurchaseOrderLine)
                .where(
                    PurchaseOrderLine.tenant_id == tenant_id,
                    PurchaseOrderLine.id == entry.purchase_order_line_id,
                    PurchaseOrderLine.purchase_order_id == order.id,
                )
                .with_for_update()
            )
            if line is None:
                raise PurchasingNotFound
            remaining = line.ordered_quantity - await self._received_for_line(tenant_id, line.id)
            if entry.quantity > remaining:
                raise PurchasingConflict(
                    f"Receipt exceeds the remaining ordered quantity of {remaining}."
                )
            order_lines[line.id] = line

        receipt = PurchaseReceipt(
            id=uuid4(),
            tenant_id=tenant_id,
            receipt_number=await self._next_number(tenant_id, "purchase_receipt", "RCV"),
            purchase_order_id=order.id,
            supplier_id=order.supplier_id,
            warehouse_id=data.warehouse_id,
            location_id=data.location_id,
            received_date=data.received_date or date.today(),
            supplier_document_reference=data.supplier_document_reference,
            idempotency_key=data.idempotency_key,
            received_by=actor,
        )
        self.session.add(receipt)
        await self.session.flush()
        inventory = InventoryService(self.session, actor_user_id=actor, request_id=self.request_id)
        for entry in entries:
            line = order_lines[entry.purchase_order_line_id]
            result = await inventory.receive_stock(
                tenant_id,
                StockReceiptCreate(
                    warehouse_id=data.warehouse_id,
                    location_id=data.location_id,
                    product_id=line.product_id,
                    batch_number=entry.batch_number,
                    manufacture_date=entry.manufacture_date,
                    expiry_date=entry.expiry_date,
                    supplier_id=order.supplier_id,
                    received_date=data.received_date,
                    quantity=entry.quantity,
                    reference=order.po_number,
                ),
            )
            self.session.add(
                PurchaseReceiptLine(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    receipt_id=receipt.id,
                    purchase_order_line_id=line.id,
                    product_id=line.product_id,
                    batch_id=result.movements[0].batch_id,
                    quantity=entry.quantity,
                )
            )
        await self.session.flush()
        total_received = await self._received_for_order(tenant_id, order.id)
        ordered_total = await self.session.scalar(
            select(func.sum(PurchaseOrderLine.ordered_quantity)).where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.purchase_order_id == order.id,
            )
        )
        order.status = (
            PurchaseOrderStatus.RECEIVED.value
            if total_received == int(ordered_total or 0)
            else PurchaseOrderStatus.PARTIALLY_RECEIVED.value
        )
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.PURCHASE_RECEIPT_CREATED, receipt.id)
        return await self.get_receipt(tenant_id, receipt.id)

    async def get_order(self, tenant_id: UUID, order_id: UUID) -> PurchaseOrderRecord:
        row = await self.session.execute(
            self._order_statement(tenant_id).where(PurchaseOrder.id == order_id)
        )
        item = row.first()
        if item is None:
            raise PurchasingNotFound
        lines = await self._line_records(tenant_id, [order_id])
        receipts = list(
            (
                await self.session.scalars(
                    select(PurchaseReceipt)
                    .where(
                        PurchaseReceipt.tenant_id == tenant_id,
                        PurchaseReceipt.purchase_order_id == order_id,
                    )
                    .order_by(PurchaseReceipt.received_date, PurchaseReceipt.created_at)
                )
            ).all()
        )
        return PurchaseOrderRecord(item[0], item[1], lines.get(order_id, []), receipts)

    async def list_orders(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        status: PurchaseOrderStatus | None = None,
        statuses: tuple[PurchaseOrderStatus, ...] | None = None,
        supplier_id: UUID | None = None,
        search: str | None = None,
    ) -> PurchaseOrderPageResult:
        self._validate_pagination(page, page_size)
        statement = self._order_statement(tenant_id)
        if status is not None:
            statement = statement.where(PurchaseOrder.status == status.value)
        elif statuses:
            statement = statement.where(PurchaseOrder.status.in_([item.value for item in statuses]))
        if supplier_id is not None:
            statement = statement.where(PurchaseOrder.supplier_id == supplier_id)
        if search and (term := search.strip()):
            pattern = f"%{term}%"
            statement = statement.where(
                or_(
                    PurchaseOrder.po_number.ilike(pattern),
                    Supplier.legal_name.ilike(pattern),
                    Supplier.display_name.ilike(pattern),
                )
            )
        count = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        result = await self.session.execute(
            statement.order_by(PurchaseOrder.created_at.desc(), PurchaseOrder.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = result.all()
        line_map = await self._line_records(tenant_id, [row[0].id for row in rows])
        return PurchaseOrderPageResult(
            [
                PurchaseOrderRecord(order, supplier, line_map.get(order.id, []), [])
                for order, supplier in rows
            ],
            page,
            page_size,
            count,
        )

    async def get_receipt(self, tenant_id: UUID, receipt_id: UUID) -> PurchaseReceiptRecord:
        receipt = await self.session.scalar(
            select(PurchaseReceipt).where(
                PurchaseReceipt.tenant_id == tenant_id, PurchaseReceipt.id == receipt_id
            )
        )
        if receipt is None:
            raise PurchasingNotFound
        lines = list(
            (
                await self.session.scalars(
                    select(PurchaseReceiptLine)
                    .where(
                        PurchaseReceiptLine.tenant_id == tenant_id,
                        PurchaseReceiptLine.receipt_id == receipt.id,
                    )
                    .order_by(PurchaseReceiptLine.created_at, PurchaseReceiptLine.id)
                )
            ).all()
        )
        return PurchaseReceiptRecord(receipt, lines)

    async def list_receipts(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        purchase_order_id: UUID | None = None,
    ) -> PurchaseReceiptPageResult:
        self._validate_pagination(page, page_size)
        statement = select(PurchaseReceipt).where(PurchaseReceipt.tenant_id == tenant_id)
        if purchase_order_id is not None:
            statement = statement.where(PurchaseReceipt.purchase_order_id == purchase_order_id)
        count = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        result = await self.session.execute(
            statement.order_by(PurchaseReceipt.received_date.desc(), PurchaseReceipt.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        receipts = result.scalars().all()
        lines = {}
        if receipts:
            line_result = await self.session.execute(
                select(PurchaseReceiptLine).where(
                    PurchaseReceiptLine.tenant_id == tenant_id,
                    PurchaseReceiptLine.receipt_id.in_([receipt.id for receipt in receipts]),
                )
            )
            for line in line_result.scalars():
                lines.setdefault(line.receipt_id, []).append(line)
        return PurchaseReceiptPageResult(
            [PurchaseReceiptRecord(receipt, lines.get(receipt.id, [])) for receipt in receipts],
            page,
            page_size,
            count,
        )

    async def _build_lines(
        self, tenant_id: UUID, supplier_id: UUID, inputs: list[PurchaseOrderLineCreate]
    ) -> list[PurchaseOrderLine]:
        lines = []
        for item in inputs:
            product = await self._get_product(tenant_id, item.product_id)
            if product.status != ProductStatus.ACTIVE.value:
                raise PurchasingConflict("Purchase orders require active products.")
            linked = await self.session.scalar(
                select(ProductSupplier).where(
                    ProductSupplier.tenant_id == tenant_id,
                    ProductSupplier.product_id == item.product_id,
                    ProductSupplier.supplier_id == supplier_id,
                )
            )
            if linked is None:
                raise PurchasingConflict("Every product must be linked to the selected supplier.")
            lines.append(
                PurchaseOrderLine(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    purchase_order_id=uuid4(),
                    product_id=product.id,
                    supplier_id=supplier_id,
                    product_code_snapshot=product.product_code,
                    product_name_snapshot=product.commercial_name,
                    ordered_quantity=item.quantity,
                    unit_cost=item.unit_cost,
                    line_subtotal=item.unit_cost * item.quantity,
                )
            )
        return lines

    async def _line_records(
        self, tenant_id: UUID, order_ids: list[UUID]
    ) -> dict[UUID, list[PurchaseOrderLineRecord]]:
        if not order_ids:
            return {}
        received = (
            select(
                PurchaseReceiptLine.purchase_order_line_id,
                func.coalesce(func.sum(PurchaseReceiptLine.quantity), 0).label("received"),
            )
            .where(PurchaseReceiptLine.tenant_id == tenant_id)
            .group_by(PurchaseReceiptLine.purchase_order_line_id)
            .subquery()
        )
        result = await self.session.execute(
            select(PurchaseOrderLine, Product, func.coalesce(received.c.received, 0))
            .join(
                Product,
                and_(
                    Product.tenant_id == PurchaseOrderLine.tenant_id,
                    Product.id == PurchaseOrderLine.product_id,
                ),
            )
            .outerjoin(received, received.c.purchase_order_line_id == PurchaseOrderLine.id)
            .where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.purchase_order_id.in_(order_ids),
            )
            .order_by(PurchaseOrderLine.created_at, PurchaseOrderLine.id)
        )
        records: dict[UUID, list[PurchaseOrderLineRecord]] = {}
        for line, product, quantity in result.all():
            records.setdefault(line.purchase_order_id, []).append(
                PurchaseOrderLineRecord(line, product, int(quantity))
            )
        return records

    async def _received_for_line(self, tenant_id: UUID, line_id: UUID) -> int:
        return int(
            await self.session.scalar(
                select(func.coalesce(func.sum(PurchaseReceiptLine.quantity), 0)).where(
                    PurchaseReceiptLine.tenant_id == tenant_id,
                    PurchaseReceiptLine.purchase_order_line_id == line_id,
                )
            )
            or 0
        )

    async def _received_for_order(self, tenant_id: UUID, order_id: UUID) -> int:
        return int(
            await self.session.scalar(
                select(func.coalesce(func.sum(PurchaseReceiptLine.quantity), 0))
                .join(
                    PurchaseOrderLine,
                    PurchaseOrderLine.id == PurchaseReceiptLine.purchase_order_line_id,
                )
                .where(
                    PurchaseReceiptLine.tenant_id == tenant_id,
                    PurchaseOrderLine.tenant_id == tenant_id,
                    PurchaseOrderLine.purchase_order_id == order_id,
                )
            )
            or 0
        )

    def _order_statement(self, tenant_id: UUID):
        return (
            select(PurchaseOrder, Supplier)
            .join(
                Supplier,
                and_(
                    Supplier.tenant_id == PurchaseOrder.tenant_id,
                    Supplier.id == PurchaseOrder.supplier_id,
                ),
            )
            .where(PurchaseOrder.tenant_id == tenant_id)
        )

    async def _lock_order(self, tenant_id: UUID, order_id: UUID) -> PurchaseOrder:
        order = await self.session.scalar(
            select(PurchaseOrder)
            .where(PurchaseOrder.tenant_id == tenant_id, PurchaseOrder.id == order_id)
            .with_for_update()
        )
        if order is None:
            raise PurchasingNotFound
        return order

    async def _get_tenant(self, tenant_id: UUID) -> Tenant:
        tenant = await self.session.scalar(select(Tenant).where(Tenant.id == tenant_id))
        if tenant is None:
            raise PurchasingNotFound
        return tenant

    async def _get_supplier(self, tenant_id: UUID, supplier_id: UUID) -> Supplier:
        supplier = await self.session.scalar(
            select(Supplier).where(Supplier.tenant_id == tenant_id, Supplier.id == supplier_id)
        )
        if supplier is None:
            raise PurchasingNotFound
        return supplier

    async def _get_product(self, tenant_id: UUID, product_id: UUID) -> Product:
        product = await self.session.scalar(
            select(Product).where(Product.tenant_id == tenant_id, Product.id == product_id)
        )
        if product is None:
            raise PurchasingNotFound
        return product

    async def _next_number(self, tenant_id: UUID, document_type: str, prefix: str) -> str:
        from app.domains.receivables.models import DocumentNumberCounter

        year = datetime.now(UTC).year
        result = await self.session.execute(
            insert(DocumentNumberCounter)
            .values(
                tenant_id=tenant_id, counter_year=year, document_type=document_type, next_value=1
            )
            .on_conflict_do_update(
                index_elements=[
                    DocumentNumberCounter.tenant_id,
                    DocumentNumberCounter.counter_year,
                    DocumentNumberCounter.document_type,
                ],
                set_={"next_value": DocumentNumberCounter.next_value + 1},
            )
            .returning(DocumentNumberCounter.next_value)
        )
        return f"{prefix}-{year}-{int(result.scalar_one()):06d}"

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

    def _require_actor(self, action: str) -> UUID:
        if self.actor_user_id is None:
            raise PurchasingConflict(f"An authenticated actor is required for {action}.")
        return self.actor_user_id

    @staticmethod
    def _validate_pagination(page: int, page_size: int) -> None:
        if page < 1 or page_size < 1 or page_size > PAGE_SIZE_MAX:
            raise ValueError("Invalid pagination parameters.")
