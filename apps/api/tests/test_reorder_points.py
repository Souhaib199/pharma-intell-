"""Reorder points: a depot is told when what it can still sell runs low.

Built on the order pipeline's depot. Its own lot of 240 is received but not
released, so it is not cover; each test releases what it needs.
"""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.domains.actions.models import Action
from app.domains.actions.service import ActionService
from app.domains.actions.sweeps import run_detection_sweeps
from app.domains.actions.triggers import ActionTrigger
from app.domains.catalog.models import Supplier
from app.domains.inventory.reorder import ReorderNotFound, ReorderService, statuses
from app.domains.inventory.schemas import ReorderPointSet
from app.domains.purchasing.models import PurchaseOrder, PurchaseOrderLine
from tests import test_order_pipeline as pipeline
from tests.test_near_expiry import _lot, _second_depot
from tests.test_order_pipeline import POSTGRES, Depot

session = pipeline.session
tenant = pipeline.tenant
actor = pipeline.actor
depot = pipeline.depot

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(not POSTGRES, reason="requires a live PostgreSQL"),
]

TODAY = date.today()


async def _point(depot: Depot, point: int, *, quantity: int | None = None, warehouse=None):
    return await ReorderService(depot.session, actor_user_id=depot.actor).set_point(
        depot.tenant,
        product_id=depot.product.id,
        warehouse_id=(warehouse or depot.warehouse).id,
        reorder_point=point,
        reorder_quantity=quantity,
    )


async def _status(depot: Depot):
    rows = await statuses(depot.session, depot.tenant, TODAY, warehouse_id=depot.warehouse.id)
    return next(row for row in rows if row.product_id == depot.product.id)


async def _raised(depot: Depot) -> list[Action]:
    return list(
        await depot.session.scalars(
            select(Action).where(
                Action.tenant_id == depot.tenant,
                Action.trigger_code == ActionTrigger.REORDER_POINT_BREACHED.value,
            )
        )
    )


async def _sweep(depot: Depot):
    return await run_detection_sweeps(
        depot.session, depot.tenant, ActionService(depot.session), TODAY
    )


async def test_a_product_with_no_reorder_point_is_not_watched(depot) -> None:
    counts = await _sweep(depot)
    assert counts.reorder_points_breached == 0
    assert await statuses(depot.session, depot.tenant, TODAY) == []


async def test_stock_at_or_below_the_point_raises_one_action(depot) -> None:
    await _lot(depot, days=400, quantity=50)
    await _point(depot, 50, quantity=200)
    status = await _status(depot)
    assert (status.available, status.breached) == (50, True)

    first, second = await _sweep(depot), await _sweep(depot)
    assert (first.reorder_points_breached, second.reorder_points_breached) == (1, 0)
    raised = await _raised(depot)
    assert len(raised) == 1
    assert "50 en stock" in raised[0].title
    assert "Quantité habituelle à commander : 200" in raised[0].description


async def test_stock_above_the_point_is_left_alone(depot) -> None:
    await _lot(depot, days=400, quantity=51)
    await _point(depot, 50)
    assert not (await _status(depot)).breached
    assert (await _sweep(depot)).reorder_points_breached == 0


async def test_unreleased_stock_is_not_cover(depot) -> None:
    # The depot's own 240 are still in quarantine status.
    await _point(depot, 10)
    assert (await _status(depot)).available == 0
    assert (await _status(depot)).breached


async def test_reserved_stock_is_not_cover(depot) -> None:
    await _lot(depot, days=400, quantity=100)
    await _point(depot, 80)
    assert not (await _status(depot)).breached
    record = await depot.order(30)
    await depot.orders.submit_order(depot.tenant, record.order.id)
    await depot.orders.confirm_order(depot.tenant, record.order.id)
    await depot.orders.allocate_order(depot.tenant, record.order.id)
    status = await _status(depot)
    assert (status.available, status.breached) == (70, True)


async def test_another_depots_stock_does_not_count(depot) -> None:
    oran = await _second_depot(depot)
    await _lot(depot, days=400, quantity=500, location=oran)
    await _point(depot, 10)
    assert (await _status(depot)).available == 0


async def test_open_purchase_orders_are_shown_but_not_counted(depot) -> None:
    supplier = Supplier(
        tenant_id=depot.tenant,
        supplier_code=f"S{uuid4().hex[:6].upper()}",
        legal_name="Laboratoire fictif",
        country_code="DZ",
    )
    depot.session.add(supplier)
    await depot.session.flush()
    order = PurchaseOrder(
        tenant_id=depot.tenant,
        po_number=f"PO-{uuid4().hex[:8].upper()}",
        supplier_id=supplier.id,
        status="approved",
        currency_code="DZD",
        subtotal=Decimal("150000.00"),
        created_by=depot.actor,
        submitted_at=datetime.now(UTC),
        approved_at=datetime.now(UTC),
    )
    depot.session.add(order)
    await depot.session.flush()
    depot.session.add(
        PurchaseOrderLine(
            tenant_id=depot.tenant,
            purchase_order_id=order.id,
            product_id=depot.product.id,
            supplier_id=supplier.id,
            product_code_snapshot=depot.product.product_code,
            product_name_snapshot=depot.product.commercial_name,
            ordered_quantity=100,
            unit_cost=Decimal("1500.00"),
            line_subtotal=Decimal("150000.00"),
        )
    )
    await depot.session.flush()
    await _point(depot, 10)
    status = await _status(depot)
    assert (status.on_order, status.available, status.breached) == (100, 0, True)
    await _sweep(depot)
    assert "tous dépôts) : 100" in (await _raised(depot))[0].description


async def test_setting_a_point_again_updates_it_and_it_can_be_removed(depot) -> None:
    first = await _point(depot, 10)
    second = await _point(depot, 25, quantity=60)
    assert first.id == second.id
    assert (second.reorder_point, second.reorder_quantity) == (25, 60)
    service = ReorderService(depot.session, actor_user_id=depot.actor)
    await service.remove_point(depot.tenant, second.id)
    assert await statuses(depot.session, depot.tenant, TODAY) == []
    with pytest.raises(ReorderNotFound):
        await service.remove_point(depot.tenant, second.id)


async def test_a_point_for_an_unknown_product_is_refused(depot) -> None:
    with pytest.raises(ReorderNotFound):
        await ReorderService(depot.session, actor_user_id=depot.actor).set_point(
            depot.tenant,
            product_id=uuid4(),
            warehouse_id=depot.warehouse.id,
            reorder_point=5,
            reorder_quantity=None,
        )


def test_reorder_figures_must_make_sense() -> None:
    with pytest.raises(ValueError):
        ReorderPointSet(product_id=uuid4(), warehouse_id=uuid4(), reorder_point=-1)
    with pytest.raises(ValueError):
        ReorderPointSet(
            product_id=uuid4(), warehouse_id=uuid4(), reorder_point=5, reorder_quantity=0
        )
