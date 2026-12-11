"""Triggers that were defined, given an owner and an SLA, and never fired.

Each test here starts from the condition as it happens in the depot and
checks that the right person ends up with an Action, and that a second
detection of the same problem does not hand them a second one.
"""

from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.domains.actions.models import Action
from app.domains.actions.service import ActionService
from app.domains.actions.sweeps import run_detection_sweeps
from app.domains.actions.triggers import ActionTrigger
from app.domains.credit_control.models import ReceivableGracePeriod
from app.domains.credit_control.schemas import PaymentTermsUpdate
from app.domains.credit_control.service import CreditControlService, CreditControlValidation
from app.domains.fulfillment.schemas import FulfillmentCreate
from app.domains.fulfillment.service import FulfillmentService
from app.domains.inventory.models import (
    InventoryBalance,
    LocationStatus,
    LocationType,
    StockLocation,
)
from app.domains.inventory.schemas import StockTransferCreate
from app.domains.inventory.service import InventoryService
from app.domains.quality.models import QualityCertificate
from app.domains.quality.service import QualityService
from app.domains.receivables.schemas import InvoiceCreate
from app.domains.receivables.service import ReceivablesService
from tests import test_order_pipeline as pipeline
from tests.test_order_pipeline import POSTGRES, Depot

# The depot these tests stand in is the one the order pipeline tests build:
# a warehouse, a pick face, a priced product, a pharmacy and a received lot.
session = pipeline.session
tenant = pipeline.tenant
actor = pipeline.actor
depot = pipeline.depot

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(not POSTGRES, reason="requires a live PostgreSQL"),
]


async def _actions(session, tenant_id, trigger: ActionTrigger) -> list[Action]:
    return list(
        await session.scalars(
            select(Action).where(
                Action.tenant_id == tenant_id, Action.trigger_code == trigger.value
            )
        )
    )


async def _certificate(depot: Depot, *, expiry: date | None, kind: str = "analyse") -> None:
    depot.session.add(
        QualityCertificate(
            tenant_id=depot.tenant,
            batch_id=depot.batch.id,
            product_id=depot.product.id,
            certificate_type=kind,
            issuing_entity="Laboratoire de contrôle",
            issue_date=date.today() - timedelta(days=400),
            expiry_date=expiry,
            original_filename="certificat.pdf",
            uploaded_by=depot.actor,
        )
    )
    await depot.session.flush()


async def _sweep(depot: Depot, today: date | None = None):
    return await run_detection_sweeps(
        depot.session, depot.tenant, ActionService(depot.session), today or date.today()
    )


# ------------------------------------------------------- rejected on a shelf


async def test_a_rejected_lot_on_a_pick_face_goes_to_the_pharmacist(depot, session) -> None:
    quality = QualityService(session, actor_user_id=depot.actor, settings=_settings())
    await quality.reject_batch(depot.tenant, depot.batch.id)

    raised = await _actions(
        session, depot.tenant, ActionTrigger.BATCH_UNRELEASED_IN_SELLABLE_LOCATION
    )
    assert len(raised) == 1
    assert raised[0].source_id == depot.batch.id


async def test_a_lot_awaiting_release_on_a_pick_face_raises_nothing(depot, session) -> None:
    """Put-away before release is how this depot works. Raising on it
    would raise on every delivery."""
    assert depot.batch.quality_status == "quarantined"
    assert (
        await _actions(session, depot.tenant, ActionTrigger.BATCH_UNRELEASED_IN_SELLABLE_LOCATION)
        == []
    )


async def test_moving_released_stock_into_quarantine_takes_it_off_sale(depot, session) -> None:
    """A transfer used to carry availability with it, wherever it went."""
    await depot.release()
    bay = StockLocation(
        tenant_id=depot.tenant,
        warehouse_id=depot.warehouse.id,
        location_code=f"Q-{uuid4().hex[:4].upper()}",
        name="Quarantaine",
        location_type=LocationType.QUARANTINE.value,
        status=LocationStatus.ACTIVE.value,
        temperature_class="ambient",
    )
    session.add(bay)
    await session.flush()

    await InventoryService(session, actor_user_id=depot.actor).transfer_stock(
        depot.tenant,
        StockTransferCreate(
            source_location_id=depot.location.id,
            destination_location_id=bay.id,
            product_id=depot.product.id,
            batch_id=depot.batch.id,
            quantity=40,
        ),
    )

    moved = await session.scalar(
        select(InventoryBalance).where(
            InventoryBalance.tenant_id == depot.tenant,
            InventoryBalance.batch_id == depot.batch.id,
            InventoryBalance.location_id == bay.id,
        )
    )
    assert moved.quantity == 40
    assert moved.available_quantity == 0


