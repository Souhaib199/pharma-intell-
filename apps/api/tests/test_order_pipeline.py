"""Order to doorstep: reserve, pick, load, deliver, prove it.

One test walks the whole chain and asserts what the stock does at each
step, because the failures that matter here are the ones where a step
succeeds and the stock does not move with it — an order marked delivered
while the boxes are still on the shelf, or a reservation that outlives the
order it was taken for.
"""

import os
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

import app.db.metadata  # noqa: F401  (registers every model)
from app.core.config import get_settings
from app.db.session import create_db_engine, create_session_factory
from app.db.tenancy import tenant_scope
from app.domains.actions.service import ActionService
from app.domains.catalog.models import Product, ProductStatus
from app.domains.documents.service import DocumentNotFound, DocumentService
from app.domains.fulfillment.models import FulfillmentStatus
from app.domains.fulfillment.schemas import FulfillmentCreate
from app.domains.fulfillment.service import FulfillmentService
from app.domains.inventory.models import (
    InventoryBalance,
    LocationStatus,
    LocationType,
    StockLocation,
    Warehouse,
    WarehouseStatus,
)
from app.domains.inventory.schemas import StockReceiptCreate
from app.domains.inventory.service import InventoryService
from app.domains.logistics.models import DeliveryStatus
from app.domains.logistics.proof_service import (
    CountedLine,
    DeliveryProofService,
    ProofConflict,
)
from app.domains.logistics.schemas import DeliveryCreate, VehicleCreate
from app.domains.logistics.service import LogisticsService
from app.domains.orders.models import (
    AllocationStatus,
    InventoryReservation,
    OrderStatus,
    ReservationStatus,
)
from app.domains.orders.schemas import OrderCreate, OrderLineCreate, PriceCreate
from app.domains.orders.service import InsufficientStock, OrderService
from app.domains.orders.sweep import release_stale_reservations
from app.domains.pharmacies.models import Pharmacy
from app.domains.quality.models import InspectionStatus, QualityInspection
from app.domains.quality.service import QualityService
from app.domains.receivables.schemas import InvoiceCreate, PaymentAllocationCreate, PaymentCreate
from app.domains.receivables.service import ReceivablesConflict, ReceivablesService
from app.domains.users.models import User

DATABASE_URL = os.environ.get("DATABASE_URL", "")
POSTGRES = DATABASE_URL.startswith(("postgresql://", "postgresql+"))

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(not POSTGRES, reason="requires a live PostgreSQL"),
]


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
        {"id": tenant_id, "name": f"Pipe {tenant_id.hex[:6]}", "slug": f"pipe-{tenant_id.hex[:8]}"},
    )
    await session.flush()
    async with tenant_scope(session, tenant_id):
        yield tenant_id


@pytest.fixture
async def actor(session: AsyncSession, tenant):
    handle = uuid4().hex[:8]
    user = User(
        tenant_id=tenant,
        email=f"desk-{handle}@atpharm.dz",
        normalized_email=f"desk-{handle}@atpharm.dz",
        first_name="Nadia",
        last_name="Chérif",
    )
    session.add(user)
    await session.flush()
    return user.id


class Depot:
    """Everything a sale needs standing behind it, built once per test."""

    def __init__(self, session, tenant, actor):
        self.session = session
        self.tenant = tenant
        self.actor = actor

    async def build(self, *, on_hand: int = 240, storage_class: str = "ambient"):
        self.warehouse = Warehouse(
            tenant_id=self.tenant,
            warehouse_code=f"W{uuid4().hex[:6].upper()}",
            name="Dépôt Alger",
            status=WarehouseStatus.ACTIVE.value,
            country_code="DZ",
        )
        self.session.add(self.warehouse)
        await self.session.flush()

        self.location = StockLocation(
            tenant_id=self.tenant,
            warehouse_id=self.warehouse.id,
            location_code=f"A03-{uuid4().hex[:4].upper()}",
            name="A-03",
            location_type=LocationType.STORAGE.value,
            status=LocationStatus.ACTIVE.value,
            temperature_class="ambient",
        )
        self.product = Product(
            tenant_id=self.tenant,
            product_code=f"P{uuid4().hex[:8].upper()}",
            commercial_name="Amoxicilline 500 mg",
            category="medicine",
            storage_class=storage_class,
            status=ProductStatus.ACTIVE.value,
        )
        self.pharmacy = Pharmacy(
            tenant_id=self.tenant,
            legal_name="Pharmacie Ibn Sina",
            customer_code=f"PH{uuid4().hex[:6].upper()}",
        )
        self.session.add_all([self.location, self.product, self.pharmacy])
        await self.session.flush()

        self.orders = OrderService(self.session, actor_user_id=self.actor)
        await self.orders.create_price(
            self.tenant,
            PriceCreate(
                product_id=self.product.id,
                currency_code="DZD",
                unit_price=Decimal("1840.00"),
                effective_from=date.today() - timedelta(days=1),
            ),
        )

        inventory = InventoryService(self.session, actor_user_id=self.actor)
        receipt = await inventory.receive_stock(
            self.tenant,
            StockReceiptCreate(
                warehouse_id=self.warehouse.id,
                location_id=self.location.id,
                product_id=self.product.id,
                quantity=on_hand,
                batch_number=f"AMX-{uuid4().hex[:6].upper()}",
                expiry_date=date.today() + timedelta(days=540),
                reference="BL-SAIDAL-2026-3318",
            ),
        )
        self.batch = receipt.balances[0].batch
        await self.session.flush()
        return self

    async def release(self):
        self.session.add(
            QualityInspection(
                tenant_id=self.tenant,
                batch_id=self.batch.id,
                product_id=self.product.id,
                test_type="identity",
                status=InspectionStatus.PASSED.value,
                test_date=datetime.now(UTC),
                created_by=self.actor,
            )
        )
        await self.session.flush()
        quality = QualityService(self.session, actor_user_id=self.actor, settings=get_settings())
        await quality.start_review(self.tenant, self.batch.id)
        await quality.release_batch(self.tenant, self.batch.id)

    async def order(self, quantity: int):
        return await self.orders.create_order(
            self.tenant,
            self.actor,
            OrderCreate(
                pharmacy_id=self.pharmacy.id,
                lines=[OrderLineCreate(product_id=self.product.id, quantity=quantity)],
            ),
        )

    async def balance(self) -> InventoryBalance:
        return await self.session.scalar(
            select(InventoryBalance).where(
                InventoryBalance.tenant_id == self.tenant,
                InventoryBalance.batch_id == self.batch.id,
            )
        )

    async def reservations(self, order_id):
        return list(
            await self.session.scalars(
                select(InventoryReservation).where(
                    InventoryReservation.tenant_id == self.tenant,
                    InventoryReservation.order_id == order_id,
                )
            )
        )


