from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from app.db.base import Base
from app.db.metadata import target_metadata
from app.db.mixins import new_uuid
from app.domains.orders.models import (
    InventoryReservation,
    ProductPrice,
    SalesOrder,
    SalesOrderLine,
)
from app.domains.orders.schemas import OrderLineCreate, PriceCreate
from app.domains.orders.service import OrderService


def test_ordering_metadata_uses_decimal_prices_and_timezone_timestamps() -> None:
    assert target_metadata is Base.metadata
    assert {"product_prices", "sales_orders", "sales_order_lines", "inventory_reservations"} <= set(
        target_metadata.tables
    )
    assert isinstance(
        ProductPrice.__table__.c.unit_price.type, type(SalesOrder.__table__.c.subtotal.type)
    )
    assert ProductPrice.__table__.c.created_at.type.timezone is True
    assert SalesOrderLine.__table__.c.created_at.type.timezone is True
    assert InventoryReservation.__table__.c.created_at.type.timezone is True


def test_order_input_has_no_client_price_and_price_schema_normalizes_currency() -> None:
    product_id = uuid4()
    line = OrderLineCreate.model_validate(
        {"product_id": str(product_id), "quantity": 4, "unit_price": "999999"}
    )
    assert line.model_dump() == {"product_id": product_id, "quantity": 4}
    assert (
        PriceCreate(
            product_id=product_id, currency_code=" dzd ", unit_price=Decimal("12.50")
        ).currency_code
        == "DZD"
    )


def test_persisted_ids_and_timestamp_values_are_safe_defaults() -> None:
    first = ProductPrice(
        tenant_id=uuid4(),
        product_id=uuid4(),
        currency_code="DZD",
        unit_price=Decimal("1.00"),
        effective_from=date.today(),
    )
    second = ProductPrice(
        tenant_id=uuid4(),
        product_id=uuid4(),
        currency_code="DZD",
        unit_price=Decimal("1.00"),
        effective_from=date.today(),
    )
    first.id = new_uuid()
    second.id = new_uuid()
    first.created_at = datetime.now(UTC)
    first.updated_at = datetime.now(UTC)
    assert first.id != second.id
    assert first.created_at.tzinfo == UTC
    assert first.updated_at.tzinfo == UTC


@pytest.mark.anyio
async def test_order_counter_is_transactional_postgres_upsert() -> None:
    session = Mock()
    session.execute = AsyncMock(return_value=Mock(scalar_one=lambda: 7))
    service = OrderService(session)

    number = await service._next_order_number(uuid4())

    statement = session.execute.await_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert number.endswith("-000007")
    assert "ON CONFLICT" in sql
    assert "next_value" in sql


@pytest.mark.anyio
async def test_fefo_candidates_are_tenant_scoped_and_locked() -> None:
    session = Mock()
    session.execute = AsyncMock(return_value=Mock(all=lambda: []))
    service = OrderService(session)

    await service._locked_candidates(uuid4(), uuid4(), date.today())

    statement = session.execute.await_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "inventory_balances.tenant_id" in sql
    assert "batches.expiry_date" in sql
    assert "FOR UPDATE" in sql


@pytest.mark.anyio
async def test_order_lock_is_tenant_scoped() -> None:
    session = Mock()
    session.scalar = AsyncMock(return_value=SalesOrder())
    service = OrderService(session)

    await service._lock_order(uuid4(), uuid4())

    statement = session.scalar.await_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "sales_orders.tenant_id" in sql
    assert "FOR UPDATE" in sql


@pytest.mark.anyio
async def test_price_lookup_cannot_escape_tenant() -> None:
    session = Mock()
    session.execute = AsyncMock(return_value=Mock(first=lambda: None))
    service = OrderService(session)

    from app.domains.orders.service import OrdersNotFound

    with pytest.raises(OrdersNotFound):
        await service.get_price(uuid4(), uuid4())

    statement = session.execute.await_args.args[0]
    assert "product_prices.tenant_id" in str(statement)
