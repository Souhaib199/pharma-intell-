"""Short-dated lots: which will sell in time, which will not, and the options.

The depot here is the order pipeline's. Its own lot is long-dated and not
released, so it never shows up; each test receives the short-dated lots it
needs and records the depot's past shipments directly, because the history
is the input being tested, not the pick-and-pack that produced it.
"""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.domains.actions.models import Action
from app.domains.actions.service import ActionService
from app.domains.actions.sweeps import run_detection_sweeps
from app.domains.actions.triggers import ActionTrigger
from app.domains.inventory import near_expiry
from app.domains.inventory.models import (
    Batch,
    LocationStatus,
    LocationType,
    MovementType,
    StockLocation,
    StockMovement,
    Warehouse,
    WarehouseStatus,
)
from app.domains.inventory.near_expiry import NearExpiryService, evaluate
from app.domains.inventory.schemas import NearExpirySettingsUpdate, StockReceiptCreate
from app.domains.inventory.service import InventoryService
from app.domains.quality.models import InspectionStatus, QualityInspection
from app.domains.quality.service import QualityService
from tests import test_order_pipeline as pipeline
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


async def _configure(depot: Depot, *, review: int = 90, shelf: int = 30, lookback: int = 30):
    await NearExpiryService(depot.session, actor_user_id=depot.actor).update_settings(
        depot.tenant,
        {
            "near_expiry_review_days": review,
            "pharmacy_shelf_days": shelf,
            "demand_lookback_days": lookback,
        },
    )


async def _lot(
    depot: Depot,
    *,
    days: int,
    quantity: int,
    location: StockLocation | None = None,
    released: bool = True,
) -> Batch:
    location = location or depot.location
    receipt = await InventoryService(depot.session, actor_user_id=depot.actor).receive_stock(
        depot.tenant,
        StockReceiptCreate(
            warehouse_id=location.warehouse_id,
            location_id=location.id,
            product_id=depot.product.id,
            quantity=quantity,
            batch_number=f"AMX-{uuid4().hex[:6].upper()}",
            expiry_date=TODAY + timedelta(days=days),
            reference="BL-TEST",
        ),
    )
    batch = receipt.balances[0].batch
    if released:
        await _release(depot, batch)
    return batch


async def _release(depot: Depot, batch: Batch) -> None:
    """Through the pharmacist's own steps, so the lot is really on sale."""
    depot.session.add(
        QualityInspection(
            tenant_id=depot.tenant,
            batch_id=batch.id,
            product_id=depot.product.id,
            test_type="identity",
            status=InspectionStatus.PASSED.value,
            test_date=datetime.now(UTC),
            created_by=depot.actor,
        )
    )
    await depot.session.flush()
    quality = QualityService(depot.session, actor_user_id=depot.actor, settings=get_settings())
    await quality.start_review(depot.tenant, batch.id)
    await quality.release_batch(depot.tenant, batch.id)


async def _shipped(depot: Depot, quantity: int, location: StockLocation | None = None) -> None:
    """Record that the depot shipped this much of the product last week."""
    depot.session.add(
        StockMovement(
            tenant_id=depot.tenant,
            product_id=depot.product.id,
            batch_id=depot.batch.id,
            source_location_id=(location or depot.location).id,
            quantity=quantity,
            movement_type=MovementType.ORDER_FULFILLMENT.value,
            actor_user_id=depot.actor,
            occurred_at=datetime.now(UTC) - timedelta(days=7),
        )
    )
    await depot.session.flush()


async def _second_depot(depot: Depot) -> StockLocation:
    warehouse = Warehouse(
        tenant_id=depot.tenant,
        warehouse_code=f"W{uuid4().hex[:6].upper()}",
        name="Dépôt Oran",
        status=WarehouseStatus.ACTIVE.value,
        country_code="DZ",
    )
    depot.session.add(warehouse)
    await depot.session.flush()
    location = StockLocation(
        tenant_id=depot.tenant,
        warehouse_id=warehouse.id,
        location_code=f"B01-{uuid4().hex[:4].upper()}",
        name="B-01",
        location_type=LocationType.STORAGE.value,
        status=LocationStatus.ACTIVE.value,
        temperature_class="ambient",
    )
    depot.session.add(location)
    await depot.session.flush()
    return location


