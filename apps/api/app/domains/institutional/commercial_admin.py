"""Internal, tenant-scoped administration for institutional commercial work."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.catalog.models import Product, ProductStatus
from app.domains.customer_segments.models import CustomerWorkspace, WorkspaceType
from app.domains.fulfillment.models import Fulfillment, FulfillmentLine
from app.domains.institutional.commercial import (
    InstitutionalCommercialAccount,
    InstitutionalCustomerPrice,
    InstitutionalOrderLink,
    InstitutionalPriceList,
    InstitutionalPriceListAssignment,
    InstitutionalPriceListItem,
    InstitutionalReceipt,
)
from app.domains.institutional.commercial_schemas import (
    CustomerPriceCreate,
    PriceAssignmentCreate,
    PriceListCreate,
    PriceListItemCreate,
)
from app.domains.institutional.commercial_service import InstitutionalCommercialService
from app.domains.logistics.models import Delivery
from app.domains.notifications.models import NotificationSeverity
from app.domains.notifications.service import NotificationService
from app.domains.orders.models import OrderStatus, SalesOrder, SalesOrderLine
from app.domains.receivables.models import (
    CreditNote,
    CreditNoteLine,
    CreditNoteStatus,
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    Payment,
    PaymentAllocation,
    PaymentStatus,
)
from app.domains.returns.models import CustomerReturn, ReturnLine, ReturnReceipt, ReturnStatus
from app.services.audit import AuditService


class CommercialAdminNotFound(Exception):
    pass


class CommercialAdminConflict(Exception):
    pass


@dataclass(frozen=True, slots=True)
class _InternalContext:
    tenant_id: UUID
    workspace: CustomerWorkspace
    user_id: UUID

    def require(self, _capability: str) -> None:
        return


class InstitutionalCommercialAdminService:
    def __init__(self, session: AsyncSession, actor_user_id: UUID, request_id: str | None) -> None:
        self.session = session
        self.actor_user_id = actor_user_id
        self.request_id = request_id
        self.audit = AuditService(session)
        self.notifications = NotificationService(session, actor_user_id)

    async def _workspace(self, tenant_id: UUID, workspace_id: UUID) -> CustomerWorkspace:
        workspace = await self.session.scalar(
            select(CustomerWorkspace).where(
                CustomerWorkspace.tenant_id == tenant_id,
                CustomerWorkspace.id == workspace_id,
                CustomerWorkspace.workspace_type.in_(
                    (
                        WorkspaceType.HOSPITAL.value,
                        WorkspaceType.CLINIC.value,
                        WorkspaceType.MEDICAL_PRACTICE.value,
                    )
                ),
            )
        )
        if workspace is None:
            raise CommercialAdminNotFound
        return workspace

    def _commercial(
        self, tenant_id: UUID, workspace: CustomerWorkspace
    ) -> InstitutionalCommercialService:
        return InstitutionalCommercialService(
            self.session,
            _InternalContext(tenant_id=tenant_id, workspace=workspace, user_id=self.actor_user_id),
            self.request_id,
        )

    async def _record(self, tenant_id: UUID, action: AuditActionCode, target_id: UUID) -> None:
        if self.request_id:
            await self.audit.record_event(
                tenant_id=tenant_id,
                actor_user_id=self.actor_user_id,
                action_code=action,
                target_type=action.value.split(".")[0],
                target_id=target_id,
                request_id=self.request_id,
            )

    async def list_workspaces(self, tenant_id: UUID) -> list[dict]:
        workspaces = list(
            (
                await self.session.scalars(
                    select(CustomerWorkspace)
                    .where(
                        CustomerWorkspace.tenant_id == tenant_id,
                        CustomerWorkspace.workspace_type.in_(
                            (
                                WorkspaceType.HOSPITAL.value,
                                WorkspaceType.CLINIC.value,
                                WorkspaceType.MEDICAL_PRACTICE.value,
                            )
                        ),
                    )
                    .order_by(CustomerWorkspace.display_name)
                )
            ).all()
        )
        result = []
        for workspace in workspaces:
            account = await self.session.scalar(
                select(InstitutionalCommercialAccount).where(
                    InstitutionalCommercialAccount.tenant_id == tenant_id,
                    InstitutionalCommercialAccount.workspace_id == workspace.id,
                )
            )
            result.append(
                {
                    "workspace_id": workspace.id,
                    "workspace_type": workspace.workspace_type,
                    "display_name": workspace.display_name,
                    "account_code": account.account_code if account else None,
                    "account_status": account.status if account else None,
                    "payment_terms_days": account.payment_terms_days if account else None,
                    "credit_limit": account.credit_limit if account else None,
                    "credit_hold": account.credit_hold if account else None,
                    "outstanding": await self._workspace_outstanding(tenant_id, workspace.id),
                }
            )
        return result

    async def update_account(
        self, tenant_id: UUID, workspace_id: UUID, data
    ) -> InstitutionalCommercialAccount:
        workspace = await self._workspace(tenant_id, workspace_id)
        account = await self.session.scalar(
            select(InstitutionalCommercialAccount)
            .where(
                InstitutionalCommercialAccount.tenant_id == tenant_id,
                InstitutionalCommercialAccount.workspace_id == workspace.id,
            )
            .with_for_update()
        )
        values = data.model_dump()
        if account is None:
            account = InstitutionalCommercialAccount(
                tenant_id=tenant_id, workspace_id=workspace.id, **values
            )
            self.session.add(account)
            await self.session.flush()
            await self._record(tenant_id, AuditActionCode.COMMERCIAL_ACCOUNT_CREATED, account.id)
            return account
        previous_hold = account.credit_hold
        previous_limit = account.credit_limit
        for field, value in values.items():
            setattr(account, field, value)
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.COMMERCIAL_ACCOUNT_UPDATED, account.id)
        if previous_limit != account.credit_limit:
            await self._record(
                tenant_id, AuditActionCode.COMMERCIAL_CREDIT_LIMIT_CHANGED, account.id
            )
        if previous_hold != account.credit_hold:
            await self._record(
                tenant_id,
                AuditActionCode.COMMERCIAL_CREDIT_HOLD_ENABLED
                if account.credit_hold
                else AuditActionCode.COMMERCIAL_CREDIT_HOLD_DISABLED,
                account.id,
            )
        return account

    async def create_price_list(self, tenant_id: UUID, data: PriceListCreate):
        row = InstitutionalPriceList(
            tenant_id=tenant_id,
            name=data.name.strip(),
            currency_code=data.currency_code.upper(),
        )
        self.session.add(row)
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.COMMERCIAL_PRICE_CHANGED, row.id)
        return row

    async def add_price_list_item(
        self, tenant_id: UUID, price_list_id: UUID, data: PriceListItemCreate
    ):
        price_list = await self.session.scalar(
            select(InstitutionalPriceList).where(
                InstitutionalPriceList.tenant_id == tenant_id,
                InstitutionalPriceList.id == price_list_id,
                InstitutionalPriceList.active.is_(True),
            )
        )
        product = await self.session.scalar(
            select(Product).where(
                Product.tenant_id == tenant_id,
                Product.id == data.product_id,
                Product.status == ProductStatus.ACTIVE.value,
            )
        )
        if price_list is None or product is None:
            raise CommercialAdminNotFound
        overlap = await self.session.scalar(
            select(InstitutionalPriceListItem.id).where(
                InstitutionalPriceListItem.tenant_id == tenant_id,
                InstitutionalPriceListItem.price_list_id == price_list_id,
                InstitutionalPriceListItem.product_id == data.product_id,
                InstitutionalPriceListItem.valid_from <= (data.valid_until or data.valid_from),
                or_(
                    InstitutionalPriceListItem.valid_until.is_(None),
                    InstitutionalPriceListItem.valid_until >= data.valid_from,
                ),
            )
        )
        if overlap is not None:
            raise CommercialAdminConflict("Price-list periods may not overlap.")
        row = InstitutionalPriceListItem(
            tenant_id=tenant_id, price_list_id=price_list_id, **data.model_dump()
        )
        self.session.add(row)
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.COMMERCIAL_PRICE_CHANGED, row.id)
        return row

    async def assign_price_list(
        self, tenant_id: UUID, workspace_id: UUID, data: PriceAssignmentCreate
    ):
        workspace = await self._workspace(tenant_id, workspace_id)
        price_list = await self.session.scalar(
            select(InstitutionalPriceList).where(
                InstitutionalPriceList.tenant_id == tenant_id,
                InstitutionalPriceList.id == data.price_list_id,
                InstitutionalPriceList.active.is_(True),
            )
        )
        if price_list is None:
            raise CommercialAdminNotFound
        overlap = await self.session.scalar(
            select(InstitutionalPriceListAssignment.id).where(
                InstitutionalPriceListAssignment.tenant_id == tenant_id,
                InstitutionalPriceListAssignment.workspace_id == workspace.id,
                InstitutionalPriceListAssignment.valid_from
                <= (data.valid_until or data.valid_from),
                or_(
                    InstitutionalPriceListAssignment.valid_until.is_(None),
                    InstitutionalPriceListAssignment.valid_until >= data.valid_from,
                ),
            )
        )
        if overlap is not None:
            raise CommercialAdminConflict("Price-list assignments may not overlap.")
        row = InstitutionalPriceListAssignment(
            tenant_id=tenant_id, workspace_id=workspace.id, **data.model_dump()
        )
        self.session.add(row)
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.COMMERCIAL_PRICE_ASSIGNED, row.id)
        return row

    async def add_customer_price(
        self, tenant_id: UUID, workspace_id: UUID, data: CustomerPriceCreate
    ):
        workspace = await self._workspace(tenant_id, workspace_id)
        product = await self.session.scalar(
            select(Product).where(
                Product.tenant_id == tenant_id,
                Product.id == data.product_id,
                Product.status == ProductStatus.ACTIVE.value,
            )
        )
        if product is None:
            raise CommercialAdminNotFound
        overlap = await self.session.scalar(
            select(InstitutionalCustomerPrice.id).where(
                InstitutionalCustomerPrice.tenant_id == tenant_id,
                InstitutionalCustomerPrice.workspace_id == workspace.id,
                InstitutionalCustomerPrice.product_id == data.product_id,
                InstitutionalCustomerPrice.valid_from <= (data.valid_until or data.valid_from),
                or_(
                    InstitutionalCustomerPrice.valid_until.is_(None),
                    InstitutionalCustomerPrice.valid_until >= data.valid_from,
                ),
            )
        )
        if overlap is not None:
            raise CommercialAdminConflict("Customer price periods may not overlap.")
        row = InstitutionalCustomerPrice(
            tenant_id=tenant_id, workspace_id=workspace.id, **data.model_dump()
        )
        self.session.add(row)
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.COMMERCIAL_PRICE_CHANGED, row.id)
        return row

    async def list_orders(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        customer_type: str | None = None,
        status: str | None = None,
    ) -> dict:
        statement = (
            select(SalesOrder, CustomerWorkspace, InstitutionalOrderLink)
            .join(
                CustomerWorkspace,
                and_(
                    CustomerWorkspace.tenant_id == SalesOrder.tenant_id,
                    CustomerWorkspace.id == SalesOrder.customer_workspace_id,
                ),
            )
            .join(
                InstitutionalOrderLink,
                and_(
                    InstitutionalOrderLink.tenant_id == SalesOrder.tenant_id,
                    InstitutionalOrderLink.order_id == SalesOrder.id,
                ),
            )
            .where(SalesOrder.tenant_id == tenant_id, SalesOrder.customer_workspace_id.is_not(None))
        )
        if customer_type:
            statement = statement.where(CustomerWorkspace.workspace_type == customer_type)
        if status:
            statement = statement.where(SalesOrder.status == status)
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        rows = (
            await self.session.execute(
                statement.order_by(SalesOrder.created_at.desc(), SalesOrder.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
        return {
            "items": [
                {
                    "order_id": order.id,
                    "order_number": order.order_number,
                    "workspace_id": workspace.id,
                    "workspace_type": workspace.workspace_type,
                    "customer_name": workspace.display_name,
                    "procurement_request_id": link.procurement_request_id,
                    "status": order.status,
                    "currency_code": order.currency_code,
                    "grand_total": order.grand_total,
                    "created_at": order.created_at,
                }
                for order, workspace, link in rows
            ],
            "page": page,
            "page_size": page_size,
            "total": total,
        }

    async def _order_workspace(self, tenant_id: UUID, order_id: UUID) -> CustomerWorkspace:
        workspace = await self.session.scalar(
            select(CustomerWorkspace)
            .join(
                SalesOrder,
                and_(
                    SalesOrder.tenant_id == CustomerWorkspace.tenant_id,
                    SalesOrder.customer_workspace_id == CustomerWorkspace.id,
                ),
            )
            .where(SalesOrder.tenant_id == tenant_id, SalesOrder.id == order_id)
        )
        if workspace is None:
            raise CommercialAdminNotFound
        return workspace

    async def confirm_order(self, tenant_id: UUID, order_id: UUID):
        workspace = await self._order_workspace(tenant_id, order_id)
        return await self._commercial(tenant_id, workspace).confirm_order(order_id)

    async def cancel_order(self, tenant_id: UUID, order_id: UUID):
        workspace = await self._order_workspace(tenant_id, order_id)
        order = await self._commercial(tenant_id, workspace).cancel_order(order_id)
        await self._record(tenant_id, AuditActionCode.INSTITUTION_ORDER_CANCELLED, order.id)
        return order

    async def fulfill_order(self, tenant_id: UUID, order_id: UUID, data):
        workspace = await self._order_workspace(tenant_id, order_id)
        return await self._commercial(tenant_id, workspace).fulfill(order_id, data)

    async def order_delivery(self, tenant_id: UUID, order_id: UUID, destination_id: UUID | None):
        workspace = await self._order_workspace(tenant_id, order_id)
        return await self._commercial(tenant_id, workspace).create_delivery(
            order_id, destination_id
        )

    async def set_delivery_status(self, tenant_id: UUID, delivery_id: UUID, status: str):
        delivery = await self.session.scalar(
            select(Delivery).where(Delivery.tenant_id == tenant_id, Delivery.id == delivery_id)
        )
        if delivery is None or delivery.customer_workspace_id is None:
            raise CommercialAdminNotFound
        workspace = await self._workspace(tenant_id, delivery.customer_workspace_id)
        return await self._commercial(tenant_id, workspace).set_delivery_status(delivery_id, status)

    async def create_invoice(self, tenant_id: UUID, order_id: UUID):
        workspace = await self._order_workspace(tenant_id, order_id)
        return await self._commercial(tenant_id, workspace).create_invoice(order_id)

    async def issue_invoice(self, tenant_id: UUID, invoice_id: UUID):
        invoice = await self.session.scalar(
            select(Invoice).where(Invoice.tenant_id == tenant_id, Invoice.id == invoice_id)
        )
        if invoice is None or invoice.customer_workspace_id is None:
            raise CommercialAdminNotFound
        workspace = await self._workspace(tenant_id, invoice.customer_workspace_id)
        return await self._commercial(tenant_id, workspace).issue_invoice(invoice_id)

    async def create_credit_note(self, tenant_id: UUID, return_id: UUID, reason: str) -> CreditNote:
        customer_return = await self.session.scalar(
            select(CustomerReturn).where(
                CustomerReturn.tenant_id == tenant_id,
                CustomerReturn.id == return_id,
                CustomerReturn.customer_workspace_id.is_not(None),
            )
        )
        if customer_return is None:
            raise CommercialAdminNotFound
        if customer_return.status not in {
            ReturnStatus.QUARANTINED.value,
            ReturnStatus.RESTOCK_APPROVED.value,
        }:
            raise CommercialAdminConflict("A received return is required before credit is created.")
        existing = await self.session.scalar(
            select(CreditNote).where(
                CreditNote.tenant_id == tenant_id, CreditNote.return_id == return_id
            )
        )
        if existing is not None:
            return existing
        invoice = await self.session.scalar(
            select(Invoice).where(
                Invoice.tenant_id == tenant_id,
                Invoice.order_id == customer_return.order_id,
                Invoice.customer_workspace_id == customer_return.customer_workspace_id,
                Invoice.status.not_in((InvoiceStatus.DRAFT.value, InvoiceStatus.VOID.value)),
            )
        )
        if invoice is None:
            raise CommercialAdminConflict("An issued invoice is required before credit is created.")
        invoice_lines = {
            line.product_id: line
            for line in (
                await self.session.scalars(
                    select(InvoiceLine).where(
                        InvoiceLine.tenant_id == tenant_id, InvoiceLine.invoice_id == invoice.id
                    )
                )
            ).all()
        }
        return_lines = list(
            (
                await self.session.scalars(
                    select(ReturnLine).where(
                        ReturnLine.tenant_id == tenant_id, ReturnLine.return_id == return_id
                    )
                )
            ).all()
        )
        total = Decimal("0")
        note = CreditNote(
            tenant_id=tenant_id,
            workspace_id=customer_return.customer_workspace_id,
            invoice_id=invoice.id,
            return_id=return_id,
            credit_note_number=await self._next_number(tenant_id),
            currency_code=invoice.currency_code,
            subtotal=Decimal("0"),
            total=Decimal("0"),
            reason=reason.strip(),
            created_by=self.actor_user_id,
        )
        self.session.add(note)
        await self.session.flush()
        for return_line in return_lines:
            invoice_line = invoice_lines.get(return_line.product_id)
            if invoice_line is None or return_line.quantity > invoice_line.quantity:
                raise CommercialAdminConflict("Return line cannot be reconciled to the invoice.")
            amount = (Decimal(return_line.quantity) * invoice_line.unit_price).quantize(
                Decimal("0.01")
            )
            total += amount
            self.session.add(
                CreditNoteLine(
                    tenant_id=tenant_id,
                    credit_note_id=note.id,
                    invoice_line_id=invoice_line.id,
                    return_line_id=return_line.id,
                    product_id=return_line.product_id,
                    quantity=return_line.quantity,
                    unit_price=invoice_line.unit_price,
                    amount=amount,
                )
            )
        note.subtotal = total
        note.total = total
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.CREDIT_NOTE_CREATED, note.id)
        return note

    async def issue_credit_note(self, tenant_id: UUID, credit_note_id: UUID) -> CreditNote:
        note = await self.session.scalar(
            select(CreditNote)
            .where(CreditNote.tenant_id == tenant_id, CreditNote.id == credit_note_id)
            .with_for_update()
        )
        if note is None:
            raise CommercialAdminNotFound
        if note.status == CreditNoteStatus.ISSUED.value:
            return note
        if note.status != CreditNoteStatus.DRAFT.value:
            raise CommercialAdminConflict("Only draft credit notes can be issued.")
        note.status = CreditNoteStatus.ISSUED.value
        note.issue_date = date.today()
        note.issued_at = utc_now()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.CREDIT_NOTE_ISSUED, note.id)
        await self.notifications.emit_portal_for_institution(
            tenant_id=tenant_id,
            workspace_id=note.workspace_id,
            event_type="credit_note_issued",
            aggregate_type="credit_note",
            aggregate_id=note.id,
            event_key=f"portal:credit_note_issued:credit_note:{note.id}",
            title="Credit note issued",
            message="A credit note is available in your institutional finance workspace.",
            severity=NotificationSeverity.SUCCESS,
            required_permission="institution.commercial.finance.read",
        )
        return note

    async def list_credit_notes(
        self, tenant_id: UUID, *, status: str | None = None
    ) -> list[CreditNote]:
        statement = select(CreditNote).where(CreditNote.tenant_id == tenant_id)
        if status:
            statement = statement.where(CreditNote.status == status)
        rows = await self.session.scalars(
            statement.order_by(CreditNote.created_at.desc(), CreditNote.id.desc())
        )
        return list(rows.all())

    async def void_credit_note(
        self, tenant_id: UUID, credit_note_id: UUID, _reason: str
    ) -> CreditNote:
        note = await self.session.scalar(
            select(CreditNote)
            .where(CreditNote.tenant_id == tenant_id, CreditNote.id == credit_note_id)
            .with_for_update()
        )
        if note is None:
            raise CommercialAdminNotFound
        if note.status == CreditNoteStatus.VOID.value:
            return note
        if note.status != CreditNoteStatus.ISSUED.value:
            raise CommercialAdminConflict("Only issued credit notes can be voided.")
        note.status = CreditNoteStatus.VOID.value
        note.voided_at = utc_now()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.CREDIT_NOTE_VOIDED, note.id)
        return note

    async def analytics(self, tenant_id: UUID) -> dict:
        rows = await self.session.execute(
            select(
                CustomerWorkspace.workspace_type,
                func.count(SalesOrder.id),
                func.coalesce(func.sum(SalesOrder.grand_total), 0),
            )
            .join(
                SalesOrder,
                and_(
                    SalesOrder.tenant_id == CustomerWorkspace.tenant_id,
                    SalesOrder.customer_workspace_id == CustomerWorkspace.id,
                ),
            )
            .where(CustomerWorkspace.tenant_id == tenant_id)
            .group_by(CustomerWorkspace.workspace_type)
        )
        orders_by_type = {row[0]: int(row[1]) for row in rows.all()}
        value_rows = await self.session.execute(
            select(
                CustomerWorkspace.workspace_type, func.coalesce(func.sum(SalesOrder.grand_total), 0)
            )
            .join(
                SalesOrder,
                and_(
                    SalesOrder.tenant_id == CustomerWorkspace.tenant_id,
                    SalesOrder.customer_workspace_id == CustomerWorkspace.id,
                ),
            )
            .where(
                CustomerWorkspace.tenant_id == tenant_id,
                SalesOrder.status.in_(
                    (
                        OrderStatus.CONFIRMED.value,
                        OrderStatus.READY.value,
                        OrderStatus.DISPATCHED.value,
                        OrderStatus.DELIVERED.value,
                    )
                ),
            )
            .group_by(CustomerWorkspace.workspace_type)
        )
        confirmed_by_type = {row[0]: Decimal(row[1] or 0) for row in value_rows.all()}
        fulfilled_value = Decimal(
            await self.session.scalar(
                select(
                    func.coalesce(func.sum(FulfillmentLine.quantity * SalesOrderLine.unit_price), 0)
                )
                .join(Fulfillment, Fulfillment.id == FulfillmentLine.fulfillment_id)
                .join(SalesOrder, SalesOrder.id == Fulfillment.order_id)
                .join(CustomerWorkspace, CustomerWorkspace.id == SalesOrder.customer_workspace_id)
                .join(SalesOrderLine, SalesOrderLine.id == FulfillmentLine.order_line_id)
                .where(
                    FulfillmentLine.tenant_id == tenant_id,
                    SalesOrder.tenant_id == tenant_id,
                    SalesOrder.customer_workspace_id.is_not(None),
                )
            )
            or 0
        )
        issued = Decimal(
            await self.session.scalar(
                select(func.coalesce(func.sum(Invoice.grand_total), 0)).where(
                    Invoice.tenant_id == tenant_id,
                    Invoice.customer_workspace_id.is_not(None),
                    Invoice.status.not_in((InvoiceStatus.DRAFT.value, InvoiceStatus.VOID.value)),
                )
            )
            or 0
        )
        payments = Decimal(
            await self.session.scalar(
                select(func.coalesce(func.sum(Payment.amount), 0)).where(
                    Payment.tenant_id == tenant_id,
                    Payment.customer_workspace_id.is_not(None),
                    Payment.status == PaymentStatus.RECORDED.value,
                )
            )
            or 0
        )
        credits = Decimal(
            await self.session.scalar(
                select(func.coalesce(func.sum(CreditNote.total), 0)).where(
                    CreditNote.tenant_id == tenant_id,
                    CreditNote.status == CreditNoteStatus.ISSUED.value,
                )
            )
            or 0
        )
        returned = int(
            await self.session.scalar(
                select(func.coalesce(func.sum(ReturnLine.quantity), 0))
                .join(CustomerReturn, CustomerReturn.id == ReturnLine.return_id)
                .where(
                    ReturnLine.tenant_id == tenant_id,
                    CustomerReturn.customer_workspace_id.is_not(None),
                    CustomerReturn.status != ReturnStatus.REJECTED.value,
                )
            )
            or 0
        )
        restocked = int(
            await self.session.scalar(
                select(func.coalesce(func.sum(ReturnReceipt.sellable_quantity), 0))
                .join(CustomerReturn, CustomerReturn.id == ReturnReceipt.return_id)
                .where(
                    ReturnReceipt.tenant_id == tenant_id,
                    CustomerReturn.customer_workspace_id.is_not(None),
                )
            )
            or 0
        )
        return {
            "orders_by_customer_type": orders_by_type,
            "confirmed_value_by_customer_type": confirmed_by_type,
            "fulfilled_value": fulfilled_value,
            "issued_invoices": issued,
            "payments": payments,
            "outstanding": max(issued - payments - credits, Decimal("0")),
            "returns": int(
                await self.session.scalar(
                    select(func.count(CustomerReturn.id)).where(
                        CustomerReturn.tenant_id == tenant_id,
                        CustomerReturn.customer_workspace_id.is_not(None),
                    )
                )
                or 0
            ),
            "returned_quantity": returned,
            "restocked_quantity": restocked,
            "rejected_returns": int(
                await self.session.scalar(
                    select(func.count(CustomerReturn.id)).where(
                        CustomerReturn.tenant_id == tenant_id,
                        CustomerReturn.customer_workspace_id.is_not(None),
                        CustomerReturn.status == ReturnStatus.REJECTED.value,
                    )
                )
                or 0
            ),
            "receiving_discrepancies": int(
                await self.session.scalar(
                    select(func.count(InstitutionalReceipt.id)).where(
                        InstitutionalReceipt.tenant_id == tenant_id,
                        InstitutionalReceipt.status == "discrepancy",
                    )
                )
                or 0
            ),
        }

    async def _workspace_outstanding(self, tenant_id: UUID, workspace_id: UUID) -> Decimal:
        invoiced = Decimal(
            await self.session.scalar(
                select(func.coalesce(func.sum(Invoice.grand_total), 0)).where(
                    Invoice.tenant_id == tenant_id,
                    Invoice.customer_workspace_id == workspace_id,
                    Invoice.status.not_in((InvoiceStatus.DRAFT.value, InvoiceStatus.VOID.value)),
                )
            )
            or 0
        )
        paid = Decimal(
            await self.session.scalar(
                select(func.coalesce(func.sum(PaymentAllocation.amount), 0))
                .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
                .where(
                    PaymentAllocation.tenant_id == tenant_id,
                    Invoice.customer_workspace_id == workspace_id,
                )
            )
            or 0
        )
        credits = Decimal(
            await self.session.scalar(
                select(func.coalesce(func.sum(CreditNote.total), 0)).where(
                    CreditNote.tenant_id == tenant_id,
                    CreditNote.workspace_id == workspace_id,
                    CreditNote.status == CreditNoteStatus.ISSUED.value,
                )
            )
            or 0
        )
        return max(invoiced - paid - credits, Decimal("0"))

    async def _next_number(self, tenant_id: UUID) -> str:
        from app.domains.receivables.service import ReceivablesService

        return await ReceivablesService(self.session)._next_number(tenant_id, "credit_note", "CN")
