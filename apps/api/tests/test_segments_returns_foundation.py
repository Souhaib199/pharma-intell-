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
from app.domains.orders.service import OrderRecord, OrdersConflict, OrderService
from app.domains.returns.models import ReturnReceipt, ReturnStatus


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