def _item(report, batch: Batch):
    return next((item for item in report.items if item.batch_id == batch.id), None)


async def test_nothing_runs_until_all_three_figures_are_set(depot) -> None:
    await _lot(depot, days=40, quantity=100)
    report = await evaluate(depot.session, depot.tenant, TODAY)
    assert not report.configured
    assert report.settings.missing == list(near_expiry.SETTING_NAMES)
    assert report.items == []

    await NearExpiryService(depot.session, actor_user_id=depot.actor).update_settings(
        depot.tenant, {"pharmacy_shelf_days": 30, "demand_lookback_days": 30}
    )
    counts = await run_detection_sweeps(
        depot.session, depot.tenant, ActionService(depot.session), TODAY
    )
    assert counts.near_expiry_at_risk == 0
    report = await evaluate(depot.session, depot.tenant, TODAY)
    assert report.settings.missing == ["near_expiry_review_days"]


async def test_a_lot_the_depot_will_sell_in_time_is_not_news(depot) -> None:
    await _configure(depot)
    lot = await _lot(depot, days=60, quantity=100)
    await _shipped(depot, 300)  # ten a day; thirty days to sell a hundred
    report = await evaluate(depot.session, depot.tenant, TODAY)
    assert report.configured
    assert _item(report, lot) is None


async def test_a_lot_that_will_not_sell_is_raised_once_with_its_numbers(depot) -> None:
    await _configure(depot)
    lot = await _lot(depot, days=60, quantity=100)
    await _shipped(depot, 30)  # one a day

    report = await evaluate(depot.session, depot.tenant, TODAY)
    item = _item(report, lot)
    assert item is not None
    assert item.sellable_days == 30
    assert item.demand_per_day == Decimal("1.00")
    assert item.forecast == 30
    assert item.at_risk == 70
    assert item.transfers == []
    assert item.after_transfers == 70
    assert item.provision_units == 70

    actions = ActionService(depot.session)
    first = await run_detection_sweeps(depot.session, depot.tenant, actions, TODAY)
    second = await run_detection_sweeps(depot.session, depot.tenant, actions, TODAY)
    assert (first.near_expiry_at_risk, second.near_expiry_at_risk) == (1, 0)
    raised = list(
        await depot.session.scalars(
            select(Action).where(
                Action.tenant_id == depot.tenant,
                Action.trigger_code == ActionTrigger.NEAR_EXPIRY_AT_RISK.value,
            )
        )
    )
    assert len(raised) == 1
    assert "70 unités" in raised[0].title
    assert "à risque 70" in raised[0].description
    assert "vérifier le contrat" in raised[0].description


async def test_a_lot_past_its_review_window_is_left_alone(depot) -> None:
    await _configure(depot, review=90)
    lot = await _lot(depot, days=120, quantity=100)
    report = await evaluate(depot.session, depot.tenant, TODAY)
    assert _item(report, lot) is None


async def test_unreleased_and_expired_lots_are_not_this_checks_business(depot) -> None:
    await _configure(depot)
    quarantined = await _lot(depot, days=40, quantity=100, released=False)
    expired = await _lot(depot, days=40, quantity=100)
    expired.expiry_date = TODAY - timedelta(days=1)
    await depot.session.flush()
    report = await evaluate(depot.session, depot.tenant, TODAY)
    assert _item(report, quarantined) is None
    assert _item(report, expired) is None