@pytest.fixture
async def depot(session, tenant, actor):
    return await Depot(session, tenant, actor).build()


# ------------------------------------------------------------ the whole run


async def test_an_order_travels_from_the_desk_to_the_doorstep(depot, session) -> None:
    await depot.release()
    assert (await depot.balance()).available_quantity == 240

    record = await depot.order(90)
    assert record.order.status == OrderStatus.DRAFT.value

    await depot.orders.submit_order(depot.tenant, record.order.id)
    await depot.orders.confirm_order(depot.tenant, record.order.id)
    allocated = await depot.orders.allocate_order(depot.tenant, record.order.id)
    assert allocated.order.allocation_status == AllocationStatus.ALLOCATED.value

    # Reserving promises stock without moving it. The boxes are still on the
    # shelf and still counted, which is what lets a reservation be released.
    reservations = await depot.reservations(record.order.id)
    assert [r.quantity for r in reservations] == [90]
    balance = await depot.balance()
    assert balance.quantity == 240
    assert balance.available_quantity == 240

    # Picking is where the stock actually leaves the shelf.
    fulfillment = await FulfillmentService(session, actor_user_id=depot.actor).fulfill_order(
        depot.tenant, record.order.id, FulfillmentCreate(warehouse_id=depot.warehouse.id)
    )
    balance = await depot.balance()
    assert balance.quantity == 150
    assert balance.available_quantity == 150
    assert [r.status for r in await depot.reservations(record.order.id)] == [
        ReservationStatus.CONSUMED.value
    ]

    logistics = LogisticsService(session, actor_user_id=depot.actor)
    vehicle = await logistics.create_vehicle(
        depot.tenant,
        VehicleCreate(
            vehicle_code=f"V{uuid4().hex[:5].upper()}",
            registration_plate=f"16-{uuid4().hex[:4].upper()}-119",
            vehicle_type="camionnette frigorifique",
        ),
    )
    delivery = await logistics.create_delivery(
        depot.tenant,
        DeliveryCreate(fulfillment_id=fulfillment.fulfillment.id, planned_date=date.today()),
    )
    await logistics.update_delivery(
        depot.tenant, delivery.delivery.id, _assign(vehicle.id, depot.actor)
    )
    await logistics.ready_delivery(depot.tenant, delivery.delivery.id)
    await logistics.dispatch_delivery(depot.tenant, delivery.delivery.id)
    delivered = await logistics.deliver_delivery(depot.tenant, delivery.delivery.id)

    assert delivered.delivery.status == DeliveryStatus.DELIVERED.value
    assert delivered.fulfillment.status == FulfillmentStatus.DELIVERED.value

    # And the order the pharmacy is watching has to say so too.
    final = await depot.orders.get_order(depot.tenant, record.order.id)
    assert final.order.status == OrderStatus.DELIVERED.value


def _assign(vehicle_id, driver_id):
    from app.domains.logistics.schemas import DeliveryUpdate

    return DeliveryUpdate(vehicle_id=vehicle_id, driver_user_id=driver_id)


# ------------------------------------------------------------- reservations