# ------------------------------------------------------------- certificates


async def test_a_lot_released_without_a_certificate_raises_one(depot, session) -> None:
    await depot.release()

    raised = await _actions(session, depot.tenant, ActionTrigger.CERTIFICATE_MISSING)
    assert [a.source_id for a in raised] == [depot.batch.id]


async def test_a_lot_released_with_a_certificate_raises_nothing(depot, session) -> None:
    await _certificate(depot, expiry=None)
    await depot.release()

    assert await _actions(session, depot.tenant, ActionTrigger.CERTIFICATE_MISSING) == []


async def test_a_lapsed_certificate_on_stock_still_held_is_raised_once(depot, session) -> None:
    await _certificate(depot, expiry=date.today() - timedelta(days=1))

    first = await _sweep(depot)
    second = await _sweep(depot)

    assert first.certificates_expired == 1
    assert second.certificates_expired == 0
    assert len(await _actions(session, depot.tenant, ActionTrigger.CERTIFICATE_EXPIRED)) == 1


async def test_a_renewed_certificate_covers_the_lapsed_one(depot, session) -> None:
    await _certificate(depot, expiry=date.today() - timedelta(days=30))
    await _certificate(depot, expiry=date.today() + timedelta(days=300))

    assert (await _sweep(depot)).certificates_expired == 0


async def test_a_certificate_lapsing_today_is_still_valid_today(depot, session) -> None:
    await _certificate(depot, expiry=date.today())

    assert (await _sweep(depot)).certificates_expired == 0


async def test_a_lot_with_nothing_left_is_not_chased_for_paper(depot, session) -> None:
    await _certificate(depot, expiry=date.today() - timedelta(days=1))
    balance = await depot.balance()
    balance.quantity = 0
    balance.available_quantity = 0
    await session.flush()

    assert (await _sweep(depot)).certificates_expired == 0


# ---------------------------------------------------------- overdue payment


async def _issued_invoice(depot: Depot, session, quantity: int = 10):
    await depot.release()
    record = await depot.order(quantity)
    await depot.orders.submit_order(depot.tenant, record.order.id)
    await depot.orders.confirm_order(depot.tenant, record.order.id)
    await depot.orders.allocate_order(depot.tenant, record.order.id)
    await FulfillmentService(session, actor_user_id=depot.actor).fulfill_order(
        depot.tenant, record.order.id, FulfillmentCreate(warehouse_id=depot.warehouse.id)
    )
    receivables = ReceivablesService(session, actor_user_id=depot.actor)
    invoice = await receivables.create_invoice(depot.tenant, record.order.id, InvoiceCreate())
    # An invoice is only issued to a buyer with a NIF and an RC. Obvious
    # zeros, never a plausible real number.
    depot.pharmacy.tax_id = "000000000000000"
    depot.pharmacy.register_number = "00/00-0000000X00"
    await session.flush()
    issued = await receivables.issue_invoice(depot.tenant, invoice.invoice.id)
    return issued.invoice


async def test_an_invoice_past_its_due_date_goes_to_the_comptable_once(depot, session) -> None:
    invoice = await _issued_invoice(depot, session)
    after_due = invoice.due_date + timedelta(days=3)

    first = await _sweep(depot, after_due)
    second = await _sweep(depot, after_due)

    assert (first.payments_overdue, second.payments_overdue) == (1, 0)
    raised = await _actions(session, depot.tenant, ActionTrigger.PAYMENT_OVERDUE)
    assert [a.source_id for a in raised] == [invoice.id]


async def test_an_invoice_on_its_due_date_is_not_overdue(depot, session) -> None:
    invoice = await _issued_invoice(depot, session)

    assert (await _sweep(depot, invoice.due_date)).payments_overdue == 0


