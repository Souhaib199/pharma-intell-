from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from sqlalchemy import CheckConstraint
from sqlalchemy.dialects import postgresql

from app.db.base import Base
from app.db.metadata import target_metadata
from app.domains.institutional.authorization import INSTITUTIONAL_CAPABILITIES
from app.domains.institutional.commercial import (
    InstitutionalCommercialAccount,
    InstitutionalCustomerPrice,
    InstitutionalPriceListAssignment,
    InstitutionalPriceListItem,
    InstitutionalReceipt,
)
from app.domains.institutional.commercial_schemas import (
    CommercialFinanceRead,
    CommercialPaymentCreate,
    InstitutionalAnalyticsRead,
    InstitutionalReceiptCreate,
    ProcurementConvertRequest,
)
from app.domains.institutional.commercial_service import InstitutionalCommercialService
from app.domains.logistics.models import Delivery
from app.domains.notifications.models import Notification
from app.domains.orders.models import SalesOrder
from app.domains.receivables.models import CreditNote, CreditNoteLine, Invoice, Payment
from app.domains.returns.models import CustomerReturn, ReturnReceipt
from app.domains.returns.schemas import InstitutionalReturnReceiptCreate
from app.main import create_app


def test_institutional_commercial_tables_use_scoped_ids_and_decimal_money() -> None:
    expected = {
        "institutional_commercial_accounts",
        "institutional_price_lists",
        "institutional_price_list_assignments",
        "institutional_price_list_items",
        "institutional_customer_prices",
        "institutional_delivery_destinations",
        "institutional_order_links",
        "institutional_receipts",
    }
    assert expected <= set(target_metadata.tables)
    assert target_metadata is Base.metadata
    assert InstitutionalCommercialAccount.__table__.c.credit_limit.type.precision == 18
    assert InstitutionalCustomerPrice.__table__.c.unit_price.type.scale == 2
    assert InstitutionalReceipt.__table__.c.received_at.type.timezone is True
    assert {"credit_notes", "credit_note_lines"} <= set(target_metadata.tables)
    assert CreditNote.__table__.c.total.type.scale == 2
    assert CreditNoteLine.__table__.c.amount.type.precision == 18
    assert CustomerReturn.__table__.c.customer_workspace_id.nullable is True
    assert ReturnReceipt.__table__.c.idempotency_key.nullable is True


def test_shared_commercial_records_require_exactly_one_customer_owner() -> None:
    for model in (SalesOrder, Delivery, Invoice, Payment):
        checks = {
            str(constraint.sqltext)
            for constraint in model.__table__.constraints
            if isinstance(constraint, CheckConstraint)
        }
        assert any("pharmacy_id" in check and "customer_workspace_id" in check for check in checks)


def test_price_inputs_are_server_authoritative_and_effective_dated() -> None:
    request = ProcurementConvertRequest.model_validate({"unit_price": "0.01"})
    assert request.model_dump() == {"delivery_destination_id": None}
    payment = CommercialPaymentCreate(
        invoice_id=uuid4(),
        amount="100000.00",
        payment_method="bank",
        payment_date=date.today(),
    )
    assert payment.amount == Decimal("100000.00")
    assert InstitutionalPriceListItem.__table__.c.valid_until is not None
    assert InstitutionalCustomerPrice.__table__.c.valid_until is not None
    assert InstitutionalPriceListAssignment.__table__.c.valid_until is not None
    receipt = InstitutionalReceiptCreate(
        fulfillment_line_id=uuid4(),
        inventory_location_id=uuid4(),
        idempotency_key="receipt-001",
        received_quantity=Decimal("60"),
    )
    assert receipt.idempotency_key == "receipt-001"
    institutional_receipt = InstitutionalReturnReceiptCreate(
        return_line_id=uuid4(),
        distributor_batch_id=uuid4(),
        quarantine_location_id=uuid4(),
        quantity=5,
        idempotency_key="return-receipt-001",
    )
    assert institutional_receipt.quantity == 5