async def test_unreleased_stock_cannot_be_allocated(depot) -> None:
    """Gate two, seen from the order desk: a quarantined batch is not
    stock you can promise anyone."""
    record = await depot.order(90)
    await depot.orders.submit_order(depot.tenant, record.order.id)
    await depot.orders.confirm_order(depot.tenant, record.order.id)
    with pytest.raises(InsufficientStock):
        await depot.orders.allocate_order(depot.tenant, record.order.id)


async def test_two_orders_cannot_be_promised_the_same_boxes(depot) -> None:
    """The reservation overlay earning its keep: 240 on hand, 200 promised,
    the next order for 100 has to fail rather than oversell."""
    await depot.release()
    first = await depot.order(200)
    await depot.orders.submit_order(depot.tenant, first.order.id)
    await depot.orders.confirm_order(depot.tenant, first.order.id)
    await depot.orders.allocate_order(depot.tenant, first.order.id)

    second = await depot.order(100)
    await depot.orders.submit_order(depot.tenant, second.order.id)
    await depot.orders.confirm_order(depot.tenant, second.order.id)
    with pytest.raises(InsufficientStock):
        await depot.orders.allocate_order(depot.tenant, second.order.id)


async def test_cancelling_an_order_gives_the_stock_back(depot) -> None:
    await depot.release()
    record = await depot.order(200)
    await depot.orders.submit_order(depot.tenant, record.order.id)
    await depot.orders.confirm_order(depot.tenant, record.order.id)
    await depot.orders.allocate_order(depot.tenant, record.order.id)
    await depot.orders.cancel_order(depot.tenant, record.order.id)

    assert [r.status for r in await depot.reservations(record.order.id)] == [
        ReservationStatus.RELEASED.value
    ]

    # And the freed stock is allocatable again, which is the part that
    # matters: a released reservation that still counted against
    # availability would quietly shrink the depot every cancellation.
    nxt = await depot.order(200)
    await depot.orders.submit_order(depot.tenant, nxt.order.id)
    await depot.orders.confirm_order(depot.tenant, nxt.order.id)
    await depot.orders.allocate_order(depot.tenant, nxt.order.id)
    assert [r.quantity for r in await depot.reservations(nxt.order.id)] == [200]


async def test_a_reservation_survives_a_gate_recompute(depot, session) -> None:
    """The double-count this guards against: allocate_order subtracts active
    reservations from available_quantity when it hunts for stock. If a
    recompute also baked them into the column, 240 on hand with 90 reserved
    would read as 150 once and 60 the next time anything touched the row,
    and the same boxes would be promised to two pharmacies."""
    from app.domains.inventory.service import AvailabilityService

    await depot.release()
    record = await depot.order(90)
    await depot.orders.submit_order(depot.tenant, record.order.id)
    await depot.orders.confirm_order(depot.tenant, record.order.id)
    await depot.orders.allocate_order(depot.tenant, record.order.id)

    # Anything at all that re-evaluates the gates: a put-away elsewhere, a
    # nightly sweep, a second release.
    await AvailabilityService(session).recompute_batch(depot.tenant, depot.batch.id)

    assert (await depot.balance()).available_quantity == 240

    # 240 on hand, 90 promised: 150 left, so 150 allocates and 151 must not.
    nxt = await depot.order(150)
    await depot.orders.submit_order(depot.tenant, nxt.order.id)
    await depot.orders.confirm_order(depot.tenant, nxt.order.id)
    await depot.orders.allocate_order(depot.tenant, nxt.order.id)
    assert [r.quantity for r in await depot.reservations(nxt.order.id)] == [150]


# ------------------------------------------------------------ proof of delivery


async def _to_the_door(depot, session, quantity: int = 90):
    """Everything up to a van outside a pharmacy."""
    if depot.batch.quality_status != "released":
        await depot.release()
    record = await depot.order(quantity)
    await depot.orders.submit_order(depot.tenant, record.order.id)
    await depot.orders.confirm_order(depot.tenant, record.order.id)
    await depot.orders.allocate_order(depot.tenant, record.order.id)
    fulfillment = await FulfillmentService(session, actor_user_id=depot.actor).fulfill_order(
        depot.tenant, record.order.id, FulfillmentCreate(warehouse_id=depot.warehouse.id)
    )
    logistics = LogisticsService(session, actor_user_id=depot.actor)
    vehicle = await logistics.create_vehicle(
        depot.tenant,
        VehicleCreate(
            vehicle_code=f"V{uuid4().hex[:5].upper()}",
            registration_plate=f"16-{uuid4().hex[:4].upper()}-119",
            vehicle_type="camionnette frigorifique",
        ),
    )
    delivery = await logistics.create_delivery(
        depot.tenant,
        DeliveryCreate(fulfillment_id=fulfillment.fulfillment.id, planned_date=date.today()),
    )
    await logistics.update_delivery(
        depot.tenant, delivery.delivery.id, _assign(vehicle.id, depot.actor)
    )
    await logistics.ready_delivery(depot.tenant, delivery.delivery.id)
    await logistics.dispatch_delivery(depot.tenant, delivery.delivery.id)
    return record, delivery.delivery.id


