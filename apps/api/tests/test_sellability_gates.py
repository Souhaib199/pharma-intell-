"""The three gates: received, released, put away somewhere that suits it.

Stock is sellable only when all three have been passed. Each gate exists
because skipping it has a specific consequence:

  1. Received   — stock nobody booked in cannot be traced to a supplier,
                  and a recall then has nowhere to start.
  2. Released   — selling before the pharmacien directeur technique signs
                  is the offence that costs the licence, not a paperwork
                  slip.
  3. Put away   — insulin in a dry aisle is still insulin on the system's
                  books, and it will be picked and shipped.

These run against a real database rather than mocks, because the thing
worth proving is that the balance row actually moves.
"""

import os
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

import app.db.metadata  # noqa: F401  (registers every model)
from app.core.config import get_settings
from app.db.session import create_db_engine, create_session_factory
from app.db.tenancy import tenant_scope
from app.domains.catalog.models import Product, ProductStatus
from app.domains.inventory.gates import GateFailure
from app.domains.inventory.models import (
    Batch,
    BatchQualityStatus,
    InventoryBalance,
    LocationStatus,
    LocationType,
    StockLocation,
    Warehouse,
    WarehouseStatus,
)
from app.domains.inventory.schemas import StockReceiptCreate
from app.domains.inventory.service import AvailabilityService, InventoryService
from app.domains.quality.models import InspectionStatus, QualityInspection
from app.domains.quality.service import QualityConflict, QualityService
from app.domains.users.models import User

DATABASE_URL = os.environ.get("DATABASE_URL", "")
POSTGRES = DATABASE_URL.startswith(("postgresql://", "postgresql+"))

# These need a real database: the product table carries a PostgreSQL regex
# CHECK that SQLite cannot parse, and what is under test is what the balance
# row does inside a real transaction. CI always provides PostgreSQL.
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
    """A tenant of its own per test, so rows cannot bleed between them."""
    tenant_id = uuid4()
    # Written straight to SQL rather than through the ORM: creating a tenant
    # is a platform-scope act, and the point here is the inventory gates.
    await session.execute(
        text(
            "insert into tenants (id, legal_name, display_name, slug, status, "
            "country_code, default_currency_code, default_timezone, "
            "created_at, updated_at) "
            "values (:id, :name, :name, :slug, 'active', 'DZ', 'DZD', "
            "'Africa/Algiers', now(), now())"
        ),
        {"id": tenant_id, "name": f"Gate {tenant_id.hex[:6]}", "slug": f"gate-{tenant_id.hex[:8]}"},
    )
    await session.flush()
    async with tenant_scope(session, tenant_id):
        yield tenant_id


@pytest.fixture
async def actor(session: AsyncSession, tenant):
    """A real user row: inspections carry a creator the database enforces."""
    user = User(
        tenant_id=tenant,
        email=f"pdt-{uuid4().hex[:8]}@atpharm.dz",
        normalized_email=f"pdt-{uuid4().hex[:8]}@atpharm.dz",
        first_name="Amina",
        last_name="Belkacem",
    )
    session.add(user)
    await session.flush()
    return user.id


# ------------------------------------------------------------------ setup


async def _warehouse(session: AsyncSession, tenant) -> Warehouse:
    warehouse = Warehouse(
        tenant_id=tenant,
        warehouse_code=f"W{uuid4().hex[:6].upper()}",
        name="Dépôt Alger",
        status=WarehouseStatus.ACTIVE.value,
        country_code="DZ",
    )
    session.add(warehouse)
    await session.flush()
    return warehouse


async def _location(
    session: AsyncSession,
    tenant,
    warehouse: Warehouse,
    *,
    code: str,
    location_type: str = LocationType.STORAGE.value,
    temperature_class: str = "ambient",
    secure: bool = False,
) -> StockLocation:
    location = StockLocation(
        tenant_id=tenant,
        warehouse_id=warehouse.id,
        location_code=f"{code}-{uuid4().hex[:4].upper()}",
        name=code,
        location_type=location_type,
        status=LocationStatus.ACTIVE.value,
        temperature_class=temperature_class,
        secure=secure,
    )
    session.add(location)
    await session.flush()
    return location


