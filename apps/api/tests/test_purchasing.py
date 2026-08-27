from datetime import UTC
from decimal import Decimal
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import Numeric
from sqlalchemy.dialects import postgresql

from app.db.base import Base
from app.db.metadata import target_metadata
from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.purchasing.models import (
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseReceipt,
    PurchaseReceiptLine,
)
from app.domains.purchasing.schemas import (
    PurchaseOrderCreate,
    PurchaseReceiptCreate,
)
from app.domains.purchasing.service import (
    PurchaseReceiptRecord,
    PurchasingConflict,
    PurchasingService,
)


def test_purchasing_tables_and_money_conventions_are_registered() -> None:
    expected = {
        "purchase_orders",
        "purchase_order_lines",
        "purchase_receipts",
        "purchase_receipt_lines",
    }
    assert target_metadata is Base.metadata
    assert expected <= set(target_metadata.tables)
    for model in (PurchaseOrder, PurchaseOrderLine, PurchaseReceipt, PurchaseReceiptLine):
        assert model.__table__.c.tenant_id.nullable is False
        assert model.__table__.c.created_at.type.timezone is True
    for column in (PurchaseOrder.__table__.c.subtotal, PurchaseOrderLine.__table__.c.unit_cost):
        assert isinstance(column.type, Numeric)
        assert (column.type.precision, column.type.scale) == (18, 2)


def test_purchasing_constraints_protect_snapshots_and_idempotency() -> None:
    order_constraints = {constraint.name for constraint in PurchaseOrder.__table__.constraints}
    receipt_constraints = {constraint.name for constraint in PurchaseReceipt.__table__.constraints}
    line_constraints = {constraint.name for constraint in PurchaseReceiptLine.__table__.constraints}

    assert "uq_purchase_orders_tenant_number" in order_constraints
    assert "uq_purchase_receipts_idempotency" in receipt_constraints
    assert "uq_purchase_receipt_lines_receipt_order_line" in line_constraints
    assert PurchaseOrderLine.__table__.c.product_name_snapshot.nullable is False
    assert PurchaseOrderLine.__table__.c.unit_cost.nullable is False


def test_purchasing_inputs_preserve_decimal_costs_and_reject_duplicate_products() -> None:
    product_id = uuid4()
    line = PurchaseOrderCreate.model_validate(
        {
            "supplier_id": str(uuid4()),
            "lines": [{"product_id": str(product_id), "quantity": 3, "unit_cost": "12.34"}],
        }
    ).lines[0]
    assert line.unit_cost == Decimal("12.34")

    with pytest.raises(ValidationError, match="only once"):
        PurchaseOrderCreate(
            supplier_id=uuid4(),
            lines=[
                {"product_id": product_id, "quantity": 1, "unit_cost": "1.00"},
                {"product_id": product_id, "quantity": 2, "unit_cost": "1.00"},
            ],
        )


def test_receiving_input_requires_complete_batch_details() -> None:
    with pytest.raises(ValidationError, match="existing batch"):
        PurchaseReceiptCreate(
            purchase_order_line_id=uuid4(),
            warehouse_id=uuid4(),
            location_id=uuid4(),
            quantity=4,
            idempotency_key="receipt-key-1",
        )

    existing_batch = PurchaseReceiptCreate(
        purchase_order_line_id=uuid4(),
        warehouse_id=uuid4(),
        location_id=uuid4(),
        quantity=4,
        batch_id=uuid4(),
        idempotency_key="receipt-key-2",
    )
    assert existing_batch.batch_id is not None


@pytest.mark.anyio
async def test_purchase_order_lock_is_tenant_scoped() -> None:
    session = Mock()
    session.scalar = AsyncMock(return_value=PurchaseOrder())
    service = PurchasingService(session)

    await service._lock_order(uuid4(), uuid4())

    statement = session.scalar.await_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "purchase_orders.tenant_id" in sql
    assert "FOR UPDATE" in sql


@pytest.mark.anyio
async def test_purchase_and_receipt_numbers_use_atomic_postgres_counters() -> None:
    session = Mock()
    result = Mock(scalar_one=Mock(return_value=9))
    session.execute = AsyncMock(return_value=result)
    service = PurchasingService(session)

    number = await service._next_number(uuid4(), "purchase_order", "PO")

    statement = session.execute.await_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert number.endswith("-000009")
    assert "ON CONFLICT" in sql
    assert "next_value" in sql


@pytest.mark.anyio
async def test_duplicate_receipt_key_returns_existing_receipt() -> None:
    tenant_id = uuid4()
    order_id = uuid4()
    existing = Mock(id=uuid4(), purchase_order_id=order_id)
    session = Mock()
    session.scalar = AsyncMock(return_value=existing)
    service = PurchasingService(session, actor_user_id=uuid4())
    service._lock_order = AsyncMock(return_value=Mock(id=order_id))
    service.get_receipt = AsyncMock(return_value=PurchaseReceiptRecord(existing, []))

    result = await service.receive_order(
        tenant_id,
        order_id,
        PurchaseReceiptCreate(
            purchase_order_line_id=uuid4(),
            warehouse_id=uuid4(),
            location_id=uuid4(),
            quantity=1,
            batch_id=uuid4(),
            idempotency_key="duplicate-key",
        ),
    )

    assert result.receipt is existing
    service.get_receipt.assert_awaited_once_with(tenant_id, existing.id)


@pytest.mark.anyio
async def test_receipt_rejects_quantity_above_locked_line_remaining() -> None:
    tenant_id = uuid4()
    order_id = uuid4()
    line = Mock(id=uuid4(), ordered_quantity=10, product_id=uuid4())
    order = Mock(id=order_id, status="approved")
    session = Mock()
    session.scalar = AsyncMock(side_effect=[None, line])
    service = PurchasingService(session, actor_user_id=uuid4())
    service._lock_order = AsyncMock(return_value=order)
    service._received_for_line = AsyncMock(return_value=7)

    with pytest.raises(PurchasingConflict, match="remaining ordered quantity of 3"):
        await service.receive_order(
            tenant_id,
            order_id,
            PurchaseReceiptCreate(
                purchase_order_line_id=line.id,
                warehouse_id=uuid4(),
                location_id=uuid4(),
                quantity=4,
                batch_id=uuid4(),
                idempotency_key="over-receipt-key",
            ),
        )

    session.add.assert_not_called()


def test_purchasing_defaults_are_utc_and_audit_actions_are_explicit() -> None:
    now = utc_now()
    order = PurchaseOrder(
        tenant_id=uuid4(),
        po_number="PO-2026-000001",
        supplier_id=uuid4(),
        currency_code="DZD",
        subtotal=Decimal("12.34"),
        created_by=uuid4(),
        created_at=now,
        updated_at=now,
    )
    assert order.created_at.tzinfo == UTC
    assert order.updated_at.tzinfo == UTC
    assert AuditActionCode.PURCHASE_ORDER_APPROVED.value == "purchase_order.approved"
    assert AuditActionCode.PURCHASE_RECEIPT_CREATED.value == "purchase_receipt.created"
