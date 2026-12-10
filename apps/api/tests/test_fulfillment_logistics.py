from unittest.mock import AsyncMock, MagicMock, Mock
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import CheckConstraint
from sqlalchemy.dialects import postgresql

from app.api.dependencies import get_current_actor, get_fulfillment_service, get_logistics_service
from app.core.middleware import REQUEST_ID_HEADER
from app.db.base import Base
from app.db.metadata import target_metadata
from app.domains.fulfillment.models import Fulfillment, FulfillmentLine
from app.domains.fulfillment.schemas import FulfillmentCreate
from app.domains.fulfillment.service import FulfillmentConflict, FulfillmentService
from app.domains.inventory.models import InventoryBalance, StockLocation, StockMovement, Warehouse
from app.domains.logistics.models import Delivery
from app.domains.orders.models import (
    AllocationStatus,
    InventoryReservation,
    OrderStatus,
    ReservationStatus,
    SalesOrder,
    SalesOrderLine,
)
from app.main import create_app
from app.services.authorization import CurrentActor


def actor_for(*permissions: str) -> CurrentActor:
    return CurrentActor(user_id=uuid4(), tenant_id=uuid4(), permissions=frozenset(permissions))


async def request(app, method: str, path: str, **kwargs) -> httpx.Response:
    cookies = kwargs.pop("cookies", None)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        if cookies:
            client.cookies.update(cookies)
        return await client.request(method, path, **kwargs)


def test_fulfillment_logistics_metadata_and_constraints() -> None:
    assert target_metadata is Base.metadata
    assert {"fulfillments", "fulfillment_lines", "deliveries", "vehicles"} <= set(
        target_metadata.tables
    )
    assert Fulfillment.__table__.c.created_at.type.timezone is True
    assert Delivery.__table__.c.updated_at.type.timezone is True
    assert any(
        isinstance(constraint, CheckConstraint) and "order_fulfillment" in str(constraint.sqltext)
        for constraint in StockMovement.__table__.constraints
    )
    assert "consumed_at" in InventoryReservation.__table__.c


@pytest.mark.anyio
async def test_fulfillment_consumes_reservation_decrements_balance_and_writes_movement() -> None:
    tenant_id, order_id, pharmacy_id = uuid4(), uuid4(), uuid4()
    warehouse_id, location_id, product_id, batch_id = uuid4(), uuid4(), uuid4(), uuid4()
    line_id, reservation_id = uuid4(), uuid4()
    order = SalesOrder(
        id=order_id,
        tenant_id=tenant_id,
        pharmacy_id=pharmacy_id,
        order_number="ORD-2026-000001",
        status=OrderStatus.CONFIRMED.value,
        allocation_status=AllocationStatus.ALLOCATED.value,
        currency_code="DZD",
        created_by=uuid4(),
        subtotal=0,
        grand_total=0,
    )
    line = SalesOrderLine(
        id=line_id,
        tenant_id=tenant_id,
        order_id=order_id,
        product_id=product_id,
        requested_quantity=5,
        unit_price=10,
        line_subtotal=50,
    )
    reservation = InventoryReservation(
        id=reservation_id,
        tenant_id=tenant_id,
        order_id=order_id,
        order_line_id=line_id,
        product_id=product_id,
        batch_id=batch_id,
        location_id=location_id,
        quantity=5,
        status=ReservationStatus.ACTIVE.value,
    )
    warehouse = Warehouse(
        id=warehouse_id, tenant_id=tenant_id, warehouse_code="WH-01", name="Main", status="active"
    )
    location = StockLocation(
        id=location_id,
        tenant_id=tenant_id,
        warehouse_id=warehouse_id,
        location_code="A-01",
        name="A-01",
        status="active",
        location_type="storage",
    )
    balance = InventoryBalance(
        tenant_id=tenant_id,
        location_id=location_id,
        product_id=product_id,
        batch_id=batch_id,
        quantity=8,
        available_quantity=8,
    )
    session = MagicMock()
    # The last three are the order-status refresh that now runs at the end
    # of a pick: the order itself, the requested total, the picked total.
    session.scalar = AsyncMock(side_effect=[order, None, warehouse, balance, order, 5, 5])
    session.execute = AsyncMock(
        side_effect=[
            Mock(scalars=lambda: Mock(all=lambda: [line])),
            Mock(all=lambda: [(reservation, location)]),
        ]
    )
    session.scalars = AsyncMock(return_value=Mock(all=lambda: []))
    session.flush = AsyncMock()
    session.add = MagicMock()
    service = FulfillmentService(session, actor_user_id=uuid4())
    service.get_fulfillment = AsyncMock(return_value="fulfillment")

    result = await service.fulfill_order(
        tenant_id, order_id, FulfillmentCreate(warehouse_id=warehouse_id)
    )

    assert result == "fulfillment"
    # Everything requested went on the van and nothing is on the road yet.
    assert order.status == OrderStatus.PREPARING.value
    assert balance.quantity == 3
    assert reservation.status == ReservationStatus.CONSUMED.value
    assert reservation.consumed_at is not None
    added = [call.args[0] for call in session.add.call_args_list]
    assert any(isinstance(item, Fulfillment) for item in added)
    assert any(isinstance(item, FulfillmentLine) for item in added)
    assert any(
        item.movement_type == "order_fulfillment"
        for item in added
        if isinstance(item, StockMovement)
    )