async def _product(session: AsyncSession, tenant, *, storage_class: str = "ambient") -> Product:
    product = Product(
        tenant_id=tenant,
        product_code=f"P{uuid4().hex[:8].upper()}",
        commercial_name="Amoxicilline 500 mg",
        category="medicine",
        storage_class=storage_class,
        status=ProductStatus.ACTIVE.value,
    )
    session.add(product)
    await session.flush()
    return product


async def _balance(session: AsyncSession, tenant, batch_id, location_id=None) -> InventoryBalance:
    statement = select(InventoryBalance).where(
        InventoryBalance.tenant_id == tenant, InventoryBalance.batch_id == batch_id
    )
    if location_id is not None:
        statement = statement.where(InventoryBalance.location_id == location_id)
    return await session.scalar(statement)


async def _receive(
    session: AsyncSession,
    tenant,
    actor,
    warehouse: Warehouse,
    location: StockLocation,
    product: Product,
    *,
    quantity: int = 240,
) -> Batch:
    service = InventoryService(session, actor_user_id=actor)
    result = await service.receive_stock(
        tenant,
        StockReceiptCreate(
            warehouse_id=warehouse.id,
            location_id=location.id,
            product_id=product.id,
            quantity=quantity,
            batch_number=f"AMX-{uuid4().hex[:6]}",
            expiry_date=date.today() + timedelta(days=540),
            reference="BL-SAIDAL-2026-3318",
        ),
    )
    await session.flush()
    return result.balances[0].batch


async def _release(session: AsyncSession, tenant, actor, batch: Batch) -> None:
    session.add(
        QualityInspection(
            tenant_id=tenant,
            batch_id=batch.id,
            product_id=batch.product_id,
            test_type="identity",
            status=InspectionStatus.PASSED.value,
            test_date=datetime.now(UTC),
            created_by=actor,
        )
    )
    await session.flush()
    quality = QualityService(session, actor_user_id=actor, settings=get_settings())
    await quality.start_review(tenant, batch.id)
    await quality.release_batch(tenant, batch.id)


# ------------------------------------------------------------- gate 2 -> 3


async def test_receiving_puts_stock_on_hand_but_not_on_sale(session, tenant, actor) -> None:
    warehouse = await _warehouse(session, tenant)
    location = await _location(session, tenant, warehouse, code="A-03")
    product = await _product(session, tenant)

    batch = await _receive(session, tenant, actor, warehouse, location, product)

    assert batch.quality_status == BatchQualityStatus.QUARANTINED.value
    balance = await _balance(session, tenant, batch.id)
    assert balance.quantity == 240
    assert balance.available_quantity == 0


async def test_releasing_a_batch_makes_the_stock_it_already_holds_sellable(
    session, tenant, actor
) -> None:
    """The gap this closes: release flipped the batch's status and sent a
    notification saying the lot was sellable, but never moved the balance.
    Two hundred and forty boxes stayed unsellable with nothing on any screen
    to say why."""
    warehouse = await _warehouse(session, tenant)
    location = await _location(session, tenant, warehouse, code="A-03")
    product = await _product(session, tenant)
    batch = await _receive(session, tenant, actor, warehouse, location, product)

    await _release(session, tenant, actor, batch)

    balance = await _balance(session, tenant, batch.id)
    assert balance.quantity == 240
    assert balance.available_quantity == 240


