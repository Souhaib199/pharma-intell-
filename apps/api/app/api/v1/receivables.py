"""Invoice, payment, and receivables HTTP endpoints."""

from datetime import date
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    get_receivables_service,
    require_csrf_token,
    require_permission,
)
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.core.errors import ApplicationError
from app.domains.rbac.permissions import PermissionCode
from app.domains.receivables.models import InvoiceStatus, PaymentMethod
from app.domains.receivables.schemas import (
    CustomerBalancePage,
    CustomerBalanceRead,
    InvoiceAllocationRead,
    InvoiceCreate,
    InvoiceLineRead,
    InvoicePage,
    InvoiceRead,
    PaymentAllocationCreate,
    PaymentAllocationRead,
    PaymentCreate,
    PaymentPage,
    PaymentRead,
    ReceivablesSummary,
)
from app.domains.receivables.service import (
    CustomerBalanceResult,
    InvoiceBuyerIdsMissing,
    InvoiceRecord,
    PaymentRecord,
    ReceivablesConflict,
    ReceivablesNotFound,
    ReceivablesService,
)
from app.services.authorization import CurrentActor

router = APIRouter(tags=["Receivables"])


def _raise_receivables_error(exc: Exception) -> None:
    if isinstance(exc, ReceivablesNotFound):
        raise ApplicationError(
            code="not_found",
            message="Resource not found",
            status_code=HTTPStatus.NOT_FOUND,
        ) from exc
    if isinstance(exc, InvoiceBuyerIdsMissing):
        # Its own code, so a screen can say which numbers are missing and
        # send the user to the pharmacy to add them.
        raise ApplicationError(
            code="invoice_buyer_ids_missing",
            message=str(exc),
            status_code=HTTPStatus.CONFLICT,
            details={"missing": exc.missing},
        ) from exc
    if isinstance(exc, ReceivablesConflict):
        raise ApplicationError(
            code="conflict",
            message=str(exc),
            status_code=HTTPStatus.CONFLICT,
        ) from exc
    if isinstance(exc, ValueError):
        raise ApplicationError(
            code="validation_error",
            message=str(exc),
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
        ) from exc
    raise exc


def _invoice_read(record: InvoiceRecord) -> InvoiceRead:
    invoice = record.invoice
    return InvoiceRead(
        id=invoice.id,
        tenant_id=invoice.tenant_id,
        invoice_number=invoice.invoice_number,
        order_id=invoice.order_id,
        order_number=record.order.order_number,
        pharmacy_id=invoice.pharmacy_id,
        pharmacy_code=invoice.pharmacy_code_snapshot,
        pharmacy_name=invoice.pharmacy_name_snapshot,
        pharmacy_address=invoice.pharmacy_address_snapshot,
        status=InvoiceStatus(invoice.status),
        currency_code=invoice.currency_code,
        subtotal=invoice.subtotal,
        grand_total=invoice.grand_total,
        amount_paid=record.amount_paid,
        outstanding=record.outstanding,
        overdue=invoice.due_date < date.today() and record.outstanding > 0,
        issue_date=invoice.issue_date,
        due_date=invoice.due_date,
        payment_term_days_snapshot=invoice.payment_term_days_snapshot,
        issued_at=invoice.issued_at,
        voided_at=invoice.voided_at,
        created_by=invoice.created_by,
        created_at=invoice.created_at,
        updated_at=invoice.updated_at,
        lines=[
            InvoiceLineRead(
                id=line.id,
                product_id=line.product_id,
                product_code=line.product_code_snapshot,
                product_name=line.product_name_snapshot,
                strength=line.strength_snapshot,
                presentation=line.presentation_snapshot,
                quantity=line.quantity,
                unit_price=line.unit_price,
                line_total=line.line_total,
            )
            for line in record.lines
        ],
        allocations=[
            InvoiceAllocationRead(
                id=allocation.id,
                payment_id=allocation.payment_id,
                payment_number=payment.payment_number,
                amount=allocation.amount,
                created_at=allocation.created_at,
            )
            for allocation, payment in record.allocations
        ],
    )