async def test_a_full_count_closes_the_delivery_clean(depot, session) -> None:
    record, delivery_id = await _to_the_door(depot, session)
    proofs = DeliveryProofService(session, depot.actor)

    proof = await proofs.record(
        depot.tenant,
        delivery_id,
        source="driver_device",
        received_by_name="Dr. Leïla Ait Saada",
        received_by_capacity="pharmacist",
        counted=[CountedLine(batch_id=depot.batch.id, received_quantity=90)],
    )

    assert proof.accepted_in_full
    assert proof.shortfall == 0
    assert [line.expected_quantity for line in proof.lines] == [90]
    assert await _open_actions(session, depot.tenant, "logistics.delivery_short_received") == 0


async def test_a_short_count_records_the_gap_and_raises_it_to_the_desk(depot, session) -> None:
    """The reason proof of delivery exists. Confirmed as a boolean, eleven
    missing boxes surface two weeks later as a disputed invoice; counted lot
    by lot, they are a number with an owner and a clock on it."""
    record, delivery_id = await _to_the_door(depot, session)
    proofs = DeliveryProofService(session, depot.actor)

    proof = await proofs.record(
        depot.tenant,
        delivery_id,
        source="pharmacy_portal",
        received_by_name="Yacine, préparateur",
        received_by_capacity="pharmacy_employee",
        counted=[CountedLine(batch_id=depot.batch.id, received_quantity=79)],
        notes="Carton ouvert, 11 boîtes manquantes",
    )

    assert not proof.accepted_in_full
    assert proof.shortfall == 11
    assert proof.lines[0].received_quantity == 79
    assert await _open_actions(session, depot.tenant, "logistics.delivery_short_received") == 1


async def test_a_lot_nobody_counted_is_taken_as_received_in_full(depot, session) -> None:
    """Counting silence as a total shortage would turn every partly
    completed form into a fictional dispute."""
    record, delivery_id = await _to_the_door(depot, session)
    proofs = DeliveryProofService(session, depot.actor)

    proof = await proofs.record(
        depot.tenant,
        delivery_id,
        source="driver_device",
        received_by_name="Dr. Leïla Ait Saada",
        received_by_capacity="pharmacist",
        counted=[],
    )

    assert proof.accepted_in_full
    assert proof.lines[0].received_quantity == 90


async def test_more_cannot_be_received_than_was_loaded(depot, session) -> None:
    record, delivery_id = await _to_the_door(depot, session)
    proofs = DeliveryProofService(session, depot.actor)
    with pytest.raises(ProofConflict):
        await proofs.record(
            depot.tenant,
            delivery_id,
            source="driver_device",
            received_by_name="Dr. Leïla Ait Saada",
            received_by_capacity="pharmacist",
            counted=[CountedLine(batch_id=depot.batch.id, received_quantity=120)],
        )


async def test_a_delivery_cannot_be_proved_before_it_leaves(depot, session) -> None:
    await depot.release()
    record = await depot.order(90)
    await depot.orders.submit_order(depot.tenant, record.order.id)
    await depot.orders.confirm_order(depot.tenant, record.order.id)
    await depot.orders.allocate_order(depot.tenant, record.order.id)
    fulfillment = await FulfillmentService(session, actor_user_id=depot.actor).fulfill_order(
        depot.tenant, record.order.id, FulfillmentCreate(warehouse_id=depot.warehouse.id)
    )
    logistics = LogisticsService(session, actor_user_id=depot.actor)
    delivery = await logistics.create_delivery(
        depot.tenant,
        DeliveryCreate(fulfillment_id=fulfillment.fulfillment.id, planned_date=date.today()),
    )

    with pytest.raises(ProofConflict):
        await DeliveryProofService(session, depot.actor).record(
            depot.tenant,
            delivery.delivery.id,
            source="driver_device",
            received_by_name="Dr. Leïla Ait Saada",
            received_by_capacity="pharmacist",
            counted=[],
        )


async def test_a_delivery_gets_one_proof_and_not_two(depot, session) -> None:
    """A second attempt is a new delivery, not a quietly overwritten
    receipt: the first count is what two people agreed on at the door."""
    record, delivery_id = await _to_the_door(depot, session)
    proofs = DeliveryProofService(session, depot.actor)
    await proofs.record(
        depot.tenant,
        delivery_id,
        source="driver_device",
        received_by_name="Dr. Leïla Ait Saada",
        received_by_capacity="pharmacist",
        counted=[],
    )
    with pytest.raises(ProofConflict):
        await proofs.record(
            depot.tenant,
            delivery_id,
            source="pharmacy_portal",
            received_by_name="Quelqu'un d'autre",
            received_by_capacity="other",
            counted=[CountedLine(batch_id=depot.batch.id, received_quantity=10)],
        )


async def test_a_proof_needs_a_name(depot, session) -> None:
    record, delivery_id = await _to_the_door(depot, session)
    with pytest.raises(ProofConflict):
        await DeliveryProofService(session, depot.actor).record(
            depot.tenant,
            delivery_id,
            source="driver_device",
            received_by_name="   ",
            received_by_capacity="pharmacist",
            counted=[],
        )


