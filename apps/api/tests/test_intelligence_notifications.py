from datetime import date, timedelta
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from app.domains.intelligence.schemas import DateRangeKey
from app.domains.intelligence.service import resolve_date_range
from app.domains.notifications.models import ApplicationEvent, NotificationSeverity
from app.domains.notifications.service import NotificationService, NotificationValidation


def test_date_ranges_are_bounded_and_utc_safe() -> None:
    result = resolve_date_range(DateRangeKey.LAST_7_DAYS, None, None)
    assert (result.end - result.start).days == 6
    assert result.start_at.tzinfo is not None
    with pytest.raises(ValueError):
        resolve_date_range(DateRangeKey.CUSTOM, date.today() - timedelta(days=367), date.today())
    with pytest.raises(ValueError):
        resolve_date_range(DateRangeKey.CUSTOM, date.today(), date.today() + timedelta(days=1))


@pytest.mark.anyio
async def test_notification_event_is_deduplicated_and_metadata_is_bounded() -> None:
    session = Mock()
    existing = ApplicationEvent(
        tenant_id=uuid4(),
        event_type="inventory.low_stock",
        aggregate_type="product",
        deduplication_key="low-stock:product:1",
    )
    session.scalar = AsyncMock(side_effect=[None, existing])
    session.flush = AsyncMock()
    service = NotificationService(session, uuid4())
    tenant_id = uuid4()
    await service.emit(
        tenant_id=tenant_id,
        event_type="inventory.low_stock",
        aggregate_type="product",
        aggregate_id=uuid4(),
        deduplication_key="low-stock:product:1",
        notification_type="inventory.low_stock",
        title="Low stock",
        message="Stock requires attention.",
        severity=NotificationSeverity.WARNING,
        required_permission="inventory.read",
        metadata={"available_units": 0},
    )
    assert len(session.add.call_args_list) == 2
    assert session.add.call_args_list[0].args[0].event_metadata == {"available_units": 0}
    assert (
        await service.emit(
            tenant_id=tenant_id,
            event_type="inventory.low_stock",
            aggregate_type="product",
            aggregate_id=uuid4(),
            deduplication_key="low-stock:product:1",
            notification_type="inventory.low_stock",
            title="Low stock",
            message="Stock requires attention.",
            severity=NotificationSeverity.WARNING,
            required_permission="inventory.read",
        )
        is existing
    )
    assert len(session.add.call_args_list) == 2
    with pytest.raises(NotificationValidation):
        await service.emit(
            tenant_id=tenant_id,
            event_type="inventory.low_stock",
            aggregate_type="product",
            aggregate_id=uuid4(),
            deduplication_key="x",
            notification_type="inventory.low_stock",
            title="Low stock",
            message="Stock requires attention.",
            severity=NotificationSeverity.WARNING,
            required_permission="inventory.read",
            metadata={"unsafe": object()},
        )