def _payment_read(record: PaymentRecord) -> PaymentRead:
    payment = record.payment
    return PaymentRead(
        id=payment.id,
        tenant_id=payment.tenant_id,
        payment_number=payment.payment_number,
        pharmacy_id=payment.pharmacy_id,
        pharmacy_code=record.pharmacy.customer_code,
        pharmacy_name=record.pharmacy.trade_name or record.pharmacy.legal_name,
        amount=payment.amount,
        amount_allocated=record.amount_allocated,
        amount_unallocated=record.amount_unallocated,
        currency_code=payment.currency_code,
        payment_method=PaymentMethod(payment.payment_method),
        payment_date=payment.payment_date,
        external_reference=payment.external_reference,
        note=payment.note,
        received_by=payment.received_by,
        status=payment.status,
        created_at=payment.created_at,
        updated_at=payment.updated_at,
        allocations=[
            PaymentAllocationRead(
                id=allocation.id,
                invoice_id=invoice.id,
                invoice_number=invoice.invoice_number,
                amount=allocation.amount,
                created_at=allocation.created_at,
            )
            for allocation, invoice in record.allocations
        ],
    )


def _balance_read(result: CustomerBalanceResult) -> CustomerBalanceRead:
    return CustomerBalanceRead(
        pharmacy_id=result.pharmacy_id,
        pharmacy_code=result.pharmacy_code,
        pharmacy_name=result.pharmacy_name,
        currency_code=result.currency_code,
        total_invoiced=result.total_invoiced,
        total_paid=result.total_paid,
        outstanding=result.outstanding,
        overdue=result.overdue,
        open_invoice_count=result.open_invoice_count,
    )


