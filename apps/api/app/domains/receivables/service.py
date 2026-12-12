"""Tenant-scoped invoice, payment, and receivables operations."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.audit.models import AuditEvent
from app.domains.catalog.models import Product
from app.domains.fulfillment.models import Fulfillment, FulfillmentStatus
from app.domains.notifications.models import NotificationSeverity
from app.domains.notifications.service import NotificationService
from app.domains.orders.models import OrderStatus, SalesOrder, SalesOrderLine
from app.domains.pharmacies.models import Pharmacy
from app.domains.receivables.billable import billable_for_order, line_total
from app.domains.receivables.models import (
    DocumentNumberCounter,
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    Payment,
    PaymentAllocation,
    PaymentStatus,
)
from app.domains.receivables.schemas import (
    InvoiceCreate,
    PaymentAllocationCreate,
    PaymentCreate,
)
from app.domains.tenants.models import Tenant
from app.services.audit import AuditService

PAGE_SIZE_MAX = 100
MONEY_ZERO = Decimal("0.00")
INVOICEABLE_FULFILLMENT_STATUSES = (
    FulfillmentStatus.PREPARED.value,
    FulfillmentStatus.DISPATCHED.value,
    FulfillmentStatus.DELIVERED.value,
)

#: Order states that may be invoiced. This used to be the single value
#: "confirmed", which was a proxy for "not a draft and not cancelled" and
#: worked only while nothing ever advanced an order past confirmation. Once
#: picking started moving the order along, `confirmed` and "has a
#: fulfilment" became mutually exclusive and invoicing could never run.
INVOICEABLE_ORDER_STATUSES = (
    OrderStatus.CONFIRMED.value,
    OrderStatus.PREPARING.value,
    OrderStatus.PARTIALLY_FULFILLED.value,
    OrderStatus.READY.value,
    OrderStatus.DISPATCHED.value,
    OrderStatus.DELIVERED.value,
)


class ReceivablesNotFound(Exception):
    """A financial resource is absent or outside the current tenant."""


class ReceivablesConflict(Exception):
    """A financial operation conflicts with current state."""


class InvoiceBuyerIdsMissing(ReceivablesConflict):
    """The pharmacy's NIF or RC is missing, so the invoice cannot be issued."""

    def __init__(self, missing: list[str]) -> None:
        self.missing = missing
        super().__init__(f"Add the pharmacy's {' and '.join(missing)} before issuing this invoice.")


@dataclass(frozen=True, slots=True)
class InvoiceRecord:
    invoice: Invoice
    order: SalesOrder
    pharmacy: Pharmacy
    lines: list[InvoiceLine]
    allocations: list[tuple[PaymentAllocation, Payment]]
    amount_paid: Decimal

    @property
    def outstanding(self) -> Decimal:
        return self.invoice.grand_total - self.amount_paid


@dataclass(frozen=True, slots=True)
class PaymentRecord:
    payment: Payment
    pharmacy: Pharmacy
    allocations: list[tuple[PaymentAllocation, Invoice]]
    amount_allocated: Decimal

    @property
    def amount_unallocated(self) -> Decimal:
        return self.payment.amount - self.amount_allocated


@dataclass(frozen=True, slots=True)
class InvoicePageResult:
    items: list[InvoiceRecord]
    page: int
    page_size: int
    total: int


@dataclass(frozen=True, slots=True)
class PaymentPageResult:
    items: list[PaymentRecord]
    page: int
    page_size: int
    total: int


@dataclass(frozen=True, slots=True)
class CustomerBalanceResult:
    pharmacy_id: UUID
    pharmacy_code: str
    pharmacy_name: str
    currency_code: str
    total_invoiced: Decimal
    total_paid: Decimal
    outstanding: Decimal
    overdue: Decimal
    open_invoice_count: int


@dataclass(frozen=True, slots=True)
class CustomerBalancePageResult:
    items: list[CustomerBalanceResult]
    page: int
    page_size: int
    total: int