async def test_rejection_is_refused_once_a_batch_is_released(session, tenant, actor) -> None:
    """Rejection means "this never passed". A batch already on the market
    is pulled by a recall, which is a different act with different
    paperwork — so the service is right to refuse, and the test records
    why rather than leaving the refusal looking like a bug."""
    warehouse = await _warehouse(session, tenant)
    location = await _location(session, tenant, warehouse, code="A-03")
    product = await _product(session, tenant)
    batch = await _receive(session, tenant, actor, warehouse, location, product)
    await _release(session, tenant, actor, batch)

    quality = QualityService(session, actor_user_id=actor, settings=get_settings())
    with pytest.raises(QualityConflict):
        await quality.reject_batch(tenant, batch.id)


async def test_rejecting_a_quarantined_batch_leaves_nothing_sellable(
    session, tenant, actor
) -> None:
    warehouse = await _warehouse(session, tenant)
    location = await _location(session, tenant, warehouse, code="A-03")
    product = await _product(session, tenant)
    batch = await _receive(session, tenant, actor, warehouse, location, product)

    quality = QualityService(session, actor_user_id=actor, settings=get_settings())
    await quality.reject_batch(tenant, batch.id)

    balance = await _balance(session, tenant, batch.id)
    assert balance.quantity == 240, "the boxes are still physically there"
    assert balance.available_quantity == 0


async def test_blocking_a_released_batch_takes_it_back_off_sale(session, tenant, actor) -> None:
    """What a recall does to a batch that is already selling.

    activate_recall sets batch.status to blocked. Until the availability
    recompute was wired in, that changed a status column while the recalled
    boxes stayed pickable and went out on the next round — which is the
    most expensive version of this bug, not the least.
    """
    warehouse = await _warehouse(session, tenant)
    location = await _location(session, tenant, warehouse, code="A-03")
    product = await _product(session, tenant)
    batch = await _receive(session, tenant, actor, warehouse, location, product)
    await _release(session, tenant, actor, batch)
    assert (await _balance(session, tenant, batch.id)).available_quantity == 240

    batch.status = "blocked"
    await session.flush()
    await AvailabilityService(session).recompute_batch(tenant, batch.id)

    balance = await _balance(session, tenant, batch.id)
    assert balance.quantity == 240
    assert balance.available_quantity == 0


async def test_releasing_does_not_make_stock_in_quarantine_sellable(session, tenant, actor) -> None:
    """Gate three is a separate gate. A released batch still sitting in the
    quarantine bay has not been put away, and picking it would send someone
    to a bay that is not supposed to be picked from."""
    warehouse = await _warehouse(session, tenant)
    quarantine = await _location(
        session, tenant, warehouse, code="Q-01", location_type=LocationType.QUARANTINE.value
    )
    product = await _product(session, tenant)
    batch = await _receive(session, tenant, actor, warehouse, quarantine, product)

    await _release(session, tenant, actor, batch)

    balance = await _balance(session, tenant, batch.id)
    assert balance.quantity == 240
    assert balance.available_quantity == 0


# ----------------------------------------------------------------- gate 3


async def test_cold_chain_stock_in_a_dry_aisle_is_never_sellable(session, tenant, actor) -> None:
    """Ventoline put away in the dry aisle instead of the 2-8 °C room. The
    boxes are on the books either way, so this check is the only thing
    standing between them and a customer."""
    warehouse = await _warehouse(session, tenant)
    dry = await _location(session, tenant, warehouse, code="C-04", temperature_class="ambient")
    product = await _product(session, tenant, storage_class="refrigerated")
    batch = await _receive(session, tenant, actor, warehouse, dry, product)

    await _release(session, tenant, actor, batch)

    balance = await _balance(session, tenant, batch.id)
    assert balance.quantity == 240
    assert balance.available_quantity == 0


async def test_cold_chain_stock_in_the_cold_room_is_sellable_once_released(
    session, tenant, actor
) -> None:
    warehouse = await _warehouse(session, tenant)
    cold = await _location(
        session, tenant, warehouse, code="CF-2", temperature_class="refrigerated"
    )
    product = await _product(session, tenant, storage_class="refrigerated")
    batch = await _receive(session, tenant, actor, warehouse, cold, product)

    await _release(session, tenant, actor, batch)

    assert (await _balance(session, tenant, batch.id)).available_quantity == 240