async def test_the_proof_can_be_read_back_with_its_counts(depot, session) -> None:
    record, delivery_id = await _to_the_door(depot, session)
    proofs = DeliveryProofService(session, depot.actor)
    await proofs.record(
        depot.tenant,
        delivery_id,
        source="pharmacy_portal",
        received_by_name="Dr. Leïla Ait Saada",
        received_by_capacity="pharmacist",
        counted=[CountedLine(batch_id=depot.batch.id, received_quantity=85)],
    )
    again = await proofs.get(depot.tenant, delivery_id)
    assert again.shortfall == 5
    assert again.proof.source == "pharmacy_portal"


async def _open_actions(session, tenant_id, trigger_code: str) -> int:
    from app.domains.actions.models import Action

    rows = await session.scalars(
        select(Action).where(Action.tenant_id == tenant_id, Action.trigger_code == trigger_code)
    )
    return len(list(rows))


# ------------------------------------------------------------------ invoicing


async def _invoice(session, depot, order_id):
    return await ReceivablesService(session, actor_user_id=depot.actor).create_invoice(
        depot.tenant, order_id, InvoiceCreate()
    )


async def test_an_invoice_bills_what_went_on_the_van(depot, session) -> None:
    """Not what was ordered. A partial pick used to be invoiced in full."""
    record, _delivery_id = await _to_the_door(depot, session, quantity=90)
    invoice = await _invoice(session, depot, record.order.id)

    assert [line.quantity for line in invoice.lines] == [90]
    assert invoice.invoice.grand_total == Decimal("165600.00")  # 90 x 1840.00


async def test_an_invoice_raised_after_a_short_delivery_bills_the_short_figure(
    depot, session
) -> None:
    """The reason the proof and the invoice have to know about each other:
    billing the picked figure delivers the dispute anyway, by post."""
    record, delivery_id = await _to_the_door(depot, session, quantity=90)
    await DeliveryProofService(session, depot.actor).record(
        depot.tenant,
        delivery_id,
        source="pharmacy_portal",
        received_by_name="Dr. Leïla Ait Saada",
        received_by_capacity="pharmacist",
        counted=[CountedLine(batch_id=depot.batch.id, received_quantity=79)],
    )

    invoice = await _invoice(session, depot, record.order.id)

    assert [line.quantity for line in invoice.lines] == [79]
    assert invoice.invoice.grand_total == Decimal("145360.00")  # 79 x 1840.00


async def test_an_order_with_nothing_picked_cannot_be_invoiced(depot, session) -> None:
    await depot.release()
    record = await depot.order(90)
    await depot.orders.submit_order(depot.tenant, record.order.id)
    await depot.orders.confirm_order(depot.tenant, record.order.id)
    with pytest.raises(ReceivablesConflict):
        await _invoice(session, depot, record.order.id)


async def test_a_picked_order_can_still_be_invoiced_after_it_leaves(depot, session) -> None:
    """The regression this guards: create_invoice required status
    "confirmed" and also required a fulfilment to exist. Once picking
    started advancing the order, those two became mutually exclusive and
    invoicing could never run at all."""
    record, delivery_id = await _to_the_door(depot, session, quantity=90)
    order = await depot.orders.get_order(depot.tenant, record.order.id)
    assert order.order.status == OrderStatus.DISPATCHED.value

    invoice = await _invoice(session, depot, record.order.id)
    assert invoice.invoice.invoice_number.startswith("INV-")


async def test_invoice_numbers_are_gapless_within_a_year(depot, session) -> None:
    """A gap in a fiscal sequence is a question from the tax inspector that
    cannot be answered."""
    numbers = []
    for _ in range(3):
        record, _d = await _to_the_door(depot, session, quantity=10)
        invoice = await _invoice(session, depot, record.order.id)
        numbers.append(invoice.invoice.invoice_number)

    tails = [int(n.rsplit("-", 1)[1]) for n in numbers]
    assert tails == list(range(tails[0], tails[0] + 3))


# ------------------------------------------------------- reservation sweep


async def test_stock_held_by_an_abandoned_order_goes_back_on_sale(depot, session) -> None:
    """Nothing used to free a reservation. An order confirmed on a Thursday
    and then forgotten held its stock indefinitely, and the depot quietly
    had less to sell than it thought."""
    await depot.release()
    record = await depot.order(200)
    await depot.orders.submit_order(depot.tenant, record.order.id)
    await depot.orders.confirm_order(depot.tenant, record.order.id)
    await depot.orders.allocate_order(depot.tenant, record.order.id)

    actions = ActionService(session, depot.actor)
    result = await release_stale_reservations(
        session,
        depot.tenant,
        now=datetime.now(UTC) + timedelta(hours=49),
        actions=actions,
    )

    assert result.released_reservations == 1
    assert result.released_units == 200
    assert [r.status for r in await depot.reservations(record.order.id)] == [
        ReservationStatus.RELEASED.value
    ]

    # And the freed stock can be sold to somebody else.
    nxt = await depot.order(200)
    await depot.orders.submit_order(depot.tenant, nxt.order.id)
    await depot.orders.confirm_order(depot.tenant, nxt.order.id)
    await depot.orders.allocate_order(depot.tenant, nxt.order.id)
    assert [r.quantity for r in await depot.reservations(nxt.order.id)] == [200]


