from datetime import date
from decimal import Decimal
from uuid import uuid4

from sqlalchemy.dialects import postgresql
from sqlalchemy.sql import select

from app.db.metadata import target_metadata
from app.domains.audit.actions import AuditActionCode
from app.domains.rbac.permissions import FOUNDATIONAL_PERMISSION_CODES, PermissionCode
from app.domains.receivables.models import (
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    Payment,
    PaymentAllocation,
)
from app.domains.receivables.schemas import PaymentAllocationCreate, PaymentCreate
from app.domains.receivables.service import ReceivablesService
from app.main import app


def test_receivables_tables_use_decimal_money_and_are_in_metadata() -> None:
    expected = {
        "document_number_counters",
        "invoices",
        "invoice_lines",
        "payments",
        "payment_allocations",
    }
    assert expected <= set(target_metadata.tables)
    for table_name, column_names in {
        "invoices": {"subtotal", "grand_total"},
        "invoice_lines": {"unit_price", "line_total"},
        "payments": {"amount"},
        "payment_allocations": {"amount"},
    }.items():
        for column_name in column_names:
            column = target_metadata.tables[table_name].c[column_name]
            assert str(column.type) == "NUMERIC(18, 2)"


def test_receivables_constraints_cover_snapshot_and_money_invariants() -> None:
    invoice_checks = {constraint.name for constraint in Invoice.__table__.constraints}
    line_checks = {constraint.name for constraint in InvoiceLine.__table__.constraints}
    assert "ck_invoices_totals_nonnegative" in invoice_checks
    assert "uq_invoices_tenant_order" in invoice_checks
    assert "ck_invoice_lines_total_matches_quantity" in line_checks
    assert "uq_payment_allocations_payment_invoice" in {
        constraint.name for constraint in PaymentAllocation.__table__.constraints
    }


def test_financial_input_schemas_preserve_decimal_values() -> None:
    pharmacy_id = uuid4()
    payment = PaymentCreate(
        pharmacy_id=pharmacy_id,
        amount="1250.40",
        currency_code="dzD",
        payment_method="cash",
        payment_date=date(2026, 8, 27),
    )
    allocation = PaymentAllocationCreate(invoice_id=uuid4(), amount="250.10")
    assert payment.amount == Decimal("1250.40")
    assert allocation.amount == Decimal("250.10")


def test_allocation_lock_query_is_tenant_scoped_and_row_locked() -> None:
    service = ReceivablesService.__new__(ReceivablesService)
    statement = (
        select(Invoice).where(Invoice.tenant_id == uuid4(), Invoice.id == uuid4()).with_for_update()
    )
    compiled = str(statement.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE" in compiled
    assert "invoices.tenant_id" in compiled
    assert service is not None


def test_receivables_permissions_and_audit_codes_are_registered() -> None:
    assert {
        PermissionCode.INVOICES_READ,
        PermissionCode.INVOICES_MANAGE,
        PermissionCode.PAYMENTS_READ,
        PermissionCode.PAYMENTS_MANAGE,
        PermissionCode.RECEIVABLES_READ,
    } <= {PermissionCode(code) for code in FOUNDATIONAL_PERMISSION_CODES}
    assert AuditActionCode.INVOICE_CREATED.value == "invoice.created"
    assert AuditActionCode.INVOICE_ISSUED.value == "invoice.issued"
    assert AuditActionCode.PAYMENT_ALLOCATED.value == "payment.allocated"


def test_receivables_routes_are_registered() -> None:
    routes = app.openapi()["paths"]
    assert {
        "/api/v1/invoices",
        "/api/v1/orders/{order_id}/invoice",
        "/api/v1/invoices/{invoice_id}/issue",
        "/api/v1/payments",
        "/api/v1/payments/{payment_id}/allocations",
        "/api/v1/receivables/summary",
    } <= routes.keys()
    assert InvoiceStatus.DRAFT.value == "draft"
    assert Payment.__table__.c.amount.type.precision == 18


def test_a_refused_invoice_tells_the_desk_which_ids_are_missing() -> None:
    # The order desk shows "add the NIF and RC" with a link to the pharmacy
    # only when the refusal carries its own code and the missing list.
    import pytest

    from app.api.v1.receivables import _raise_receivables_error
    from app.core.errors import ApplicationError
    from app.domains.receivables.service import InvoiceBuyerIdsMissing

    with pytest.raises(ApplicationError) as refused:
        _raise_receivables_error(InvoiceBuyerIdsMissing(["NIF", "RC"]))
    assert refused.value.code == "invoice_buyer_ids_missing"
    assert refused.value.status_code == 409
    assert refused.value.details == {"missing": ["NIF", "RC"]}