@router.get("/invoices", response_model=InvoicePage)
async def list_invoices(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVOICES_READ))],
    service: Annotated[ReceivablesService, Depends(get_receivables_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    status: InvoiceStatus | None = None,
    pharmacy_id: UUID | None = None,
    order_id: UUID | None = None,
    search: str | None = Query(default=None, max_length=100),
    overdue: bool | None = None,
) -> InvoicePage:
    try:
        result = await service.list_invoices(
            current_tenant_id(actor),
            page=page,
            page_size=page_size,
            status=status,
            pharmacy_id=pharmacy_id,
            order_id=order_id,
            search=search,
            overdue=overdue,
        )
    except Exception as exc:
        _raise_receivables_error(exc)
    return InvoicePage(
        items=[_invoice_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.post("/orders/{order_id}/invoice", response_model=InvoiceRead, status_code=201)
async def create_invoice(
    order_id: UUID,
    data: InvoiceCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVOICES_MANAGE))],
    service: Annotated[ReceivablesService, Depends(get_receivables_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> InvoiceRead:
    try:
        result = await service.create_invoice(current_tenant_id(actor), order_id, data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_receivables_error(exc)
    return _invoice_read(result)


@router.get("/invoices/{invoice_id}", response_model=InvoiceRead)
async def get_invoice(
    invoice_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVOICES_READ))],
    service: Annotated[ReceivablesService, Depends(get_receivables_service)],
) -> InvoiceRead:
    try:
        result = await service.get_invoice(current_tenant_id(actor), invoice_id)
    except Exception as exc:
        _raise_receivables_error(exc)
    return _invoice_read(result)


@router.post("/invoices/{invoice_id}/issue", response_model=InvoiceRead)
async def issue_invoice(
    invoice_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVOICES_MANAGE))],
    service: Annotated[ReceivablesService, Depends(get_receivables_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> InvoiceRead:
    try:
        result = await service.issue_invoice(current_tenant_id(actor), invoice_id)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_receivables_error(exc)
    return _invoice_read(result)


@router.post("/invoices/{invoice_id}/void", response_model=InvoiceRead)
async def void_invoice(
    invoice_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVOICES_MANAGE))],
    service: Annotated[ReceivablesService, Depends(get_receivables_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> InvoiceRead:
    try:
        result = await service.void_invoice(current_tenant_id(actor), invoice_id)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_receivables_error(exc)
    return _invoice_read(result)


@router.get("/payments", response_model=PaymentPage)
async def list_payments(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PAYMENTS_READ))],
    service: Annotated[ReceivablesService, Depends(get_receivables_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    pharmacy_id: UUID | None = None,
) -> PaymentPage:
    try:
        result = await service.list_payments(
            current_tenant_id(actor), page=page, page_size=page_size, pharmacy_id=pharmacy_id
        )
    except Exception as exc:
        _raise_receivables_error(exc)
    return PaymentPage(
        items=[_payment_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.post("/payments", response_model=PaymentRead, status_code=201)
async def create_payment(
    data: PaymentCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PAYMENTS_MANAGE))],
    service: Annotated[ReceivablesService, Depends(get_receivables_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> PaymentRead:
    try:
        result = await service.create_payment(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_receivables_error(exc)
    return _payment_read(result)


@router.get("/payments/{payment_id}", response_model=PaymentRead)
async def get_payment(
    payment_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PAYMENTS_READ))],
    service: Annotated[ReceivablesService, Depends(get_receivables_service)],
) -> PaymentRead:
    try:
        result = await service.get_payment(current_tenant_id(actor), payment_id)
    except Exception as exc:
        _raise_receivables_error(exc)
    return _payment_read(result)


@router.post("/payments/{payment_id}/allocations", response_model=PaymentRead)
async def allocate_payment(
    payment_id: UUID,
    data: PaymentAllocationCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PAYMENTS_MANAGE))],
    service: Annotated[ReceivablesService, Depends(get_receivables_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> PaymentRead:
    try:
        result = await service.allocate_payment(
            current_tenant_id(actor),
            payment_id,
            data,
        )
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_receivables_error(exc)
    return _payment_read(result)


@router.get("/receivables/summary", response_model=ReceivablesSummary)
async def get_receivables_summary(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.RECEIVABLES_READ))],
    service: Annotated[ReceivablesService, Depends(get_receivables_service)],
) -> ReceivablesSummary:
    result = await service.receivables_summary(current_tenant_id(actor))
    return ReceivablesSummary(
        currency_code=result.currency_code,
        total_invoiced=result.total_invoiced,
        total_paid=result.total_paid,
        outstanding=result.outstanding,
        overdue=result.overdue,
        customers_with_balance=result.customers_with_balance,
        overdue_invoice_count=result.overdue_invoice_count,
    )


@router.get("/receivables/customers", response_model=CustomerBalancePage)
async def list_customer_balances(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.RECEIVABLES_READ))],
    service: Annotated[ReceivablesService, Depends(get_receivables_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> CustomerBalancePage:
    result = await service.list_customer_balances(
        current_tenant_id(actor), page=page, page_size=page_size
    )
    return CustomerBalancePage(
        items=[_balance_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.get("/receivables/pharmacies/{pharmacy_id}", response_model=ReceivablesSummary)
async def get_pharmacy_balance(
    pharmacy_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.RECEIVABLES_READ))],
    service: Annotated[ReceivablesService, Depends(get_receivables_service)],
) -> ReceivablesSummary:
    result = await service.receivables_summary_for_pharmacy(current_tenant_id(actor), pharmacy_id)
    return ReceivablesSummary(
        currency_code=result.currency_code,
        total_invoiced=result.total_invoiced,
        total_paid=result.total_paid,
        outstanding=result.outstanding,
        overdue=result.overdue,
        customers_with_balance=result.customers_with_balance,
        overdue_invoice_count=result.overdue_invoice_count,
    )
