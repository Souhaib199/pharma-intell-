"""The catalogue's stock figures, against real PostgreSQL as the app role.

The product list says how many units of each product the company holds across
its depots, and how many of them are free to sell, without a request per row.
"""

from datetime import date, timedelta
from uuid import uuid4

import pytest

from app.domains.catalog.service import CatalogService
from app.domains.inventory.schemas import StockReceiptCreate
from app.domains.inventory.service import InventoryService
from tests import test_near_expiry as near
from tests import test_order_pipeline as pipeline
from tests.test_order_pipeline import POSTGRES

session = pipeline.session
tenant = pipeline.tenant
actor = pipeline.actor
depot = pipeline.depot

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(not POSTGRES, reason="requires a live PostgreSQL"),
]


async def test_product_list_totals_stock_across_every_depot(depot) -> None:
    catalog = CatalogService(depot.session)
    before = await catalog.get_product(depot.tenant, depot.product.id)
    assert before.stock_units == 240

    oran = await near._second_depot(depot)
    await InventoryService(depot.session, actor_user_id=depot.actor).receive_stock(
        depot.tenant,
        StockReceiptCreate(
            warehouse_id=oran.warehouse_id,
            location_id=oran.id,
            product_id=depot.product.id,
            quantity=60,
            batch_number=f"AMX-{uuid4().hex[:6].upper()}",
            expiry_date=date.today() + timedelta(days=400),
            reference="BL-TEST",
        ),
    )

    page = await catalog.list_products(depot.tenant, page=1, page_size=25)
    row = next(item for item in page.items if item.product.id == depot.product.id)
    assert row.stock_units == 300
    # A fresh lot waits for the pharmacist's release before it can be sold,
    # so it counts as held but not as free to sell.
    assert row.available_units == before.available_units