async def test_demand_goes_to_the_lot_that_expires_first(depot) -> None:
    """Two lots of one product must not both count the same month of sales."""
    await _configure(depot, shelf=10)
    sooner = await _lot(depot, days=40, quantity=100)
    later = await _lot(depot, days=70, quantity=100)
    await _shipped(depot, 60)  # two a day

    report = await evaluate(depot.session, depot.tenant, TODAY)
    first, second = _item(report, sooner), _item(report, later)
    assert (first.forecast, first.at_risk) == (60, 40)
    # 60 days to sell at two a day is 120, but the first lot takes 60 of it.
    assert second.demand_before_deadline == 120
    assert second.claimed_by_earlier_lots == 60
    assert (second.forecast, second.at_risk) == (60, 40)


async def test_a_product_shelf_time_overrides_the_tenants(depot) -> None:
    await _configure(depot, shelf=30)
    lot = await _lot(depot, days=60, quantity=100)
    await _shipped(depot, 30)
    service = NearExpiryService(depot.session, actor_user_id=depot.actor)
    assert await service.set_product_shelf_days(depot.tenant, depot.product.id, 50) == 50

    item = _item(await evaluate(depot.session, depot.tenant, TODAY), lot)
    assert (item.pharmacy_shelf_days, item.sellable_days, item.at_risk) == (50, 10, 90)

    await service.set_product_shelf_days(depot.tenant, depot.product.id, None)
    item = _item(await evaluate(depot.session, depot.tenant, TODAY), lot)
    assert item.pharmacy_shelf_days == 30


async def test_reserved_stock_is_not_at_risk(depot) -> None:
    await _configure(depot)
    lot = await _lot(depot, days=60, quantity=100)
    record = await depot.order(25)
    await depot.orders.submit_order(depot.tenant, record.order.id)
    await depot.orders.confirm_order(depot.tenant, record.order.id)
    await depot.orders.allocate_order(depot.tenant, record.order.id)

    item = _item(await evaluate(depot.session, depot.tenant, TODAY), lot)
    assert (item.reserved, item.forecast, item.at_risk) == (25, 0, 75)
    # And the pharmacy that ordered it is the first one to offer the rest to.
    assert [target.name for target in item.targets] == ["Pharmacie Ibn Sina"]
    assert item.targets[0].quantity_ordered == 25


async def test_a_depot_that_sells_more_is_offered_the_stock_first(depot) -> None:
    await _configure(depot)
    oran = await _second_depot(depot)
    lot = await _lot(depot, days=60, quantity=100)
    await _shipped(depot, 30, location=oran)  # Oran sells one a day; Alger sells none
    await _lot(depot, days=200, quantity=10, location=oran)  # already holds ten

    item = _item(await evaluate(depot.session, depot.tenant, TODAY), lot)
    assert item.at_risk == 100
    assert len(item.transfers) == 1
    move = item.transfers[0]
    assert move.warehouse_id == oran.warehouse_id
    # Thirty days at one a day, less the ten it already holds.
    assert (move.room, move.quantity) == (20, 20)
    assert item.after_transfers == 80


async def test_without_a_purchase_cost_the_discount_and_provision_say_so(depot) -> None:
    await _configure(depot)
    lot = await _lot(depot, days=60, quantity=100)
    item = _item(await evaluate(depot.session, depot.tenant, TODAY), lot)
    assert item.discount is None
    assert item.discount_unavailable == "no_cost"
    assert item.provision_value is None


def test_the_discount_option_is_the_existing_ladder_with_its_floor() -> None:
    evaluation = near_expiry.NearExpiryEvaluation(
        batch_id=uuid4(),
        batch_number="AMX-1",
        product_id=uuid4(),
        product_name="Amoxicilline 500 mg",
        warehouse_id=uuid4(),
        warehouse_code="W1",
        expiry_date=TODAY + timedelta(days=20),
        days_to_expiry=20,
        pharmacy_shelf_days=10,
        sellable_days=10,
        demand_per_day=Decimal("0"),
        demand_before_deadline=0,
        claimed_by_earlier_lots=0,
        forecast=0,
        on_hand=100,
        reserved=0,
        at_risk=100,
        unit_cost=Decimal("1500.00"),
    )
    near_expiry._propose_discount(evaluation, Decimal("1840.00"), TODAY)
    assert evaluation.discount is not None
    # Five fortnights into the window the ladder wants 60% off; the floor at
    # cost plus 2% stops it at 1530.00.
    assert evaluation.discount.price == Decimal("1530.00")
    assert evaluation.discount.floored


