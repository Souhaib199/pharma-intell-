"""Destroying depot stock: asked for, signed off by someone else, then proven.

Lots are received through the real receiving service. An expired lot is made
by moving its expiry date into the past afterwards, because the receiving
gate rightly refuses to take in stock that has already expired.
"""

from datetime import date, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.domains.actions.models import Action
from app.domains.actions.service import ActionService
from app.domains.actions.sweeps import run_detection_sweeps
from app.domains.actions.triggers import ActionTrigger
from app.domains.inventory.destruction import (
    DestructionConflict,
    DestructionService,
    list_destructions,
)
from app.domains.inventory.models import (
    Batch,
    DestructionReason,
    DestructionStatus,
    InventoryBalance,
    LocationStatus,
    LocationType,
    MovementType,
    StockLocation,
    StockMovement,
)
from app.domains.inventory.schemas import DestructionRecordCreate
from app.domains.users.models import User
from app.main import create_app
from tests import test_order_pipeline as pipeline
from tests.test_near_expiry import _lot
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


async def _pharmacist(depot: Depot):
    handle = uuid4().hex[:8]
    user = User(
        tenant_id=depot.tenant,
        email=f"pharmacien-{handle}@atpharm.dz",
        normalized_email=f"pharmacien-{handle}@atpharm.dz",
        first_name="Karim",
        last_name="Benali",
    )
    depot.session.add(user)
    await depot.session.flush()
    return user.id


async def _expired_lot(depot: Depot, quantity: int = 50, location=None) -> Batch:
    lot = await _lot(depot, days=200, quantity=quantity, location=location)
    lot.expiry_date = TODAY - timedelta(days=3)
    await depot.session.flush()
    return lot


async def _quarantine(depot: Depot) -> StockLocation:
    location = StockLocation(
        tenant_id=depot.tenant,
        warehouse_id=depot.location.warehouse_id,
        location_code=f"Q-{uuid4().hex[:4].upper()}",
        name="Quarantaine",
        location_type=LocationType.QUARANTINE.value,
        status=LocationStatus.ACTIVE.value,
        temperature_class="ambient",
    )
    depot.session.add(location)
    await depot.session.flush()
    return location


async def _on_hand(depot: Depot, location: StockLocation, lot: Batch) -> int:
    balance = await depot.session.scalar(
        select(InventoryBalance).where(
            InventoryBalance.tenant_id == depot.tenant,
            InventoryBalance.location_id == location.id,
            InventoryBalance.batch_id == lot.id,
        )
    )
    return balance.quantity if balance else 0


def _desk(depot: Depot) -> DestructionService:
    return DestructionService(depot.session, actor_user_id=depot.actor)


async def _ask(depot: Depot, lot: Batch, quantity: int, **kwargs):
    return await _desk(depot).request(
        depot.tenant,
        location_id=kwargs.pop("location", depot.location).id,
        batch_id=lot.id,
        quantity=quantity,
        reason=kwargs.pop("reason", DestructionReason.EXPIRED),
        notes=kwargs.pop("notes", None),
        today=TODAY,
    )


async def test_stock_leaves_only_once_destroyed_and_the_ledger_says_why(depot) -> None:
    lot = await _expired_lot(depot)
    record = await _ask(depot, lot, 20)
    assert record.status == DestructionStatus.REQUESTED
    assert await _on_hand(depot, depot.location, lot) == 50

    pharmacist = await _pharmacist(depot)
    await DestructionService(depot.session, actor_user_id=pharmacist).approve(
        depot.tenant, record.id
    )
    assert await _on_hand(depot, depot.location, lot) == 50

    await _desk(depot).record_destroyed(
        depot.tenant,
        record.id,
        destruction_date=TODAY - timedelta(days=1),
        certificate_reference=" PV-TEST-0001 ",
        carried_out_by="Prestataire de test",
        today=TODAY,
    )
    assert await _on_hand(depot, depot.location, lot) == 30

    movement = await depot.session.scalar(
        select(StockMovement).where(
            StockMovement.tenant_id == depot.tenant,
            StockMovement.batch_id == lot.id,
            StockMovement.movement_type == MovementType.DESTRUCTION.value,
        )
    )
    assert movement is not None
    assert movement.quantity == 20
    assert movement.source_location_id == depot.location.id
    assert movement.reference == "PV-TEST-0001"

    [row] = await list_destructions(depot.session, depot.tenant, destruction_id=record.id)
    assert row.status == DestructionStatus.DESTROYED
    assert row.approved_by == pharmacist
    assert row.destroyed_by == depot.actor
    assert row.stock_movement_id == movement.id
    assert row.certificate_reference == "PV-TEST-0001"
    # Received without a purchase order, so there is no cost to write off,
    # and the record says so instead of guessing one.
    assert row.unit_cost is None
    assert row.written_off_value is None


async def test_the_person_who_asked_cannot_sign_it_off(depot) -> None:
    lot = await _expired_lot(depot)
    record = await _ask(depot, lot, 10)
    with pytest.raises(DestructionConflict):
        await _desk(depot).approve(depot.tenant, record.id)


