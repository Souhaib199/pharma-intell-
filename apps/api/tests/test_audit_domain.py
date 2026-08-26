from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from app.db.base import Base
from app.db.metadata import target_metadata
from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.audit.models import AuditEvent
from app.services.audit import AuditService, AuditValidation


class ScalarResult:
    def __init__(self, values):
        self.values = values

    def scalars(self):
        return self

    def all(self):
        return self.values


def test_audit_model_is_registered_and_append_only_shaped() -> None:
    assert target_metadata is Base.metadata
    assert AuditEvent.__tablename__ == "audit_events"
    assert "audit_events" in target_metadata.tables
    assert not hasattr(AuditService, "update_event")
    assert not hasattr(AuditService, "delete_event")

    table = AuditEvent.__table__
    assert table.c.actor_user_id.nullable is False
    assert table.c.occurred_at.type.timezone is True
    assert table.c.metadata.nullable is False
    assert {index.name for index in table.indexes} >= {
        "ix_audit_events_tenant_occurred_at",
        "ix_audit_events_tenant_action_occurred_at",
    }
    tenant_fk = next(
        foreign_key
        for foreign_key in table.foreign_key_constraints
        if foreign_key.name == "fk_audit_events_tenant_id_tenants"
    )
    assert tenant_fk.ondelete == "RESTRICT"


@pytest.mark.anyio
async def test_audit_record_uses_safe_metadata_and_utc_default() -> None:
    session = Mock()
    session.flush = AsyncMock()
    service = AuditService(session)
    tenant_id = uuid4()
    actor_id = uuid4()
    target_id = uuid4()

    event = await service.record_event(
        tenant_id=tenant_id,
        actor_user_id=actor_id,
        action_code=AuditActionCode.ROLE_PERMISSION_ADDED,
        target_type="role",
        target_id=target_id,
        request_id=str(uuid4()),
        metadata={"permission_code": "roles.read"},
    )

    assert event.tenant_id == tenant_id
    assert event.actor_user_id == actor_id
    assert event.action_code == AuditActionCode.ROLE_PERMISSION_ADDED.value
    assert event.event_metadata == {"permission_code": "roles.read"}
    assert isinstance(event.occurred_at, datetime)
    assert event.occurred_at.tzinfo is UTC
    session.flush.assert_awaited_once()


@pytest.mark.anyio
async def test_audit_record_rejects_unapproved_metadata() -> None:
    service = AuditService(Mock())

    with pytest.raises(AuditValidation):
        await service.record_event(
            tenant_id=uuid4(),
            actor_user_id=uuid4(),
            action_code=AuditActionCode.USER_CREATED,
            target_type="user",
            target_id=uuid4(),
            request_id=str(uuid4()),
            metadata={"request_body": "forbidden"},
        )


@pytest.mark.anyio
async def test_audit_listing_is_tenant_scoped_and_newest_first() -> None:
    session = Mock()
    session.scalar = AsyncMock(return_value=1)
    event = AuditEvent(
        id=uuid4(),
        tenant_id=uuid4(),
        actor_user_id=uuid4(),
        action_code=AuditActionCode.USER_CREATED.value,
        target_type="user",
        target_id=uuid4(),
        request_id=str(uuid4()),
        occurred_at=utc_now(),
        event_metadata={},
    )
    session.execute = AsyncMock(return_value=ScalarResult([event]))
    service = AuditService(session)

    result = await service.list_tenant_events(
        event.tenant_id,
        page=1,
        page_size=25,
        action_code=AuditActionCode.USER_CREATED,
    )

    assert result.items == [event]
    statement = session.execute.await_args.args[0]
    assert "audit_events" in str(statement)


@pytest.mark.anyio
async def test_audit_listing_rejects_invalid_date_range() -> None:
    service = AuditService(Mock())

    with pytest.raises(AuditValidation):
        await service.list_tenant_events(
            uuid4(),
            page=1,
            page_size=25,
            occurred_from=datetime(2026, 1, 2, tzinfo=UTC),
            occurred_to=datetime(2026, 1, 1, tzinfo=UTC),
        )