async def test_a_controlled_substance_needs_a_secure_location(session, tenant, actor) -> None:
    """Psychotropes and stupéfiants live in a locked store. An open shelf is
    a finding at inspection, not a matter of preference."""
    warehouse = await _warehouse(session, tenant)
    shelf = await _location(session, tenant, warehouse, code="B-12", secure=False)
    product = await _product(session, tenant, storage_class="controlled")
    batch = await _receive(session, tenant, actor, warehouse, shelf, product)
    await _release(session, tenant, actor, batch)

    assert (await _balance(session, tenant, batch.id)).available_quantity == 0

    secure = await _location(session, tenant, warehouse, code="S-01", secure=True)
    inventory = InventoryService(session, actor_user_id=actor)
    await inventory.put_away(tenant, batch.id, shelf.id, secure.id, 240)

    moved = await _balance(session, tenant, batch.id, secure.id)
    assert moved.available_quantity == 240
    stayed = await _balance(session, tenant, batch.id, shelf.id)
    assert stayed.quantity == 0


async def test_a_gate_recompute_leaves_picked_stock_alone(session, tenant, actor) -> None:
    """Picking takes quantity and availability down together. A recompute
    that rebuilt availability from on-hand would put boxes already staged
    for a van back on the shelf."""
    warehouse = await _warehouse(session, tenant)
    location = await _location(session, tenant, warehouse, code="A-03")
    product = await _product(session, tenant)
    batch = await _receive(session, tenant, actor, warehouse, location, product)
    await _release(session, tenant, actor, batch)

    balance = await _balance(session, tenant, batch.id)
    balance.quantity -= 90
    balance.available_quantity -= 90
    await session.flush()

    await AvailabilityService(session).recompute_batch(tenant, batch.id)

    balance = await _balance(session, tenant, batch.id)
    assert balance.quantity == 150
    assert balance.available_quantity == 150


# ------------------------------------------------- what release will do


async def test_the_pharmacist_is_told_what_the_signature_frees(
    session: AsyncSession, tenant, actor
) -> None:
    """A lot standing in the quarantine bay frees nothing when released.

    This is the number the review screen puts above the release button. If
    it claimed the stock goes on sale and none did, the pharmacist would
    learn to distrust the screen — and the three gates only work while the
    person at gate 2 believes what gate 3 tells them.
    """
    warehouse = await _warehouse(session, tenant)
    bay = await _location(
        session, tenant, warehouse, code="QUAR", location_type=LocationType.QUARANTINE.value
    )
    product = await _product(session, tenant)
    batch = await _receive(session, tenant, actor, warehouse, bay, product, quantity=166)

    quality = QualityService(session, actor_user_id=actor, settings=get_settings())
    detail = await quality.get_batch(tenant, batch.id)

    assert [p.location_code for p in detail.placements] == [bay.location_code]
    assert detail.units_sellable_after_release == 0
    assert detail.units_held_after_release == 166
    assert detail.placements[0].failures == (GateFailure.NOT_PICKABLE_LOCATION,)


async def test_a_lot_in_a_pick_face_is_freed_in_full(session: AsyncSession, tenant, actor) -> None:
    warehouse = await _warehouse(session, tenant)
    aisle = await _location(session, tenant, warehouse, code="A-03")
    product = await _product(session, tenant)
    batch = await _receive(session, tenant, actor, warehouse, aisle, product, quantity=240)

    quality = QualityService(session, actor_user_id=actor, settings=get_settings())
    detail = await quality.get_batch(tenant, batch.id)

    assert detail.units_sellable_after_release == 240
    assert detail.units_held_after_release == 0
    assert detail.placements[0].sellable_after_release is True