async def test_grace_granted_by_the_comptable_holds_the_action_back(depot, session) -> None:
    invoice = await _issued_invoice(depot, session)
    after_due = invoice.due_date + timedelta(days=3)
    session.add(
        ReceivableGracePeriod(
            tenant_id=depot.tenant,
            pharmacy_id=depot.pharmacy.id,
            invoice_id=invoice.id,
            contact_attempt_id=await _contact(depot, session, invoice.id),
            granted_by=depot.actor,
            granted_at=invoice.created_at,
            grace_days_snapshot=7,
            grace_until=after_due + timedelta(days=4),
            reason="Promesse de paiement",
        )
    )
    await session.flush()

    assert (await _sweep(depot, after_due)).payments_overdue == 0
    assert (await _sweep(depot, after_due + timedelta(days=5))).payments_overdue == 1


async def _contact(depot: Depot, session, invoice_id):
    from app.domains.credit_control.models import ReceivableContactAttempt

    attempt = ReceivableContactAttempt(
        tenant_id=depot.tenant,
        pharmacy_id=depot.pharmacy.id,
        invoice_id=invoice_id,
        actor_user_id=depot.actor,
        channel="phone",
        outcome="promised",
    )
    session.add(attempt)
    await session.flush()
    return attempt.id


# ------------------------------------------------------------- credit limit


def _credit(depot: Depot) -> CreditControlService:
    return CreditControlService(depot.session, actor_user_id=depot.actor, request_id="test")


async def _confirmed(depot: Depot, quantity: int):
    record = await depot.order(quantity)
    await depot.orders.submit_order(depot.tenant, record.order.id)
    await depot.orders.confirm_order(depot.tenant, record.order.id)
    return record


async def test_no_limit_set_means_nothing_is_raised(depot, session) -> None:
    await depot.release()
    await _confirmed(depot, 100)

    assert await _actions(session, depot.tenant, ActionTrigger.CREDIT_LIMIT_EXCEEDED) == []


async def test_an_order_that_takes_a_customer_over_their_limit_is_raised(depot, session) -> None:
    """Two orders of 10 boxes at 1840.00 each: the first fits under 30000,
    the second, counted with the first, does not."""
    await depot.release()
    await _credit(depot).update_terms(
        depot.tenant, PaymentTermsUpdate(credit_limit=Decimal("30000.00")), depot.pharmacy.id
    )

    await _confirmed(depot, 10)
    assert await _actions(session, depot.tenant, ActionTrigger.CREDIT_LIMIT_EXCEEDED) == []

    second = await _confirmed(depot, 10)
    raised = await _actions(session, depot.tenant, ActionTrigger.CREDIT_LIMIT_EXCEEDED)
    assert [a.source_id for a in raised] == [second.order.id]
    # Raised, not refused: whether to stop the sale is the business's call.
    assert second.order.status == "confirmed"


async def test_a_limit_can_be_cleared_and_is_not_a_tenant_setting(depot, session) -> None:
    credit = _credit(depot)
    terms = await credit.update_terms(
        depot.tenant, PaymentTermsUpdate(credit_limit=Decimal("5000.00")), depot.pharmacy.id
    )
    assert terms.credit_limit == Decimal("5000.00")

    terms = await credit.update_terms(
        depot.tenant, PaymentTermsUpdate(credit_limit=None), depot.pharmacy.id
    )
    assert terms.credit_limit is None

    with pytest.raises(CreditControlValidation):
        await credit.update_terms(depot.tenant, PaymentTermsUpdate(credit_limit=Decimal("1")))


def _settings():
    from app.core.config import get_settings

    return get_settings()


async def test_the_order_screen_sees_the_limit_and_what_is_owed(depot, session) -> None:
    """What the person taking an order sees before confirming it."""
    await depot.release()
    assert await depot.orders.credit_position(depot.tenant, depot.pharmacy.id) == (
        None,
        Decimal("0"),
        False,
    )
    await _credit(depot).update_terms(
        depot.tenant, PaymentTermsUpdate(credit_limit=Decimal("30000.00")), depot.pharmacy.id
    )
    await depot.order(10)  # a draft commits nothing
    await _confirmed(depot, 10)
    limit, exposure, on_hold = await depot.orders.credit_position(depot.tenant, depot.pharmacy.id)
    assert (limit, exposure, on_hold) == (Decimal("30000.00"), Decimal("18400.00"), False)