async def test_nothing_is_destroyed_without_sign_off(depot) -> None:
    lot = await _expired_lot(depot)
    record = await _ask(depot, lot, 10)
    with pytest.raises(DestructionConflict):
        await _desk(depot).record_destroyed(
            depot.tenant,
            record.id,
            destruction_date=TODAY,
            certificate_reference="PV-TEST-0002",
            carried_out_by=None,
            today=TODAY,
        )
    assert await _on_hand(depot, depot.location, lot) == 50


async def test_a_cancelled_request_stays_on_record_and_frees_the_stock(depot) -> None:
    lot = await _expired_lot(depot)
    record = await _ask(depot, lot, 50)
    with pytest.raises(DestructionConflict):
        await _ask(depot, lot, 1)

    await _desk(depot).cancel(depot.tenant, record.id, "Lot repris par le fournisseur")
    pharmacist = await _pharmacist(depot)
    with pytest.raises(DestructionConflict):
        await DestructionService(depot.session, actor_user_id=pharmacist).approve(
            depot.tenant, record.id
        )
    [row] = await list_destructions(depot.session, depot.tenant, destruction_id=record.id)
    assert row.status == DestructionStatus.CANCELLED
    assert row.cancellation_reason == "Lot repris par le fournisseur"

    again = await _ask(depot, lot, 50)
    assert again.status == DestructionStatus.REQUESTED


async def test_saleable_stock_on_a_pick_face_cannot_be_put_forward(depot) -> None:
    lot = await _lot(depot, days=200, quantity=40)
    with pytest.raises(DestructionConflict):
        await _ask(depot, lot, 5, reason=DestructionReason.EXPIRED)
    with pytest.raises(DestructionConflict):
        await _ask(depot, lot, 5, reason=DestructionReason.REJECTED)
    with pytest.raises(DestructionConflict):
        await _ask(depot, lot, 5, reason=DestructionReason.DAMAGED)


async def test_damaged_stock_can_go_once_it_is_in_quarantine(depot) -> None:
    quarantine = await _quarantine(depot)
    lot = await _lot(depot, days=200, quantity=12, location=quarantine, released=False)
    record = await _ask(depot, lot, 4, reason=DestructionReason.DAMAGED, location=quarantine)
    assert record.warehouse_id == quarantine.warehouse_id

    with pytest.raises(DestructionConflict):
        await _ask(depot, lot, 1, reason=DestructionReason.OTHER, location=quarantine)
    other = await _ask(
        depot, lot, 1, reason=DestructionReason.OTHER, location=quarantine, notes="Étui écrasé"
    )
    assert other.notes == "Étui écrasé"


async def test_stock_that_moved_after_sign_off_is_not_destroyed_twice(depot) -> None:
    lot = await _expired_lot(depot, quantity=10)
    record = await _ask(depot, lot, 10)
    pharmacist = await _pharmacist(depot)
    await DestructionService(depot.session, actor_user_id=pharmacist).approve(
        depot.tenant, record.id
    )
    balance = await depot.session.scalar(
        select(InventoryBalance).where(
            InventoryBalance.tenant_id == depot.tenant,
            InventoryBalance.location_id == depot.location.id,
            InventoryBalance.batch_id == lot.id,
        )
    )
    balance.quantity = 4
    balance.available_quantity = min(balance.available_quantity, 4)
    await depot.session.flush()
    with pytest.raises(DestructionConflict):
        await _desk(depot).record_destroyed(
            depot.tenant,
            record.id,
            destruction_date=TODAY,
            certificate_reference="PV-TEST-0003",
            carried_out_by=None,
            today=TODAY,
        )
    with pytest.raises(DestructionConflict):
        await _desk(depot).record_destroyed(
            depot.tenant,
            record.id,
            destruction_date=TODAY + timedelta(days=1),
            certificate_reference="PV-TEST-0003",
            carried_out_by=None,
            today=TODAY,
        )


async def test_expired_stock_nobody_put_forward_raises_an_action(depot) -> None:
    covered = await _expired_lot(depot, quantity=8)
    await _ask(depot, covered, 8)
    forgotten = await _expired_lot(depot, quantity=6)

    actions = ActionService(depot.session)
    counts = await run_detection_sweeps(depot.session, depot.tenant, actions, TODAY)
    assert counts.expired_stock_on_hand == 1
    again = await run_detection_sweeps(depot.session, depot.tenant, actions, TODAY)
    assert again.expired_stock_on_hand == 0

    raised = list(
        await depot.session.scalars(
            select(Action).where(
                Action.tenant_id == depot.tenant,
                Action.trigger_code == ActionTrigger.EXPIRED_STOCK_ON_HAND.value,
            )
        )
    )
    assert [action.source_id for action in raised] == [forgotten.id]
    assert "6 unité(s)" in raised[0].description
    assert "préparation" in raised[0].description


def test_a_certificate_reference_is_required() -> None:
    with pytest.raises(ValidationError):
        DestructionRecordCreate(destruction_date=TODAY, certificate_reference="   ")


def test_the_routes_are_served() -> None:
    paths = set(create_app().openapi()["paths"])
    assert "/api/v1/inventory/destructions" in paths
    assert "/api/v1/inventory/destructions/{destruction_id}/approve" in paths
    assert "/api/v1/inventory/destructions/{destruction_id}/destroyed" in paths
    assert "/api/v1/inventory/destructions/{destruction_id}/cancel" in paths