async def test_the_cold_chain_is_named_before_the_signature_not_after(
    session: AsyncSession, tenant, actor
) -> None:
    """Insulin in a dry aisle: releasing it frees nothing, and says why."""
    warehouse = await _warehouse(session, tenant)
    dry = await _location(session, tenant, warehouse, code="C-04")
    product = await _product(session, tenant, storage_class="refrigerated")
    batch = await _receive(session, tenant, actor, warehouse, dry, product, quantity=80)

    quality = QualityService(session, actor_user_id=actor, settings=get_settings())
    detail = await quality.get_batch(tenant, batch.id)

    assert detail.units_sellable_after_release == 0
    assert detail.placements[0].failures == (GateFailure.WRONG_TEMPERATURE,)


async def test_a_lot_split_across_two_places_reports_each_separately(
    session: AsyncSession, tenant, actor
) -> None:
    """Half in the aisle, half still in staging. Release frees only the half
    that is put away, and the screen must not round that up."""
    warehouse = await _warehouse(session, tenant)
    aisle = await _location(session, tenant, warehouse, code="A-03")
    staging = await _location(
        session, tenant, warehouse, code="STG", location_type=LocationType.STAGING.value
    )
    product = await _product(session, tenant)

    # The whole lot lands in staging, then only part of it is put away.
    batch = await _receive(session, tenant, actor, warehouse, staging, product, quantity=160)
    service = InventoryService(session, actor_user_id=actor)
    await service.put_away(tenant, batch.id, staging.id, aisle.id, 100)
    await session.flush()

    quality = QualityService(session, actor_user_id=actor, settings=get_settings())
    detail = await quality.get_batch(tenant, batch.id)

    assert len(detail.placements) == 2
    assert detail.units_sellable_after_release == 100
    assert detail.units_held_after_release == 60


# --------------------------------------------------- the put-away working list


async def test_the_queue_is_everything_standing_where_it_cannot_be_sold(
    session: AsyncSession, tenant, actor
) -> None:
    """The warehouse's working list, and the only one it needs.

    Goods land on the dock. Until somebody moves them to a pick face that
    suits them they are stock the depot owns and cannot sell, which is the
    one number worth putting in front of a storeman.
    """
    warehouse = await _warehouse(session, tenant)
    dock = await _location(
        session, tenant, warehouse, code="REC", location_type=LocationType.STAGING.value
    )
    aisle = await _location(session, tenant, warehouse, code="A-03")
    product = await _product(session, tenant)

    waiting = await _receive(session, tenant, actor, warehouse, dock, product, quantity=450)
    await _receive(
        session, tenant, actor, warehouse, aisle, await _product(session, tenant), quantity=240
    )

    service = InventoryService(session, actor_user_id=actor)
    queue = await service.put_away_queue(tenant)

    # Only the dock line. Stock already on a pick face is not waiting.
    assert [item.batch.id for item in queue.items] == [waiting.id]
    assert queue.items[0].location.location_code == dock.location_code


async def test_the_destinations_offered_are_only_the_ones_that_suit(
    session: AsyncSession, tenant, actor
) -> None:
    """Insulin may be offered the cold room and nothing else.

    This is the rule that used to live in the browser as a second copy. A
    storeman given a dry aisle as a valid destination for insulin has been
    told by the system to ruin the stock.
    """
    warehouse = await _warehouse(session, tenant)
    dock = await _location(
        session, tenant, warehouse, code="REC", location_type=LocationType.STAGING.value
    )
    dry = await _location(session, tenant, warehouse, code="A-03")
    cold = await _location(
        session,
        tenant,
        warehouse,
        code="CF-2",
        location_type=LocationType.COLD_ROOM.value,
        temperature_class="refrigerated",
    )
    product = await _product(session, tenant, storage_class="refrigerated")
    await _receive(session, tenant, actor, warehouse, dock, product, quantity=80)

    service = InventoryService(session, actor_user_id=actor)
    queue = await service.put_away_queue(tenant)

    offered = set(queue.items[0].suitable_location_ids)
    assert cold.id in offered
    assert dry.id not in offered, "a dry aisle was offered as a home for refrigerated stock"
    assert dock.id not in offered, "the dock it is already standing on was offered as a destination"