def test_customer_account_update_cannot_mutate_credit_controls() -> None:
    from app.domains.institutional.commercial_schemas import CommercialAccountUpdate

    update = CommercialAccountUpdate(account_code="HOSP-01")
    assert "credit_limit" not in update.model_dump()
    assert "credit_hold" not in update.model_dump()
    assert "payment_terms_days" not in update.model_dump()


def test_finance_contract_serializes_account_orm_values() -> None:
    account = InstitutionalCommercialAccount(
        workspace_id=uuid4(),
        account_code="HOSP-01",
        status="active",
        payment_terms_days=30,
        credit_limit=Decimal("150000.00"),
        credit_hold=False,
    )
    result = CommercialFinanceRead.model_validate(
        {
            "account": account,
            "invoices": [],
            "total_invoiced": Decimal("0"),
            "total_paid": Decimal("0"),
            "outstanding": Decimal("0"),
            "overdue": Decimal("0"),
        },
        from_attributes=True,
    )
    assert result.account.account_code == "HOSP-01"


def test_institutional_role_matrix_keeps_finance_and_clinical_access_separate() -> None:
    assert "institution.commercial.finance.read" in INSTITUTIONAL_CAPABILITIES["finance_viewer"]
    assert (
        "institution.commercial.finance.manage" not in INSTITUTIONAL_CAPABILITIES["finance_viewer"]
    )
    assert "institution.commercial.finance.read" not in INSTITUTIONAL_CAPABILITIES["doctor"]
    assert "institution.patient.read" not in INSTITUTIONAL_CAPABILITIES["finance_manager"]
    assert (
        "institution.commercial.pricing.manage" not in INSTITUTIONAL_CAPABILITIES["facility_admin"]
    )
    assert (
        "institution.commercial.pricing.manage"
        not in INSTITUTIONAL_CAPABILITIES["procurement_officer"]
    )
    assert (
        "institution.commercial.account.manage" not in INSTITUTIONAL_CAPABILITIES["facility_admin"]
    )


def test_institutional_notifications_are_workspace_scoped_and_customer_safe() -> None:
    assert Notification.__table__.c.institution_workspace_id is not None
    assert "institution_workspace_id" in str(Notification.__table__.constraints)
    assert Notification.__table__.c.pharmacy_id.nullable is True


def test_institutional_commercial_routes_are_registered() -> None:
    paths = create_app().openapi()["paths"]
    assert {
        "/api/v1/institution/commercial/catalog",
        "/api/v1/institution/commercial/procurement/{request_id}/convert",
        "/api/v1/institution/commercial/orders/{order_id}/confirm",
        "/api/v1/institution/commercial/receipts",
        "/api/v1/institution/commercial/finance",
        "/api/v1/institution/commercial/analytics",
        "/api/v1/institution/commercial/returns",
        "/api/v1/institution/commercial/notifications",
        "/api/v1/admin/institutional-commercial/workspaces",
        "/api/v1/admin/institutional-commercial/orders",
        "/api/v1/admin/institutional-commercial/analytics",
        "/api/v1/admin/institutional-commercial/credit-notes",
    } <= paths.keys()


def test_institutional_analytics_contract_is_workspace_scoped() -> None:
    result = InstitutionalAnalyticsRead(
        workspace_id=uuid4(),
        procurement_spend=Decimal("100000.00"),
        orders_in_progress=2,
        deliveries=1,
        receipts=1,
        outstanding=Decimal("40000.00"),
        returns=1,
        returned_quantity=5,
        discrepancies=1,
    )
    assert result.outstanding == Decimal("40000.00")


def test_price_overlap_query_is_tenant_and_workspace_scoped() -> None:
    session = Mock()
    session.scalar = AsyncMock(return_value=None)
    context = Mock(tenant_id=uuid4(), workspace=Mock(id=uuid4()))
    service = InstitutionalCommercialService(session, context)

    import asyncio

    asyncio.run(
        service._has_price_overlap(
            InstitutionalCustomerPrice,
            {"product_id": uuid4()},
            date.today(),
            date.today() + timedelta(days=10),
        )
    )
    sql = str(session.scalar.await_args.args[0].compile(dialect=postgresql.dialect()))
    assert "institutional_customer_prices.tenant_id" in sql
    assert "institutional_customer_prices.workspace_id" in sql