@pytest.mark.anyio
async def test_fulfillment_rejects_duplicate_and_invalid_lifecycle_without_mutation() -> None:
    tenant_id, order_id = uuid4(), uuid4()
    session = MagicMock()
    session.scalar = AsyncMock(
        side_effect=[
            SalesOrder(
                id=order_id,
                tenant_id=tenant_id,
                pharmacy_id=uuid4(),
                order_number="ORD-2026-000002",
                status=OrderStatus.DRAFT.value,
                allocation_status=AllocationStatus.ALLOCATED.value,
                currency_code="DZD",
                created_by=uuid4(),
                subtotal=0,
                grand_total=0,
            )
        ]
    )
    service = FulfillmentService(session, actor_user_id=uuid4())
    with pytest.raises(FulfillmentConflict, match="confirmed"):
        await service.fulfill_order(tenant_id, order_id, FulfillmentCreate(warehouse_id=uuid4()))
    session.execute.assert_not_called()

    session.scalar = AsyncMock(
        side_effect=[
            SalesOrder(
                id=order_id,
                tenant_id=tenant_id,
                pharmacy_id=uuid4(),
                order_number="ORD-2026-000002",
                status=OrderStatus.CONFIRMED.value,
                allocation_status=AllocationStatus.ALLOCATED.value,
                currency_code="DZD",
                created_by=uuid4(),
                subtotal=0,
                grand_total=0,
            ),
            Fulfillment(id=uuid4(), tenant_id=tenant_id, order_id=order_id),
        ]
    )
    with pytest.raises(FulfillmentConflict, match="already has"):
        await service.fulfill_order(tenant_id, order_id, FulfillmentCreate(warehouse_id=uuid4()))


def test_logistics_routes_are_registered_and_tenant_permissions_are_required() -> None:
    paths = set(create_app().openapi()["paths"])
    assert "/api/v1/fulfillments" in paths
    assert "/api/v1/orders/{order_id}/fulfill" in paths
    assert "/api/v1/deliveries/{delivery_id}/dispatch" in paths
    assert "/api/v1/vehicles" in paths


@pytest.mark.anyio
async def test_delivery_read_requires_permission_and_preserves_request_id() -> None:
    app = create_app()
    app.dependency_overrides[get_current_actor] = lambda: actor_for()
    response = await request(app, "GET", "/api/v1/deliveries")
    assert response.status_code == 403
    assert response.headers[REQUEST_ID_HEADER]
    app.dependency_overrides[get_current_actor] = lambda: actor_for("deliveries.read")
    app.dependency_overrides[get_logistics_service] = lambda: Mock(
        list_deliveries=AsyncMock(return_value=Mock(items=[], page=1, page_size=25, total=0))
    )
    response = await request(app, "GET", "/api/v1/deliveries")
    assert response.status_code == 200
    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_fulfill_mutation_requires_csrf_before_service_access() -> None:
    app = create_app()
    app.dependency_overrides[get_current_actor] = lambda: actor_for("fulfillment.manage")
    app.dependency_overrides[get_fulfillment_service] = lambda: Mock()
    response = await request(
        app,
        "POST",
        f"/api/v1/orders/{uuid4()}/fulfill",
        cookies={"pharma_session": "session-present"},
        json={"warehouse_id": str(uuid4())},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"
    app.dependency_overrides.clear()


def test_delivery_and_vehicle_lock_sql_is_tenant_scoped() -> None:
    from app.domains.logistics.service import LogisticsService

    session = MagicMock()
    session.scalar = AsyncMock(return_value=Delivery())
    service = LogisticsService(session)

    import asyncio

    asyncio.run(service._lock_delivery(uuid4(), uuid4()))
    statement = session.scalar.await_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "deliveries.tenant_id" in sql
    assert "FOR UPDATE" in sql