async def test_a_controlled_substance_is_only_offered_the_locked_store(
    session: AsyncSession, tenant, actor
) -> None:
    warehouse = await _warehouse(session, tenant)
    dock = await _location(
        session, tenant, warehouse, code="REC", location_type=LocationType.STAGING.value
    )
    open_aisle = await _location(session, tenant, warehouse, code="A-03")
    cupboard = await _location(session, tenant, warehouse, code="SEC", secure=True)
    product = await _product(session, tenant, storage_class="controlled")
    await _receive(session, tenant, actor, warehouse, dock, product, quantity=60)

    service = InventoryService(session, actor_user_id=actor)
    offered = set((await service.put_away_queue(tenant)).items[0].suitable_location_ids)

    assert cupboard.id in offered
    assert open_aisle.id not in offered, "psychotropes were offered an unlocked shelf"


async def test_an_unreleased_lot_is_still_offered_somewhere_to_go(
    session: AsyncSession, tenant, actor
) -> None:
    """Put-away does not wait on the pharmacist.

    Where a carton may stand and whether it may be sold are different
    questions. Judging destinations by quality status would reject every
    shelf in the depot for a lot still under review, and the goods would
    stay on the dock until somebody signed — which is how a dock fills up.
    """
    warehouse = await _warehouse(session, tenant)
    dock = await _location(
        session, tenant, warehouse, code="REC", location_type=LocationType.STAGING.value
    )
    aisle = await _location(session, tenant, warehouse, code="A-03")
    product = await _product(session, tenant)
    batch = await _receive(session, tenant, actor, warehouse, dock, product, quantity=450)

    assert batch.quality_status != BatchQualityStatus.RELEASED.value

    service = InventoryService(session, actor_user_id=actor)
    offered = set((await service.put_away_queue(tenant)).items[0].suitable_location_ids)

    assert aisle.id in offered


# ------------------------------------------------ what the pharmacy is offered


async def _portal_units(session: AsyncSession, tenant, pharmacy_id, product_id) -> int:
    """The number the portal catalogue would show for this product.

    Runs the catalogue's own availability subquery rather than a
    reimplementation of it, so the test fails if that query changes shape.
    """
    from app.domains.portal.service import PortalService

    rows = await session.execute(
        PortalService._availability_statement(tenant, date.today())  # noqa: SLF001
    )
    return next((int(units) for pid, units in rows.all() if pid == product_id), 0)


async def test_a_released_lot_still_on_the_dock_is_not_offered_for_sale(
    session: AsyncSession, tenant, actor
) -> None:
    """Gate two without gate three is not sellable stock.

    The pharmacist signed; nobody has moved the carton. The catalogue used
    to sum physical quantity of released lots, which offered a pharmacy
    goods that could not be picked — the depot overselling itself.
    """
    warehouse = await _warehouse(session, tenant)
    dock = await _location(
        session, tenant, warehouse, code="REC", location_type=LocationType.STAGING.value
    )
    product = await _product(session, tenant)
    batch = await _receive(session, tenant, actor, warehouse, dock, product, quantity=450)
    await _release(session, tenant, actor, batch)

    balance = await _balance(session, tenant, batch.id, dock.id)
    assert balance.quantity == 450, "the stock is really there"
    assert balance.available_quantity == 0, "and gate three has not let it through"

    assert await _portal_units(session, tenant, None, product.id) == 0


async def test_a_released_lot_on_a_pick_face_is_offered_in_full(
    session: AsyncSession, tenant, actor
) -> None:
    warehouse = await _warehouse(session, tenant)
    aisle = await _location(session, tenant, warehouse, code="A-03")
    product = await _product(session, tenant)
    batch = await _receive(session, tenant, actor, warehouse, aisle, product, quantity=240)
    await _release(session, tenant, actor, batch)

    assert await _portal_units(session, tenant, None, product.id) == 240