@dataclass(frozen=True, slots=True)
class ReceivablesSummaryResult:
    currency_code: str
    total_invoiced: Decimal
    total_paid: Decimal
    outstanding: Decimal
    overdue: Decimal
    customers_with_balance: int
    overdue_invoice_count: int


class ReceivablesService:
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

    async def create_invoice(
        self, tenant_id: UUID, order_id: UUID, data: InvoiceCreate
    ) -> InvoiceRecord:
        actor = self._require_actor("invoice creation")
        order = await self.session.scalar(
            select(SalesOrder)
            .where(SalesOrder.tenant_id == tenant_id, SalesOrder.id == order_id)
            .with_for_update()
        )
        if order is None:
            raise ReceivablesNotFound
        if order.status not in INVOICEABLE_ORDER_STATUSES:
            raise ReceivablesConflict(
                "Only a confirmed order that has been picked can be invoiced."
            )
        fulfillment_exists = await self.session.scalar(
            select(Fulfillment.id).where(
                Fulfillment.tenant_id == tenant_id,
                Fulfillment.order_id == order.id,
                Fulfillment.status.in_(INVOICEABLE_FULFILLMENT_STATUSES),
            )
        )
        if fulfillment_exists is None:
            raise ReceivablesConflict("Only fulfilled orders can be invoiced.")
        tenant = await self.session.scalar(select(Tenant).where(Tenant.id == tenant_id))
        if tenant is None:
            raise ReceivablesNotFound
        if order.currency_code != tenant.default_currency_code:
            raise ReceivablesConflict(
                "Invoice currency must match the tenant currency until "
                "foreign exchange accounting is supported."
            )
        if await self.session.scalar(
            select(Invoice).where(Invoice.tenant_id == tenant_id, Invoice.order_id == order.id)
        ):
            raise ReceivablesConflict("This order already has an invoice.")
        pharmacy = await self.session.scalar(
            select(Pharmacy).where(
                Pharmacy.tenant_id == tenant_id, Pharmacy.id == order.pharmacy_id
            )
        )
        if pharmacy is None:
            raise ReceivablesNotFound
        payment_term_days = (
            pharmacy.payment_term_days
            if pharmacy.payment_term_days is not None
            else tenant.default_payment_term_days
        )
        lines_result = await self.session.execute(
            select(SalesOrderLine, Product)
            .join(
                Product,
                and_(
                    Product.tenant_id == SalesOrderLine.tenant_id,
                    Product.id == SalesOrderLine.product_id,
                ),
            )
            .where(SalesOrderLine.tenant_id == tenant_id, SalesOrderLine.order_id == order.id)
            .order_by(SalesOrderLine.id)
        )
        order_lines = lines_result.all()
        if not order_lines:
            raise ReceivablesConflict("The order has no lines to invoice.")

        # Bill what went on the van, capped by what was counted at the door.
        # Copying the ordered quantities billed for goods the pharmacy never
        # received, which is the dispute proof of delivery exists to prevent
        # arriving anyway, with the invoice.
        billable = await billable_for_order(self.session, tenant_id, order.id)
        if not billable.lines:
            raise ReceivablesConflict("Nothing on this order has been picked yet.")
        priced = [
            (line, product, billable.quantity_for(product.id))
            for line, product in order_lines
            if billable.quantity_for(product.id) > 0
        ]
        subtotal = sum(
            (line_total(row[0].unit_price, row[2]) for row in priced),
            MONEY_ZERO,
        )

        invoice = Invoice(
            id=uuid4(),
            tenant_id=tenant_id,
            invoice_number=await self._next_number(tenant_id, "invoice", "INV"),
            order_id=order.id,
            pharmacy_id=pharmacy.id,
            pharmacy_code_snapshot=pharmacy.customer_code,
            pharmacy_name_snapshot=pharmacy.trade_name or pharmacy.legal_name,
            pharmacy_address_snapshot=pharmacy.postal_address,
            pharmacy_register_number_snapshot=pharmacy.register_number,
            pharmacy_tax_id_snapshot=pharmacy.tax_id,
            pharmacy_statistical_id_snapshot=pharmacy.statistical_id,
            pharmacy_taxation_article_snapshot=pharmacy.taxation_article,
            status=InvoiceStatus.DRAFT.value,
            currency_code=order.currency_code,
            subtotal=subtotal,
            grand_total=subtotal,
            due_date=data.due_date
            or date.today().fromordinal(date.today().toordinal() + payment_term_days),
            payment_term_days_snapshot=payment_term_days,
            created_by=actor,
        )
        self.session.add(invoice)
        for line, product, quantity in priced:
            self.session.add(
                InvoiceLine(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    invoice_id=invoice.id,
                    product_id=product.id,
                    product_code_snapshot=product.product_code,
                    product_name_snapshot=product.commercial_name,
                    strength_snapshot=product.strength,
                    presentation_snapshot=product.presentation,
                    quantity=quantity,
                    unit_price=line.unit_price,
                    line_total=line_total(line.unit_price, quantity),
                )
            )
        try:
            await self.session.flush()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ReceivablesConflict("This order already has an invoice.") from exc
        await self._record(tenant_id, AuditActionCode.INVOICE_CREATED, invoice.id)
        return await self.get_invoice(tenant_id, invoice.id)

    async def issue_invoice(self, tenant_id: UUID, invoice_id: UUID) -> InvoiceRecord:
        self._require_actor("invoice issuance")
        invoice = await self._lock_invoice(tenant_id, invoice_id)
        if invoice.status != InvoiceStatus.DRAFT.value:
            raise ReceivablesConflict("Only draft invoices can be issued.")
        pharmacy = await self.session.scalar(
            select(Pharmacy).where(
                Pharmacy.tenant_id == tenant_id, Pharmacy.id == invoice.pharmacy_id
            )
        )
        tenant = await self.session.scalar(select(Tenant).where(Tenant.id == tenant_id))
        if pharmacy is None or tenant is None:
            raise ReceivablesNotFound
        # The buyer's identifiers are taken again at issue, so a NIF or RC
        # typed in after the draft was made reaches the invoice. An invoice
        # without them is a billing default under law 04-02 article 33, so
        # issuing one is refused rather than printed with a blank.
        invoice.pharmacy_register_number_snapshot = pharmacy.register_number
        invoice.pharmacy_tax_id_snapshot = pharmacy.tax_id
        invoice.pharmacy_statistical_id_snapshot = pharmacy.statistical_id
        invoice.pharmacy_taxation_article_snapshot = pharmacy.taxation_article
        missing = [
            label
            for label, value in (("NIF", pharmacy.tax_id), ("RC", pharmacy.register_number))
            if not value
        ]
        if missing:
            raise InvoiceBuyerIdsMissing(missing)
        payment_term_days = (
            pharmacy.payment_term_days
            if pharmacy.payment_term_days is not None
            else tenant.default_payment_term_days
        )
        invoice.status = InvoiceStatus.ISSUED.value
        invoice.issue_date = date.today()
        invoice.payment_term_days_snapshot = payment_term_days
        invoice.due_date = invoice.issue_date.fromordinal(
            invoice.issue_date.toordinal() + payment_term_days
        )
        invoice.issued_at = utc_now()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.INVOICE_ISSUED, invoice.id)
        await self._notify(
            tenant_id,
            "finance.invoice_issued",
            invoice.id,
            "Invoice issued",
            "An invoice is now issued and included in receivables.",
            NotificationSeverity.INFO,
            "invoices.read",
        )
        await self._notify_portal(
            tenant_id,
            invoice.pharmacy_id,
            "invoice_issued",
            invoice.id,
            "Invoice issued",
            "A new invoice is available in your pharmacy account.",
            NotificationSeverity.INFO,
        )
        return await self.get_invoice(tenant_id, invoice.id)

    async def void_invoice(self, tenant_id: UUID, invoice_id: UUID) -> InvoiceRecord:
        self._require_actor("invoice voiding")
        invoice = await self._lock_invoice(tenant_id, invoice_id)
        if invoice.status in {InvoiceStatus.PAID.value, InvoiceStatus.VOID.value}:
            raise ReceivablesConflict("This invoice cannot be voided in its current state.")
        allocated = await self._allocated_for_invoice(tenant_id, invoice.id)
        if allocated != MONEY_ZERO:
            raise ReceivablesConflict("An invoice with payments cannot be voided.")
        invoice.status = InvoiceStatus.VOID.value
        invoice.voided_at = utc_now()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.INVOICE_VOIDED, invoice.id)
        return await self.get_invoice(tenant_id, invoice.id)

    async def create_payment(self, tenant_id: UUID, data: PaymentCreate) -> PaymentRecord:
        actor = self._require_actor("payment recording")
        tenant = await self.session.scalar(select(Tenant).where(Tenant.id == tenant_id))
        if tenant is None:
            raise ReceivablesNotFound
        if data.currency_code != tenant.default_currency_code:
            raise ReceivablesConflict(
                "Payment currency must match the tenant currency until "
                "foreign exchange accounting is supported."
            )
        pharmacy = await self.session.scalar(
            select(Pharmacy).where(Pharmacy.tenant_id == tenant_id, Pharmacy.id == data.pharmacy_id)
        )
        if pharmacy is None:
            raise ReceivablesNotFound
        payment = Payment(
            id=uuid4(),
            tenant_id=tenant_id,
            payment_number=await self._next_number(tenant_id, "payment", "PAY"),
            pharmacy_id=pharmacy.id,
            amount=data.amount,
            currency_code=data.currency_code,
            payment_method=data.payment_method.value,
            payment_date=data.payment_date,
            external_reference=data.external_reference,
            note=data.note,
            received_by=actor,
            status=PaymentStatus.RECORDED.value,
        )
        self.session.add(payment)
        try:
            await self.session.flush()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ReceivablesConflict("The payment could not be recorded.") from exc
        await self._record(tenant_id, AuditActionCode.PAYMENT_RECORDED, payment.id)
        await self._notify(
            tenant_id,
            "finance.payment_received",
            payment.id,
            "Payment received",
            "A customer payment was recorded.",
            NotificationSeverity.SUCCESS,
            "payments.read",
        )
        # One order of locking for every payment, so two payments touching
        # the same invoices cannot wait on each other.
        for allocation in sorted(data.allocations, key=lambda item: str(item.invoice_id)):
            await self.allocate_payment(tenant_id, payment.id, allocation)
        return await self.get_payment(tenant_id, payment.id)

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
            aggregate_type="finance",
            aggregate_id=entity_id,
            deduplication_key=f"{event_type}:{entity_id}",
            notification_type=event_type,
            title=title,
            message=message,
            severity=severity,
            required_permission=permission,
            entity_type="finance",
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
            aggregate_type="finance",
            aggregate_id=entity_id,
            notification_type=notification_type,
            title=title,
            message=message,
            severity=severity,
            entity_type="invoice",
            entity_id=entity_id,
        )

    async def allocate_payment(
        self, tenant_id: UUID, payment_id: UUID, data: PaymentAllocationCreate
    ) -> PaymentRecord:
        actor = self._require_actor("payment allocation")
        invoice = await self._lock_invoice(tenant_id, data.invoice_id)
        payment = await self.session.scalar(
            select(Payment)
            .where(Payment.tenant_id == tenant_id, Payment.id == payment_id)
            .with_for_update()
        )
        if payment is None:
            raise ReceivablesNotFound
        if payment.status != PaymentStatus.RECORDED.value:
            raise ReceivablesConflict("Only recorded payments can be allocated.")
        if invoice.status not in {
            InvoiceStatus.ISSUED.value,
            InvoiceStatus.PARTIALLY_PAID.value,
        }:
            raise ReceivablesConflict("Only issued invoices can receive payments.")
        if payment.pharmacy_id != invoice.pharmacy_id:
            raise ReceivablesConflict("The payment customer must match the invoice customer.")
        if payment.currency_code != invoice.currency_code:
            raise ReceivablesConflict("Payment and invoice currencies must match.")
        allocated_payment = await self._allocated_for_payment(tenant_id, payment.id)
        allocated_invoice = await self._allocated_for_invoice(tenant_id, invoice.id)
        if allocated_payment + data.amount > payment.amount:
            raise ReceivablesConflict("The allocation exceeds the payment amount.")
        if allocated_invoice + data.amount > invoice.grand_total:
            raise ReceivablesConflict("The allocation exceeds the invoice outstanding amount.")
        allocation = PaymentAllocation(
            id=uuid4(),
            tenant_id=tenant_id,
            payment_id=payment.id,
            invoice_id=invoice.id,
            amount=data.amount,
            created_by=actor,
        )
        self.session.add(allocation)
        new_invoice_total = allocated_invoice + data.amount
        invoice.status = (
            InvoiceStatus.PAID.value
            if new_invoice_total == invoice.grand_total
            else InvoiceStatus.PARTIALLY_PAID.value
        )
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.PAYMENT_ALLOCATED, allocation.id)
        await self._notify_portal(
            tenant_id,
            invoice.pharmacy_id,
            "payment_recorded",
            invoice.id,
            "Payment recorded",
            "A payment was recorded against your invoice.",
            NotificationSeverity.SUCCESS,
        )
        return await self.get_payment(tenant_id, payment.id)

    async def get_invoice(self, tenant_id: UUID, invoice_id: UUID) -> InvoiceRecord:
        invoice, order, pharmacy, amount_paid = await self._invoice_row(tenant_id, invoice_id)
        lines_result = await self.session.execute(
            select(InvoiceLine)
            .where(InvoiceLine.tenant_id == tenant_id, InvoiceLine.invoice_id == invoice_id)
            .order_by(InvoiceLine.id)
        )
        allocations_result = await self.session.execute(
            select(PaymentAllocation, Payment)
            .join(
                Payment,
                and_(
                    Payment.tenant_id == PaymentAllocation.tenant_id,
                    Payment.id == PaymentAllocation.payment_id,
                ),
            )
            .where(
                PaymentAllocation.tenant_id == tenant_id, PaymentAllocation.invoice_id == invoice_id
            )
            .order_by(PaymentAllocation.created_at, PaymentAllocation.id)
        )
        return InvoiceRecord(
            invoice,
            order,
            pharmacy,
            list(lines_result.scalars()),
            allocations_result.all(),
            amount_paid,
        )

    async def list_invoices(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        status: InvoiceStatus | None = None,
        pharmacy_id: UUID | None = None,
        order_id: UUID | None = None,
        search: str | None = None,
        overdue: bool | None = None,
    ) -> InvoicePageResult:
        self._validate_pagination(page, page_size)
        statement = self._invoice_statement(tenant_id)
        if status is not None:
            statement = statement.where(Invoice.status == status.value)
        if pharmacy_id is not None:
            statement = statement.where(Invoice.pharmacy_id == pharmacy_id)
        # One invoice per order, by unique constraint, so this answers
        # "has this order been invoiced, and which one is it".
        if order_id is not None:
            statement = statement.where(Invoice.order_id == order_id)
        if search and (term := search.strip()):
            pattern = f"%{term}%"
            statement = statement.where(
                or_(
                    Invoice.invoice_number.ilike(pattern),
                    SalesOrder.order_number.ilike(pattern),
                    Invoice.pharmacy_code_snapshot.ilike(pattern),
                    Invoice.pharmacy_name_snapshot.ilike(pattern),
                )
            )
        allocation_sum = self._allocation_sum_subquery("invoice_id", tenant_id)
        paid = func.coalesce(allocation_sum.c.amount_allocated, MONEY_ZERO)
        outstanding = Invoice.grand_total - paid
        if overdue is True:
            statement = statement.where(Invoice.due_date < date.today(), outstanding > 0)
        elif overdue is False:
            statement = statement.where(~(Invoice.due_date < date.today()), outstanding > 0)
        count_statement = statement.with_only_columns(func.count()).order_by(None)
        # The count statement already counts; wrapping it counted one row.
        total = int(await self.session.scalar(count_statement) or 0)
        result = await self.session.execute(
            statement.order_by(Invoice.created_at.desc(), Invoice.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return InvoicePageResult(
            [InvoiceRecord(row[0], row[1], row[2], [], [], row[3]) for row in result.all()],
            page,
            page_size,
            total,
        )

    async def get_payment(self, tenant_id: UUID, payment_id: UUID) -> PaymentRecord:
        row = await self.session.execute(
            select(Payment, Pharmacy)
            .join(
                Pharmacy,
                and_(Pharmacy.tenant_id == Payment.tenant_id, Pharmacy.id == Payment.pharmacy_id),
            )
            .where(Payment.tenant_id == tenant_id, Payment.id == payment_id)
        )
        item = row.first()
        if item is None:
            raise ReceivablesNotFound
        allocations_result = await self.session.execute(
            select(PaymentAllocation, Invoice)
            .join(
                Invoice,
                and_(
                    Invoice.tenant_id == PaymentAllocation.tenant_id,
                    Invoice.id == PaymentAllocation.invoice_id,
                ),
            )
            .where(
                PaymentAllocation.tenant_id == tenant_id, PaymentAllocation.payment_id == payment_id
            )
            .order_by(PaymentAllocation.created_at, PaymentAllocation.id)
        )
        allocation_rows = allocations_result.all()
        amount_allocated = sum(
            (allocation.amount for allocation, _invoice in allocation_rows), MONEY_ZERO
        )
        return PaymentRecord(item[0], item[1], allocation_rows, amount_allocated)

    async def list_payments(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        pharmacy_id: UUID | None = None,
    ) -> PaymentPageResult:
        self._validate_pagination(page, page_size)
        allocation_sum = self._allocation_sum_subquery("payment_id", tenant_id)
        statement = (
            select(Payment, Pharmacy, func.coalesce(allocation_sum.c.amount_allocated, MONEY_ZERO))
            .join(
                Pharmacy,
                and_(Pharmacy.tenant_id == Payment.tenant_id, Pharmacy.id == Payment.pharmacy_id),
            )
            .outerjoin(allocation_sum, allocation_sum.c.payment_id == Payment.id)
            .where(Payment.tenant_id == tenant_id)
        )
        if pharmacy_id is not None:
            statement = statement.where(Payment.pharmacy_id == pharmacy_id)
        count_statement = statement.with_only_columns(func.count()).order_by(None)
        # The count statement already counts; wrapping it counted one row.
        total = int(await self.session.scalar(count_statement) or 0)
        result = await self.session.execute(
            statement.order_by(Payment.payment_date.desc(), Payment.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return PaymentPageResult(
            [PaymentRecord(row[0], row[1], [], row[2]) for row in result.all()],
            page,
            page_size,
            total,
        )

    async def receivables_summary(self, tenant_id: UUID) -> ReceivablesSummaryResult:
        allocation_sum = self._allocation_sum_subquery("invoice_id", tenant_id)
        paid = func.coalesce(allocation_sum.c.amount_allocated, MONEY_ZERO)
        outstanding = Invoice.grand_total - paid
        result = await self.session.execute(
            select(
                func.coalesce(func.sum(Invoice.grand_total), MONEY_ZERO),
                func.coalesce(func.sum(paid), MONEY_ZERO),
                func.coalesce(func.sum(outstanding), MONEY_ZERO),
                func.coalesce(
                    func.sum(
                        case(
                            (and_(Invoice.due_date < date.today(), outstanding > 0), outstanding),
                            else_=MONEY_ZERO,
                        )
                    ),
                    MONEY_ZERO,
                ),
                func.count(func.distinct(case((outstanding > 0, Invoice.pharmacy_id), else_=None))),
                func.sum(
                    case((and_(Invoice.due_date < date.today(), outstanding > 0), 1), else_=0)
                ),
            )
            .select_from(Invoice)
            .outerjoin(allocation_sum, allocation_sum.c.invoice_id == Invoice.id)
            .where(
                Invoice.tenant_id == tenant_id,
                Invoice.status.not_in([InvoiceStatus.DRAFT.value, InvoiceStatus.VOID.value]),
            )
        )
        row = result.one()
        currency_code = await self.session.scalar(
            select(Tenant.default_currency_code).where(Tenant.id == tenant_id)
        )
        return ReceivablesSummaryResult(
            currency_code or "",
            row[0],
            row[1],
            row[2],
            row[3],
            int(row[4] or 0),
            int(row[5] or 0),
        )

    async def list_customer_balances(
        self, tenant_id: UUID, *, page: int, page_size: int
    ) -> CustomerBalancePageResult:
        self._validate_pagination(page, page_size)
        allocation_sum = self._allocation_sum_subquery("invoice_id", tenant_id)
        paid = func.coalesce(allocation_sum.c.amount_allocated, MONEY_ZERO)
        outstanding = Invoice.grand_total - paid
        base = (
            select(
                Invoice.pharmacy_id,
                Invoice.pharmacy_code_snapshot,
                Invoice.pharmacy_name_snapshot,
                Invoice.currency_code,
                func.sum(Invoice.grand_total).label("total_invoiced"),
                func.sum(paid).label("total_paid"),
                func.sum(outstanding).label("outstanding"),
                func.sum(
                    case(
                        (and_(Invoice.due_date < date.today(), outstanding > 0), outstanding),
                        else_=MONEY_ZERO,
                    )
                ).label("overdue"),
                func.sum(case((outstanding > 0, 1), else_=0)).label("open_invoice_count"),
            )
            .select_from(Invoice)
            .outerjoin(allocation_sum, allocation_sum.c.invoice_id == Invoice.id)
            .where(
                Invoice.tenant_id == tenant_id,
                Invoice.status.not_in([InvoiceStatus.DRAFT.value, InvoiceStatus.VOID.value]),
            )
            .group_by(
                Invoice.pharmacy_id,
                Invoice.pharmacy_code_snapshot,
                Invoice.pharmacy_name_snapshot,
                Invoice.currency_code,
            )
            .having(func.sum(outstanding) > 0)
        )
        total = int(
            await self.session.scalar(
                select(func.count()).select_from(base.order_by(None).subquery())
            )
            or 0
        )
        result = await self.session.execute(
            base.order_by(func.sum(outstanding).desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return CustomerBalancePageResult(
            [CustomerBalanceResult(*row) for row in result.all()], page, page_size, total
        )

    async def customer_balance(
        self, tenant_id: UUID, pharmacy_id: UUID
    ) -> ReceivablesSummaryResult:
        summary = await self.receivables_summary_for_pharmacy(tenant_id, pharmacy_id)
        return summary

    async def receivables_summary_for_pharmacy(
        self, tenant_id: UUID, pharmacy_id: UUID
    ) -> ReceivablesSummaryResult:
        allocation_sum = self._allocation_sum_subquery("invoice_id", tenant_id)
        paid = func.coalesce(allocation_sum.c.amount_allocated, MONEY_ZERO)
        outstanding = Invoice.grand_total - paid
        result = await self.session.execute(
            select(
                func.coalesce(func.sum(Invoice.grand_total), MONEY_ZERO),
                func.coalesce(func.sum(paid), MONEY_ZERO),
                func.coalesce(func.sum(outstanding), MONEY_ZERO),
                func.coalesce(
                    func.sum(
                        case(
                            (and_(Invoice.due_date < date.today(), outstanding > 0), outstanding),
                            else_=MONEY_ZERO,
                        )
                    ),
                    MONEY_ZERO,
                ),
                func.count(func.distinct(case((outstanding > 0, Invoice.pharmacy_id), else_=None))),
                func.sum(
                    case((and_(Invoice.due_date < date.today(), outstanding > 0), 1), else_=0)
                ),
            )
            .select_from(Invoice)
            .outerjoin(allocation_sum, allocation_sum.c.invoice_id == Invoice.id)
            .where(
                Invoice.tenant_id == tenant_id,
                Invoice.pharmacy_id == pharmacy_id,
                Invoice.status.not_in([InvoiceStatus.DRAFT.value, InvoiceStatus.VOID.value]),
            )
        )
        row = result.one()
        currency_code = await self.session.scalar(
            select(Tenant.default_currency_code).where(Tenant.id == tenant_id)
        )
        return ReceivablesSummaryResult(
            currency_code or "",
            row[0],
            row[1],
            row[2],
            row[3],
            int(row[4] or 0),
            int(row[5] or 0),
        )

    async def _invoice_row(self, tenant_id: UUID, invoice_id: UUID):
        result = await self.session.execute(
            self._invoice_statement(tenant_id).where(Invoice.id == invoice_id)
        )
        row = result.first()
        if row is None:
            raise ReceivablesNotFound
        return row

    def _invoice_statement(self, tenant_id: UUID):
        allocation_sum = self._allocation_sum_subquery("invoice_id", tenant_id)
        return (
            select(
                Invoice,
                SalesOrder,
                Pharmacy,
                func.coalesce(allocation_sum.c.amount_allocated, MONEY_ZERO),
            )
            .join(
                SalesOrder,
                and_(SalesOrder.tenant_id == Invoice.tenant_id, SalesOrder.id == Invoice.order_id),
            )
            .join(
                Pharmacy,
                and_(Pharmacy.tenant_id == Invoice.tenant_id, Pharmacy.id == Invoice.pharmacy_id),
            )
            .outerjoin(allocation_sum, allocation_sum.c.invoice_id == Invoice.id)
            .where(Invoice.tenant_id == tenant_id)
        )

    def _allocation_sum_subquery(self, key: str, tenant_id: UUID):
        column = getattr(PaymentAllocation, key)
        return (
            select(column, func.sum(PaymentAllocation.amount).label("amount_allocated"))
            .where(PaymentAllocation.tenant_id == tenant_id)
            .group_by(column)
            .subquery()
        )

    async def _allocated_for_invoice(self, tenant_id: UUID, invoice_id: UUID) -> Decimal:
        return Decimal(
            await self.session.scalar(
                select(func.coalesce(func.sum(PaymentAllocation.amount), MONEY_ZERO)).where(
                    PaymentAllocation.tenant_id == tenant_id,
                    PaymentAllocation.invoice_id == invoice_id,
                )
            )
            or MONEY_ZERO
        )

    async def _allocated_for_payment(self, tenant_id: UUID, payment_id: UUID) -> Decimal:
        return Decimal(
            await self.session.scalar(
                select(func.coalesce(func.sum(PaymentAllocation.amount), MONEY_ZERO)).where(
                    PaymentAllocation.tenant_id == tenant_id,
                    PaymentAllocation.payment_id == payment_id,
                )
            )
            or MONEY_ZERO
        )

    async def _lock_invoice(self, tenant_id: UUID, invoice_id: UUID) -> Invoice:
        invoice = await self.session.scalar(
            select(Invoice)
            .where(Invoice.tenant_id == tenant_id, Invoice.id == invoice_id)
            .with_for_update()
        )
        if invoice is None:
            raise ReceivablesNotFound
        return invoice

    async def _next_number(self, tenant_id: UUID, document_type: str, prefix: str) -> str:
        year = datetime.now(UTC).year
        statement = (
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
        result = await self.session.execute(statement)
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
            raise ReceivablesConflict(f"An authenticated actor is required for {action}.")
        return self.actor_user_id

    @staticmethod
    def _validate_pagination(page: int, page_size: int) -> None:
        if page < 1 or page_size < 1 or page_size > PAGE_SIZE_MAX:
            raise ValueError("Invalid pagination parameters.")