async def test_the_order_stays_open_and_the_desk_is_told(depot, session) -> None:
    """Releasing silently would be worse than the leak: a pharmacy whose
    order lost its stock finds out when the van does not arrive."""
    await depot.release()
    record = await depot.order(200)
    await depot.orders.submit_order(depot.tenant, record.order.id)
    await depot.orders.confirm_order(depot.tenant, record.order.id)
    await depot.orders.allocate_order(depot.tenant, record.order.id)

    await release_stale_reservations(
        session,
        depot.tenant,
        now=datetime.now(UTC) + timedelta(hours=49),
        actions=ActionService(session, depot.actor),
    )

    order = await depot.orders.get_order(depot.tenant, record.order.id)
    assert order.order.status == OrderStatus.CONFIRMED.value
    assert order.order.allocation_status == AllocationStatus.UNALLOCATED.value
    assert await _open_actions(session, depot.tenant, "orders.reservation_expired") == 1


async def test_a_fresh_reservation_is_left_alone(depot, session) -> None:
    await depot.release()
    record = await depot.order(200)
    await depot.orders.submit_order(depot.tenant, record.order.id)
    await depot.orders.confirm_order(depot.tenant, record.order.id)
    await depot.orders.allocate_order(depot.tenant, record.order.id)

    result = await release_stale_reservations(session, depot.tenant)

    assert result.released_reservations == 0
    assert [r.status for r in await depot.reservations(record.order.id)] == [
        ReservationStatus.ACTIVE.value
    ]


async def test_an_order_being_picked_is_not_swept(depot, session) -> None:
    """Once picking starts the fulfilment consumes the reservations itself,
    and a part-picked order is being worked rather than abandoned."""
    record, _delivery_id = await _to_the_door(depot, session, quantity=90)

    result = await release_stale_reservations(
        session, depot.tenant, now=datetime.now(UTC) + timedelta(days=30)
    )
    assert result.released_reservations == 0


# ------------------------------------------------------------------ paperwork


async def test_the_delivery_note_names_the_lot_and_its_expiry(depot, session) -> None:
    """A recall starts from a lot number on a bon de livraison. A note that
    lists only products cannot answer which pharmacy has the bad lot."""
    _record, delivery_id = await _to_the_door(depot, session, quantity=90)

    note = await DocumentService(session).delivery_document(depot.tenant, delivery_id)

    assert [line.batch_number for line in note.lines] == [depot.batch.batch_number]
    assert note.lines[0].expiry_date == depot.batch.expiry_date
    assert note.total_units_loaded == 90
    assert note.vehicle_registration is not None


async def test_the_delivery_note_shows_no_received_column_until_someone_counts(
    depot, session
) -> None:
    """Printing a zero in the received column of an uncounted delivery
    reads as "the pharmacy got nothing", which is a different claim."""
    _record, delivery_id = await _to_the_door(depot, session, quantity=90)

    before = await DocumentService(session).delivery_document(depot.tenant, delivery_id)
    assert before.total_units_received is None
    assert before.lines[0].quantity_received is None
    assert before.proof is None

    await DeliveryProofService(session, depot.actor).record(
        depot.tenant,
        delivery_id,
        source="order_desk",
        received_by_name="Dr. Leïla Ait Saada",
        received_by_capacity="pharmacist",
        counted=[CountedLine(batch_id=depot.batch.id, received_quantity=88)],
    )

    after = await DocumentService(session).delivery_document(depot.tenant, delivery_id)
    assert after.lines[0].quantity_received == 88
    assert after.total_units_received == 88
    assert after.proof is not None
    assert after.proof.received_by_name == "Dr. Leïla Ait Saada"


async def test_the_invoice_shows_the_total_twice(depot, session) -> None:
    """Décret 05-468 asks for the total in figures and in letters."""
    record, _delivery_id = await _to_the_door(depot, session, quantity=90)
    invoice = await _invoice(session, depot, record.order.id)

    document = await DocumentService(session).invoice_document(depot.tenant, invoice.invoice.id)

    assert document.grand_total == Decimal("165600.00")
    assert document.total_in_words == (
        "cent soixante-cinq mille six cents dinars algériens et zéro centime"
    )
    assert document.order_number == record.order.order_number
    assert document.delivery_numbers  # the invoice names the notes it covers


