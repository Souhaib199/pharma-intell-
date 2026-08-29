from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from app.db.base import Base
from app.db.metadata import target_metadata
from app.db.mixins import new_uuid
from app.domains.customer_segments.models import (
    PHARMACY_FEATURE_CODES,
    WorkspaceMembership,
    WorkspaceType,
)
from app.domains.customer_segments.schemas import EntitlementOverride
from app.domains.inventory.models import LocationType
from app.domains.orders.service import OrderRecord, OrdersConflict, OrderService
from app.domains.portal.service import PortalContext
from app.domains.returns.models import ReturnCategory, ReturnReceipt, ReturnStatus
from app.domains.returns.schemas import ReturnCreate, ReturnLineRequest, ReturnReceiptCreate
from app.domains.returns.service import ReturnsService, ReturnsValidation


def test_segment_and_return_tables_are_registered_with_safe_conventions() -> None:
    assert target_metadata is Base.metadata
    assert {
        "customer_workspaces",
        "workspace_memberships",
        "workspace_entitlements",
        "customer_returns",
        "return_receipts",
    } <= set(target_metadata.tables)
    assert set(PHARMACY_FEATURE_CODES) == {
        "pharmacy.management",
        "pharmacy.inventory",
        "pharmacy.reorder",
    }
    assert WorkspaceType.HOSPITAL.value == "hospital"
    assert WorkspaceMembership.__table__.c.created_at.type.timezone is True
    assert ReturnReceipt.__table__.c.created_at.type.timezone is True
    assert ReturnReceipt.__table__.c.sellable_quantity.server_default is not None


def test_return_statuses_preserve_quarantine_as_an_explicit_transition() -> None:
    assert ReturnStatus.QUARANTINED.value == "quarantined"
    assert ReturnStatus.RESTOCK_APPROVED.value == "restock_approved"
    assert EntitlementOverride(state="locked").state.value == "locked"
    assert new_uuid() != new_uuid()


@pytest.mark.anyio
async def test_reserved_only_cancellation_releases_reservations_without_stock_mutation() -> None:
    order = Mock(status="submitted")
    pharmacy = Mock(id=uuid4())
    record = OrderRecord(order=order, pharmacy=pharmacy, lines=[], reservations=[])
    session = Mock()
    session.scalar = AsyncMock(side_effect=[None, None])
    session.execute = AsyncMock()
    session.flush = AsyncMock()
    service = OrderService(session, actor_user_id=uuid4(), request_id="request-1")
    service._lock_order = AsyncMock()
    service.get_order = AsyncMock(side_effect=[record, record])
    service._record = AsyncMock()
    service._notify = AsyncMock()
    service._notify_portal = AsyncMock()

    await service.cancel_order(uuid4(), uuid4())

    reservation_update = str(
        session.execute.await_args.args[0].compile(dialect=postgresql.dialect())
    )
    assert "inventory_reservations" in reservation_update
    assert "inventory_balances" not in reservation_update
    assert order.status == "cancelled"


@pytest.mark.anyio
async def test_cancellation_is_idempotent_and_blocks_fulfilled_orders() -> None:
    cancelled = OrderRecord(
        order=Mock(status="cancelled"), pharmacy=Mock(id=uuid4()), lines=[], reservations=[]
    )
    session = Mock()
    session.scalar = AsyncMock()
    service = OrderService(session)
    service._lock_order = AsyncMock()
    service.get_order = AsyncMock(return_value=cancelled)

    assert await service.cancel_order(uuid4(), uuid4()) is cancelled
    session.scalar.assert_not_awaited()

    active = OrderRecord(
        order=Mock(status="submitted"), pharmacy=Mock(id=uuid4()), lines=[], reservations=[]
    )
    session = Mock()
    session.scalar = AsyncMock(side_effect=[uuid4(), None])
    session.execute = AsyncMock()
    service = OrderService(session)
    service._lock_order = AsyncMock()
    service.get_order = AsyncMock(return_value=active)

    with pytest.raises(OrdersConflict, match="controlled reversal"):
        await service.cancel_order(uuid4(), uuid4())
    session.execute.assert_not_awaited()


@pytest.mark.anyio
async def test_return_receipt_idempotency_stays_on_receipt_not_stock_movement(monkeypatch) -> None:
    session = AsyncMock()
    session.add = Mock()
    service = ReturnsService(session, actor_user_id=uuid4())
    return_id = uuid4()
    line = Mock(id=uuid4(), product_id=uuid4(), quantity=5)
    batch = Mock(id=uuid4())
    location = Mock(location_type=LocationType.RETURNS.value, id=uuid4())
    service._locked = AsyncMock(return_value=Mock(status="authorized", id=return_id))
    service._balance = AsyncMock(return_value=Mock(quantity=0))
    service.get_return = AsyncMock(return_value=Mock())
    service._record = AsyncMock()
    service._notify_result = AsyncMock()
    session.scalars.return_value = SimpleNamespace(all=lambda: [line])
    session.scalar = AsyncMock(side_effect=[None, 0, batch, location])
    movement = Mock()
    monkeypatch.setattr("app.domains.returns.service.StockMovement", movement)

    await service.receive(
        uuid4(),
        return_id,
        [
            ReturnReceiptCreate(
                return_line_id=line.id,
                batch_id=batch.id,
                location_id=location.id,
                quantity=5,
                idempotency_key="return-receipt-1",
            )
        ],
    )

    assert "idempotency_key" not in movement.call_args.kwargs


@pytest.mark.anyio
async def test_institution_return_notifications_use_institutional_notification_contract() -> None:
    service = ReturnsService(AsyncMock(), actor_user_id=uuid4(), request_id="request-1")
    service.notifications.emit_portal_for_institution = AsyncMock()
    tenant_id = uuid4()
    workspace_id = uuid4()
    return_id = uuid4()

    await service._notify_owner(tenant_id, workspace_id, "return_requested", return_id)

    kwargs = service.notifications.emit_portal_for_institution.await_args.kwargs
    assert kwargs["event_key"] == f"portal:institution:return:return_requested:{return_id}"
    assert kwargs["required_permission"] == "institution.commercial.orders.read"
    assert "notification_type" not in kwargs
    assert "entity_type" not in kwargs
    assert "entity_id" not in kwargs


@pytest.mark.anyio
async def test_pharmacy_return_rejects_quantity_already_consumed_by_prior_returns() -> None:
    tenant_id = uuid4()
    pharmacy_id = uuid4()
    order_id = uuid4()
    line_id = uuid4()
    order = Mock(
        tenant_id=tenant_id,
        pharmacy_id=pharmacy_id,
        id=order_id,
        status="delivered",
    )
    line = Mock(id=line_id, product_id=uuid4(), requested_quantity=10)
    session = AsyncMock()
    context = PortalContext(
        session=session,
        user=Mock(id=uuid4()),
        membership=Mock(tenant_id=tenant_id, pharmacy_id=pharmacy_id),
        pharmacy=Mock(),
    )
    session.scalar = AsyncMock(side_effect=[order, None, "delivered", 10, 6])
    session.scalars.return_value = SimpleNamespace(all=lambda: [line])
    service = ReturnsService(session, actor_user_id=context.user.id, request_id="request-1")

    with pytest.raises(ReturnsValidation, match="delivered quantity"):
        await service.request_from_portal(
            context,
            ReturnCreate(
                order_id=order_id,
                category=ReturnCategory.MEDICINE,
                reason="Concurrent return protection",
                idempotency_key="pharmacy-return-test",
                lines=[ReturnLineRequest(order_line_id=line_id, quantity=5)],
            ),
        )
