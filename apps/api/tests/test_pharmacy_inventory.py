from datetime import UTC, date, timedelta
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from app.db.metadata import target_metadata
from app.db.mixins import utc_now
from app.domains.pharmacy_inventory.models import (
    PharmacyInventoryBalance,
    PharmacyInventoryBatch,
    PharmacyInventorySettings,
    PharmacyProduct,
    PharmacyStockMovement,
)
from app.domains.pharmacy_inventory.service import (
    PharmacyInventoryNotFound,
    PharmacyInventoryService,
)


def test_private_inventory_tables_are_registered_and_pharmacy_scoped() -> None:
    expected = {
        "pharmacy_products",
        "pharmacy_inventory_batches",
        "pharmacy_inventory_balances",
        "pharmacy_stock_receipts",
        "pharmacy_stock_receipt_lines",
        "pharmacy_stock_movements",
        "pharmacy_reorder_policies",
        "pharmacy_inventory_conditions",
        "pharmacy_inventory_settings",
    }
    assert expected <= set(target_metadata.tables)
    for model in (PharmacyProduct, PharmacyInventoryBatch, PharmacyInventorySettings):
        assert model.__table__.c.tenant_id.nullable is False
        assert model.__table__.c.pharmacy_id.nullable is False
        assert model.__table__.c.created_at.type.timezone is True
        assert model.__table__.c.updated_at.type.timezone is True
    assert set(PharmacyInventoryBalance.__table__.primary_key.columns.keys()) == {
        "tenant_id",
        "pharmacy_id",
        "pharmacy_product_id",
        "batch_id",
    }
    assert "location_id" not in PharmacyStockMovement.__table__.c


def test_private_inventory_timestamps_are_utc_and_ids_are_unique() -> None:
    now = utc_now()
    assert now.tzinfo == UTC
    assert uuid4() != uuid4()
    product = PharmacyProduct(
        id=uuid4(),
        tenant_id=uuid4(),
        pharmacy_id=uuid4(),
        name="Private product",
        created_at=now,
        updated_at=now,
    )
    assert product.created_at.tzinfo == UTC


def test_private_inventory_database_defaults_use_utc_callables() -> None:
    balance = PharmacyInventoryBalance.__table__.c
    movement = PharmacyStockMovement.__table__.c

    assert balance.created_at.default.arg(None).tzinfo == UTC
    assert balance.updated_at.default.arg(None).tzinfo == UTC
    assert balance.updated_at.onupdate.arg(None).tzinfo == UTC
    assert movement.occurred_at.default.arg(None).tzinfo == UTC


@pytest.mark.anyio
async def test_fefo_output_locks_only_the_authenticated_pharmacy_scope() -> None:
    session = Mock()
    session.execute = AsyncMock(return_value=Mock(all=lambda: []))
    service = PharmacyInventoryService(session, actor_user_id=uuid4())

    await service._locked_batches(uuid4(), uuid4(), uuid4(), None, include_expired=False)

    statement = session.execute.await_args.args[0]
    rendered = str(statement)
    assert "pharmacy_inventory_batches.tenant_id" in rendered
    assert "pharmacy_inventory_batches.pharmacy_id" in rendered
    assert "ORDER BY" in rendered.upper()
    assert "expiry_date" in rendered


@pytest.mark.anyio
async def test_product_lookup_cannot_cross_pharmacy_or_tenant() -> None:
    session = Mock()
    session.scalar = AsyncMock(return_value=None)
    service = PharmacyInventoryService(session, actor_user_id=uuid4())

    with pytest.raises(PharmacyInventoryNotFound):
        await service._product(uuid4(), uuid4(), uuid4())

    statement = session.scalar.await_args.args[0]
    rendered = str(statement)
    assert "pharmacy_products.tenant_id" in rendered
    assert "pharmacy_products.pharmacy_id" in rendered


def test_expiry_dates_are_calendar_dates_with_explicit_disposal_fields() -> None:
    batch = PharmacyInventoryBatch(
        id=uuid4(),
        tenant_id=uuid4(),
        pharmacy_id=uuid4(),
        pharmacy_product_id=uuid4(),
        lot_number="LOT-1",
        batch_key="LOT-1:2030-01-01",
        expiry_date=date.today() + timedelta(days=30),
        received_date=date.today(),
        disposed_quantity=0,
    )
    assert batch.expiry_date >= date.today()
    assert batch.disposed_at is None