async def test_a_reprinted_invoice_says_what_the_original_said(depot, session) -> None:
    """A pharmacy that corrects its NIF must not retroactively change the
    invoice it already holds. The fine attaches to the paper, not the file."""
    await session.execute(
        text(
            "update pharmacies set tax_id = :nif, statistical_id = :nis, "
            "register_number = :rc where tenant_id = :t and id = :p"
        ),
        {
            "nif": "000000000000001",
            "nis": "000000000000002",
            "rc": "16/00-0000001A26",
            "t": depot.tenant,
            "p": depot.pharmacy.id,
        },
    )
    record, _delivery_id = await _to_the_door(depot, session, quantity=90)
    invoice = await _invoice(session, depot, record.order.id)

    await session.execute(
        text("update pharmacies set tax_id = :nif where tenant_id = :t and id = :p"),
        {"nif": "999999999999999", "t": depot.tenant, "p": depot.pharmacy.id},
    )
    await session.flush()

    document = await DocumentService(session).invoice_document(depot.tenant, invoice.invoice.id)
    assert document.buyer.tax_id == "000000000000001"
    assert document.buyer.statistical_id == "000000000000002"
    assert document.buyer.register_number == "16/00-0000001A26"


async def test_an_invoice_is_not_issued_without_the_buyers_nif_and_rc(depot, session) -> None:
    """A blank NIF on an issued invoice is fined at 80% of its amount, so
    the draft waits until the pharmacy's numbers are typed in, and then
    carries the numbers as they stand at issue, not as they stood at draft."""
    record, _delivery_id = await _to_the_door(depot, session, quantity=90)
    invoice = await _invoice(session, depot, record.order.id)
    receivables = ReceivablesService(session, actor_user_id=depot.actor)

    with pytest.raises(ReceivablesConflict, match="NIF and RC") as refused:
        await receivables.issue_invoice(depot.tenant, invoice.invoice.id)
    # Named, so the screen can say which numbers to add.
    assert refused.value.missing == ["NIF", "RC"]

    depot.pharmacy.tax_id = "000000000000000"
    await session.flush()
    with pytest.raises(ReceivablesConflict, match="RC before"):
        await receivables.issue_invoice(depot.tenant, invoice.invoice.id)

    depot.pharmacy.register_number = "00/00-0000000X00"
    await session.flush()
    issued = await receivables.issue_invoice(depot.tenant, invoice.invoice.id)

    assert issued.invoice.status == "issued"
    assert issued.invoice.pharmacy_tax_id_snapshot == "000000000000000"
    assert issued.invoice.pharmacy_register_number_snapshot == "00/00-0000000X00"


async def test_an_invoice_reports_the_mentions_it_cannot_show(depot, session) -> None:
    """The depot in this fixture has typed in none of its papers. Better the
    person at the printer finds out than the customer's accountant."""
    record, _delivery_id = await _to_the_door(depot, session, quantity=90)
    invoice = await _invoice(session, depot, record.order.id)

    document = await DocumentService(session).invoice_document(depot.tenant, invoice.invoice.id)

    assert "seller.tax_id" in document.missing_mentions
    assert "buyer.tax_id" in document.missing_mentions
    assert "seller.register_number" in document.missing_mentions


async def test_a_label_for_a_split_lot_sums_it_and_names_no_shelf(depot, session) -> None:
    """One lot in two places has no single location. A label that picks one
    of them sends someone to the wrong shelf for half the stock."""
    sheet = await DocumentService(session).batch_labels(depot.tenant, [depot.batch.id])
    assert len(sheet.labels) == 1
    first = sheet.labels[0]
    assert first.batch_number == depot.batch.batch_number
    assert first.location_code is not None

    # Split the lot across a second shelf.
    second = StockLocation(
        tenant_id=depot.tenant,
        warehouse_id=depot.warehouse.id,
        location_code=f"B2-{uuid4().hex[:4].upper()}",
        name="Allée B2",
        location_type=LocationType.STORAGE.value,
        status=LocationStatus.ACTIVE.value,
        temperature_class="ambient",
        secure=False,
    )
    session.add(second)
    await session.flush()
    await session.execute(
        text(
            "insert into inventory_balances (tenant_id, location_id, product_id, "
            "batch_id, quantity, available_quantity, created_at, updated_at) "
            "values (:t, :l, :p, :b, 10, 0, now(), now())"
        ),
        {
            "t": depot.tenant,
            "l": second.id,
            "p": depot.product.id,
            "b": depot.batch.id,
        },
    )
    await session.flush()

    split = await DocumentService(session).batch_labels(depot.tenant, [depot.batch.id])
    assert split.labels[0].location_code is None
    assert split.labels[0].quantity == first.quantity + 10


async def test_a_document_from_another_tenant_is_not_found(depot, session) -> None:
    record, delivery_id = await _to_the_door(depot, session, quantity=90)
    invoice = await _invoice(session, depot, record.order.id)
    service = DocumentService(session)

    with pytest.raises(DocumentNotFound):
        await service.invoice_document(uuid4(), invoice.invoice.id)
    with pytest.raises(DocumentNotFound):
        await service.delivery_document(uuid4(), delivery_id)


async def test_the_desk_sees_the_shortfall_before_it_confirms(depot, session) -> None:
    """A desk that only learns the stock is short after allocating has
    already put the phone down. The order detail carries what is on the
    shelf from the moment the order exists."""
    await depot.release()
    service = OrderService(session, actor_user_id=depot.actor)
    record = await service.create_order(
        depot.tenant,
        depot.actor,
        OrderCreate(
            pharmacy_id=depot.pharmacy.id,
            lines=[OrderLineCreate(product_id=depot.product.id, quantity=400)],
        ),
    )

    detail = await service.get_order(depot.tenant, record.order.id)

    # Still only submitted: nothing is reserved, and the figure is the
    # shelf's, not the allocation's.
    assert detail.lines[0].available_quantity == 240
    assert detail.lines[0].line.requested_quantity == 400


