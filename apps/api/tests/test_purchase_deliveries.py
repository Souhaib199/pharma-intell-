"""Ordering from a supplier and receiving the delivery, against real PostgreSQL.

Two rules matter here and both are about money and stock moving without a
second pair of eyes or half way: nobody approves the order they raised, and
a delivery note is received whole or not at all.
"""

import os
from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from botocore.exceptions import ClientError
from pydantic import ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

import app.db.metadata  # noqa: F401  (registers every model)
from app.db.session import create_db_engine, create_session_factory
from app.db.tenancy import tenant_scope
from app.domains.catalog.models import Product, ProductStatus, ProductSupplier, Supplier
from app.domains.inventory.models import (
    Batch,
    LocationStatus,
    LocationType,
    StockLocation,
    Warehouse,
    WarehouseStatus,
)
from app.domains.purchasing.models import PurchaseReceipt
from app.domains.purchasing.schemas import PurchaseDeliveryCreate, PurchaseOrderCreate
from app.domains.purchasing.service import (
    PurchaseOrderSelfApproval,
    PurchasingConflict,
    PurchasingService,
)
from app.domains.users.models import User
from app.services.document_storage import DocumentStorageUnavailable, S3CompatibleStorage

DATABASE_URL = os.environ.get("DATABASE_URL", "")
POSTGRES = DATABASE_URL.startswith(("postgresql://", "postgresql+"))
needs_postgres = pytest.mark.skipif(not POSTGRES, reason="requires a live PostgreSQL")


@pytest.fixture
async def session():
    engine = create_db_engine(DATABASE_URL)
    factory = create_session_factory(engine)
    async with factory() as s:
        yield s
        await s.rollback()
    await engine.dispose()


@pytest.fixture
async def tenant(session: AsyncSession):
    tenant_id = uuid4()
    await session.execute(
        text(
            "insert into tenants (id, legal_name, display_name, slug, status, "
            "country_code, default_currency_code, default_timezone, "
            "created_at, updated_at) "
            "values (:id, :name, :name, :slug, 'active', 'DZ', 'DZD', "
            "'Africa/Algiers', now(), now())"
        ),
        {"id": tenant_id, "name": f"Buy {tenant_id.hex[:6]}", "slug": f"buy-{tenant_id.hex[:8]}"},
    )
    await session.flush()
    async with tenant_scope(session, tenant_id):
        yield tenant_id


async def _user(session: AsyncSession, tenant, first_name: str):
    handle = uuid4().hex[:8]
    user = User(
        tenant_id=tenant,
        email=f"{handle}@atpharm.dz",
        normalized_email=f"{handle}@atpharm.dz",
        first_name=first_name,
        last_name="Test",
    )
    session.add(user)
    await session.flush()
    return user.id


async def _setting(session: AsyncSession, tenant):
    warehouse = Warehouse(
        tenant_id=tenant,
        warehouse_code=f"W{uuid4().hex[:6].upper()}",
        name="Dépôt test",
        status=WarehouseStatus.ACTIVE.value,
        country_code="DZ",
    )
    session.add(warehouse)
    await session.flush()
    location = StockLocation(
        tenant_id=tenant,
        warehouse_id=warehouse.id,
        location_code=f"A01-{uuid4().hex[:4].upper()}",
        name="A-01",
        location_type=LocationType.STORAGE.value,
        status=LocationStatus.ACTIVE.value,
        temperature_class="ambient",
    )
    supplier = Supplier(
        tenant_id=tenant, supplier_code=f"S{uuid4().hex[:6].upper()}", legal_name="TEST"
    )
    products = [
        Product(
            tenant_id=tenant,
            product_code=f"P{uuid4().hex[:8].upper()}",
            commercial_name=name,
            category="medicine",
            storage_class="ambient",
            status=ProductStatus.ACTIVE.value,
        )
        for name in ("Produit test A", "Produit test B")
    ]
    session.add_all([location, supplier, *products])
    await session.flush()
    session.add_all(
        ProductSupplier(tenant_id=tenant, product_id=product.id, supplier_id=supplier.id)
        for product in products
    )
    await session.flush()
    return warehouse, location, supplier, products


def _delivery(warehouse, location, lines, key=None):
    return PurchaseDeliveryCreate(
        warehouse_id=warehouse.id,
        location_id=location.id,
        supplier_document_reference="BL-TEST-0001",
        idempotency_key=key or uuid4().hex,
        lines=[
            {
                "purchase_order_line_id": line_id,
                "quantity": quantity,
                "batch_number": f"LOT-{uuid4().hex[:6]}",
                "expiry_date": date.today() + timedelta(days=500),
            }
            for line_id, quantity in lines
        ],
    )


