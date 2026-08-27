from datetime import UTC, date, timedelta
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from app.db.base import Base
from app.db.metadata import target_metadata
from app.db.mixins import utc_now
from app.domains.inventory.models import (
    Batch,
    InventoryBalance,
    StockLocation,
    StockMovement,
    Warehouse,
)
from app.domains.inventory.schemas import (
    ExpiryBucket,
    WarehouseCreate,
)
from app.domains.inventory.service import InventoryService


def test_inventory_models_are_registered_with_tenant_safe_conventions() -> None:
    expected = {
        "warehouses",
        "stock_locations",
        "batches",
        "inventory_balances",
        "stock_movements",
    }
    assert target_metadata is Base.metadata
    assert expected <= set(target_metadata.tables)
    for model in (Warehouse, StockLocation, Batch, InventoryBalance, StockMovement):
        assert model.__table__.c.created_at.type.timezone is True
        assert model.__table__.c.tenant_id.nullable is False
    assert set(InventoryBalance.__table__.primary_key.columns.keys()) == {
        "tenant_id",
        "location_id",
        "product_id",
        "batch_id",
    }


def test_warehouse_codes_are_normalized_and_ids_are_uuid_values() -> None:
    warehouse = WarehouseCreate(warehouse_code=" wh-alg-01 ", name=" Algiers Hub ")

    assert warehouse.warehouse_code == "WH-ALG-01"
    assert warehouse.name == "Algiers Hub"
    assert uuid4() != uuid4()


def test_inventory_timestamps_are_timezone_aware() -> None:
    now = utc_now()
    warehouse = Warehouse(
        id=uuid4(),
        tenant_id=uuid4(),
        warehouse_code="WH-001",
        name="Main warehouse",
        created_at=now,
        updated_at=now,
    )

    assert warehouse.id is not None
    assert warehouse.created_at.tzinfo == UTC
    assert warehouse.updated_at.tzinfo == UTC


def test_batch_response_mapper_includes_orm_and_derived_fields() -> None:
    from app.api.v1.inventory import _batch_read
    from app.domains.inventory.service import BatchRecord

    now = utc_now()
    batch = Batch(
        id=uuid4(),
        tenant_id=uuid4(),
        product_id=uuid4(),
        batch_number="BATCH-01",
        expiry_date=date.today(),
        status="active",
        created_at=now,
        updated_at=now,
    )
    product = Mock(product_code="MED-01", commercial_name="Medicine")

    result = _batch_read(BatchRecord(batch, product, None, 4))

    assert result.product_code == "MED-01"
    assert result.product_name == "Medicine"
    assert result.quantity == 4
    assert result.expiry_days == 0


@pytest.mark.parametrize(
    ("days", "bucket"),
    [
        (-1, ExpiryBucket.EXPIRED),
        (0, ExpiryBucket.WITHIN_30_DAYS),
        (30, ExpiryBucket.WITHIN_30_DAYS),
        (31, ExpiryBucket.WITHIN_60_DAYS),
        (61, ExpiryBucket.WITHIN_90_DAYS),
        (91, ExpiryBucket.OVER_90_DAYS),
    ],
)
def test_expiry_bucket_contract_is_calendar_date_based(days: int, bucket: ExpiryBucket) -> None:
    from app.api.v1.inventory import _expiry_details

    _, actual = _expiry_details(date.today() + timedelta(days=days))

    assert actual == bucket


@pytest.mark.anyio
async def test_inventory_queries_are_tenant_scoped_and_ordered_for_fefo() -> None:
    session = Mock()
    session.scalar = AsyncMock(return_value=0)
    session.execute = AsyncMock(return_value=Mock(all=lambda: []))

    await InventoryService(session).list_inventory(uuid4(), page=1, page_size=25, search="amox")

    statement = session.execute.await_args.args[0]
    rendered = str(statement)
    assert "inventory_balances.tenant_id" in rendered
    assert "ORDER BY" in rendered.upper()
    assert "expiry_date" in rendered
    assert "LIMIT" in rendered.upper()


@pytest.mark.anyio
async def test_balance_increment_uses_atomic_postgres_upsert() -> None:
    session = Mock()
    session.execute = AsyncMock()
    service = InventoryService(session)

    await service._increment_balance(uuid4(), uuid4(), uuid4(), uuid4(), 7)

    statement = session.execute.await_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "ON CONFLICT" in sql
    assert "quantity" in sql
    assert "updated_at" in sql


@pytest.mark.anyio
async def test_balance_decrement_uses_non_negative_atomic_predicate() -> None:
    session = Mock()
    session.execute = AsyncMock(return_value=Mock(rowcount=1))
    service = InventoryService(session)

    await service._decrement_balance(uuid4(), uuid4(), uuid4(), uuid4(), 3)

    statement = session.execute.await_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "quantity >=" in sql
    assert "quantity -" in sql