async def test_a_line_with_nothing_on_the_shelf_reads_zero_not_unknown(depot, session) -> None:
    """None means "not asked"; the desk treats it as no warning. A product
    that is genuinely out has to say zero, or the banner stays silent on
    the one order it exists for."""
    bare = Product(
        tenant_id=depot.tenant,
        product_code=f"BARE-{uuid4().hex[:6].upper()}",
        commercial_name="Produit sans stock",
        category="medicine",
        storage_class="ambient",
        status=ProductStatus.ACTIVE.value,
    )
    session.add(bare)
    await session.flush()

    service = OrderService(session, actor_user_id=depot.actor)
    await service.create_price(
        depot.tenant,
        PriceCreate(
            product_id=bare.id,
            currency_code="DZD",
            unit_price=Decimal("500.00"),
            effective_from=date.today() - timedelta(days=1),
        ),
    )
    record = await service.create_order(
        depot.tenant,
        depot.actor,
        OrderCreate(
            pharmacy_id=depot.pharmacy.id,
            lines=[OrderLineCreate(product_id=bare.id, quantity=5)],
        ),
    )

    detail = await service.get_order(depot.tenant, record.order.id)
    assert detail.lines[0].available_quantity == 0


async def _issued(session, depot, quantity: int):
    record, _delivery_id = await _to_the_door(depot, session, quantity=quantity)
    invoice = await _invoice(session, depot, record.order.id)
    depot.pharmacy.tax_id = "000000000000000"
    depot.pharmacy.register_number = "00/00-0000000X00"
    await session.flush()
    issued = await ReceivablesService(session, actor_user_id=depot.actor).issue_invoice(
        depot.tenant, invoice.invoice.id
    )
    return issued.invoice


async def test_a_payment_is_applied_to_its_invoices_in_one_step(depot, session) -> None:
    """The accountant splits one cheque across a pharmacy's invoices. Either
    every part lands or none does: a payment half applied leaves a balance
    that no one can explain."""
    first = await _issued(session, depot, quantity=10)  # 18,400.00
    second = await _issued(session, depot, quantity=5)  # 9,200.00
    receivables = ReceivablesService(session, actor_user_id=depot.actor)

    payment = await receivables.create_payment(
        depot.tenant,
        PaymentCreate(
            pharmacy_id=depot.pharmacy.id,
            amount=Decimal("20000.00"),
            currency_code="DZD",
            payment_method="cheque",
            external_reference="0000001",
            allocations=[
                PaymentAllocationCreate(invoice_id=first.id, amount=Decimal("18400.00")),
                PaymentAllocationCreate(invoice_id=second.id, amount=Decimal("1600.00")),
            ],
        ),
    )
    assert payment.payment.amount == Decimal("20000.00")
    assert len(payment.allocations) == 2
    # The lists count what they hold, not the one count row.
    listed = await receivables.list_invoices(depot.tenant, page=1, page_size=25)
    assert listed.total == 2
    payments = await receivables.list_payments(depot.tenant, page=1, page_size=25)
    assert payments.total == 1
    assert (await receivables.get_invoice(depot.tenant, first.id)).invoice.status == "paid"
    assert (await receivables.get_invoice(depot.tenant, second.id)).invoice.status == (
        "partially_paid"
    )

    before = await session.scalar(text("select count(*) from payments"))
    with pytest.raises(ReceivablesConflict, match="outstanding"):
        async with session.begin_nested():
            await receivables.create_payment(
                depot.tenant,
                PaymentCreate(
                    pharmacy_id=depot.pharmacy.id,
                    amount=Decimal("9000.00"),
                    currency_code="DZD",
                    payment_method="cash",
                    allocations=[
                        PaymentAllocationCreate(invoice_id=second.id, amount=Decimal("9000.00"))
                    ],
                ),
            )
    assert await session.scalar(text("select count(*) from payments")) == before


def test_a_payment_cannot_be_applied_beyond_its_amount() -> None:
    invoice = uuid4()
    with pytest.raises(ValueError, match="more than the payment"):
        PaymentCreate(
            pharmacy_id=uuid4(),
            amount=Decimal("100.00"),
            currency_code="DZD",
            payment_method="cash",
            allocations=[PaymentAllocationCreate(invoice_id=invoice, amount=Decimal("100.01"))],
        )
    with pytest.raises(ValueError, match="only once"):
        PaymentCreate(
            pharmacy_id=uuid4(),
            amount=Decimal("100.00"),
            currency_code="DZD",
            payment_method="cash",
            allocations=[
                PaymentAllocationCreate(invoice_id=invoice, amount=Decimal("10.00")),
                PaymentAllocationCreate(invoice_id=invoice, amount=Decimal("10.00")),
            ],
        )