@needs_postgres
@pytest.mark.anyio
async def test_an_order_is_approved_by_someone_else_and_received_whole(session, tenant):
    raiser = await _user(session, tenant, "Comptable")
    owner = await _user(session, tenant, "Owner")
    warehouse, location, supplier, (first, second) = await _setting(session, tenant)
    buying = PurchasingService(session, actor_user_id=raiser)

    order = await buying.create_order(
        tenant,
        PurchaseOrderCreate(
            supplier_id=supplier.id,
            lines=[
                {"product_id": first.id, "quantity": 10, "unit_cost": "120.00"},
                {"product_id": second.id, "quantity": 5, "unit_cost": "80.50"},
            ],
        ),
    )
    order_id = order.order.id
    await buying.submit_order(tenant, order_id)

    with pytest.raises(PurchaseOrderSelfApproval):
        await buying.approve_order(tenant, order_id)

    approved = await PurchasingService(session, actor_user_id=owner).approve_order(tenant, order_id)
    assert approved.order.status == "approved"
    assert approved.order.approved_by == owner

    lines = {record.line.product_id: record.line.id for record in approved.lines}
    receipt = await buying.receive_delivery(
        tenant,
        order_id,
        _delivery(warehouse, location, [(lines[first.id], 10), (lines[second.id], 3)], "k-one-00"),
    )
    assert len(receipt.lines) == 2
    batches = (
        await session.scalars(
            select(Batch).where(Batch.id.in_([line.batch_id for line in receipt.lines]))
        )
    ).all()
    assert {batch.quality_status for batch in batches} == {"quarantined"}
    after = await buying.get_order(tenant, order_id)
    assert after.order.status == "partially_received"

    # The same delivery sent twice is one delivery.
    again = await buying.receive_delivery(
        tenant,
        order_id,
        _delivery(warehouse, location, [(lines[first.id], 10), (lines[second.id], 3)], "k-one-00"),
    )
    assert again.receipt.id == receipt.receipt.id

    # One refused line refuses the note: the line for B must not move.
    receipts_before = await session.scalar(select(func.count()).select_from(PurchaseReceipt))
    with pytest.raises(PurchasingConflict, match="remaining"):
        async with session.begin_nested():
            await buying.receive_delivery(
                tenant,
                order_id,
                _delivery(warehouse, location, [(lines[first.id], 1), (lines[second.id], 2)]),
            )
    assert await session.scalar(select(func.count()).select_from(PurchaseReceipt)) == (
        receipts_before
    )

    await buying.receive_delivery(
        tenant, order_id, _delivery(warehouse, location, [(lines[second.id], 2)])
    )
    done = await buying.get_order(tenant, order_id)
    assert done.order.status == "received"
    assert sum(line.received_quantity for line in done.lines) == 15
    assert done.order.subtotal == Decimal("1602.50")


def test_a_delivery_names_each_order_line_once_with_a_lot_and_expiry():
    line_id = uuid4()
    base = {
        "warehouse_id": str(uuid4()),
        "location_id": str(uuid4()),
        "idempotency_key": "abcdefgh",
    }
    entry = {
        "purchase_order_line_id": str(line_id),
        "quantity": 1,
        "batch_number": "LOT-1",
        "expiry_date": "2028-01-01",
    }
    with pytest.raises(ValidationError, match="only once"):
        PurchaseDeliveryCreate.model_validate({**base, "lines": [entry, entry]})
    with pytest.raises(ValidationError):
        PurchaseDeliveryCreate.model_validate(
            {**base, "lines": [{k: v for k, v in entry.items() if k != "expiry_date"}]}
        )
    with pytest.raises(ValidationError, match="after expiry"):
        PurchaseDeliveryCreate.model_validate(
            {**base, "lines": [{**entry, "manufacture_date": "2029-01-01"}]}
        )


class _RefusingClient:
    def put_object(self, **_):
        raise ClientError(
            {"Error": {"Code": "InvalidAccessKeyId", "Message": "Malformed Access Key Id"}},
            "PutObject",
        )


class _Settings:
    document_storage_s3_bucket = "medixos-documents"
    document_storage_max_bytes = 1_000_000


@pytest.mark.anyio
async def test_a_refused_upload_names_the_store_reason():
    storage = S3CompatibleStorage(_Settings(), client=_RefusingClient())
    with pytest.raises(DocumentStorageUnavailable, match="InvalidAccessKeyId Malformed"):
        await storage.store(uuid4(), "certificate.pdf", "application/pdf", b"%PDF-1.4 test")


def test_refusals_reach_the_screen_with_their_own_code():
    from app.api.v1.purchasing import _raise_purchasing_error
    from app.core.errors import ApplicationError
    from app.domains.inventory.service import InventoryConflict

    with pytest.raises(ApplicationError) as self_approval:
        _raise_purchasing_error(PurchaseOrderSelfApproval("no"))
    assert self_approval.value.code == "purchase_order_self_approval"
    assert self_approval.value.status_code == 409

    with pytest.raises(ApplicationError) as inventory:
        _raise_purchasing_error(InventoryConflict("Stock operations require an active warehouse."))
    assert inventory.value.code == "conflict"
