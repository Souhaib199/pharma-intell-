from datetime import timedelta
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from app.core.config import Settings
from app.db.mixins import utc_now
from app.domains.notifications.models import NotificationAudience, NotificationSeverity
from app.domains.notifications.service import NotificationService
from app.domains.portal.models import PortalUser
from app.domains.portal.service import PortalAuthService


@pytest.mark.anyio
async def test_portal_lifecycle_notification_fanout_is_customer_safe_and_deduplicated() -> None:
    session = Mock()
    portal_user_id = uuid4()
    session.scalar = AsyncMock(side_effect=[None, None, None])
    session.execute = AsyncMock(return_value=Mock(all=lambda: [(portal_user_id,)]))
    session.flush = AsyncMock()
    session.add = Mock()
    service = NotificationService(session, uuid4())

    await service.emit_portal_for_pharmacy(
        tenant_id=uuid4(),
        pharmacy_id=uuid4(),
        event_type="order_confirmed",
        aggregate_type="sales_order",
        aggregate_id=uuid4(),
        notification_type="order_confirmed",
        title="Order confirmed",
        message="Your order was confirmed by the distributor.",
        severity=NotificationSeverity.SUCCESS,
        entity_type="order",
        entity_id=uuid4(),
    )

    notification = session.add.call_args_list[-1].args[0]
    assert notification.audience == NotificationAudience.PORTAL.value
    assert notification.required_permission == "notification.read"
    assert notification.entity_type == "order"
    assert notification.deduplication_key.endswith(str(portal_user_id))
    assert "supplier" not in notification.message.lower()


@pytest.mark.anyio
async def test_password_reset_raw_token_is_not_persisted() -> None:
    session = Mock()
    session.execute = AsyncMock()
    session.flush = AsyncMock()
    session.add = Mock()
    service = PortalAuthService(session, Settings(app_env="test"))
    user = PortalUser(
        id=uuid4(),
        tenant_id=uuid4(),
        email="portal@example.com",
        normalized_email="portal@example.com",
        password_hash="hash",
    )

    reset, raw_token = await service._create_password_reset(user, uuid4(), None)

    assert len(raw_token) >= 40
    assert reset.token_hash != raw_token
    assert len(reset.token_hash) == 64
    assert reset.expires_at >= utc_now() + timedelta(seconds=1790)