async def test_settings_change_only_what_is_sent_and_can_be_cleared(depot) -> None:
    service = NearExpiryService(depot.session, actor_user_id=depot.actor)
    await _configure(depot)
    result = await service.update_settings(depot.tenant, {"pharmacy_shelf_days": None})
    assert result.pharmacy_shelf_days is None
    assert result.near_expiry_review_days == 90
    assert result.missing == ["pharmacy_shelf_days"]


def test_settings_reject_nonsense() -> None:
    with pytest.raises(ValueError):
        NearExpirySettingsUpdate(demand_lookback_days=0)
    with pytest.raises(ValueError):
        NearExpirySettingsUpdate(pharmacy_shelf_days=-1)
    assert NearExpirySettingsUpdate(pharmacy_shelf_days=None).model_fields_set == {
        "pharmacy_shelf_days"
    }


class _FakeNearExpiry:
    async def report(self, tenant_id, today):
        item = near_expiry.NearExpiryEvaluation(
            batch_id=uuid4(),
            batch_number="AMX-1",
            product_id=uuid4(),
            product_name="Amoxicilline 500 mg",
            warehouse_id=uuid4(),
            warehouse_code="W1",
            expiry_date=today + timedelta(days=60),
            days_to_expiry=60,
            pharmacy_shelf_days=30,
            sellable_days=30,
            demand_per_day=Decimal("1.00"),
            demand_before_deadline=30,
            claimed_by_earlier_lots=0,
            forecast=30,
            on_hand=100,
            reserved=0,
            at_risk=70,
            after_transfers=70,
            discount_unavailable="no_cost",
            provision_units=70,
        )
        return near_expiry.NearExpiryReport(
            evaluated_on=today,
            settings=near_expiry.NearExpirySettings(90, 30, 30),
            currency_code="DZD",
            items=[item],
        )


async def _get(path: str, permissions: frozenset[str]):
    from app.api.dependencies import get_current_authentication
    from app.api.v1.near_expiry import get_near_expiry_service
    from app.domains.auth.models import AuthSession
    from app.main import create_app
    from app.services.authentication import AuthenticatedContext, hash_session_token
    from app.services.authorization import CurrentActor

    app = create_app()
    user_id, tenant_id = uuid4(), uuid4()
    app.dependency_overrides[get_current_authentication] = lambda: AuthenticatedContext(
        actor=CurrentActor(user_id=user_id, tenant_id=tenant_id, permissions=permissions),
        user=object(),
        session=AuthSession(
            id=uuid4(),
            user_id=user_id,
            token_hash=hash_session_token("near-expiry-test-session"),
            expires_at=datetime.now(UTC),
        ),
    )
    app.dependency_overrides[get_near_expiry_service] = _FakeNearExpiry
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            return await client.get(path)
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_the_report_reads_back_with_the_options_it_could_not_check() -> None:
    response = await _get("/api/v1/inventory/near-expiry", frozenset({"inventory.read"}))
    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is True
    item = body["items"][0]
    assert item["at_risk"] == 70
    assert item["return_terms_recorded"] is False
    assert item["regulated_price_checked"] is False
    assert item["discount_unavailable"] == "no_cost"


@pytest.mark.anyio
async def test_the_report_needs_inventory_read() -> None:
    response = await _get("/api/v1/inventory/near-expiry", frozenset())
    assert response.status_code == 403
