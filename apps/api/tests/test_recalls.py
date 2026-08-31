import asyncio
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy.dialects import postgresql

from app.db.metadata import target_metadata
from app.db.mixins import new_uuid, utc_now
from app.domains.inventory.models import BatchStatus
from app.domains.orders.service import OrderService
from app.domains.rbac.permissions import PermissionCode
from app.domains.recalls.models import (
    MedicineRecallCase,
    MedicineRecallRecipient,
    RecallAcknowledgementStatus,
    RecallFinancialStatus,
    RecallStatus,
)
from app.domains.recalls.schemas import RecallAcknowledgeRequest
from app.domains.recalls.service import RecallNotFound, RecallService
from app.main import create_app


def test_recall_tables_and_permissions_are_registered() -> None:
    expected_tables = {
        "medicine_recall_cases",
        "medicine_recall_batches",
        "medicine_recall_recipients",
        "medicine_recall_acknowledgements",
        "medicine_recall_returns",
        "medicine_recall_financial_links",
        "medicine_recall_timeline",
    }

    assert expected_tables <= set(target_metadata.tables)
    assert PermissionCode.QUALITY_RECALL_READ.value == "quality.recall.read"
    assert MedicineRecallCase.__table__.c.id.type.as_uuid is True


def test_recall_states_and_timestamps_are_safe_defaults() -> None:
    first_id = new_uuid()
    second_id = new_uuid()
    now = utc_now()

    assert isinstance(first_id, UUID)
    assert first_id != second_id
    assert now.tzinfo is not None
    assert now.utcoffset() is not None
    assert MedicineRecallCase.__table__.c.created_at.type.timezone is True
    assert MedicineRecallCase.__table__.c.updated_at.type.timezone is True
    assert MedicineRecallRecipient.__table__.c.id.type.as_uuid is True
    assert RecallStatus.ACTIVE.value == "active"
    assert RecallAcknowledgementStatus.PENDING.value == "pending"
    assert RecallFinancialStatus.CREDIT_NOTE_PENDING.value == "credit_note_pending"


def test_order_allocation_only_considers_active_batches() -> None:
    session = Mock()
    session.execute = AsyncMock(return_value=Mock(all=lambda: []))
    service = OrderService(session)

    asyncio.run(service._locked_candidates(uuid4(), uuid4(), date.today()))
    statement = session.execute.await_args.args[0]
    compiled = str(
        statement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})
    )

    assert BatchStatus.ACTIVE.value in compiled
    assert "status" in compiled


def test_portal_scope_is_rejected_before_acknowledgement_write() -> None:
    session = Mock()
    service = RecallService(session)
    recipient = SimpleNamespace(pharmacy_id=uuid4(), workspace_id=None)
    service._locked_recipient = AsyncMock(return_value=recipient)
    expected_pharmacy_id = uuid4()
    request = RecallAcknowledgeRequest(
        remaining_quantity=0,
        channel="portal",
        idempotency_key="portal-scope-test",
    )

    with pytest.raises(RecallNotFound):
        asyncio.run(
            service.acknowledge(
                uuid4(),
                uuid4(),
                request,
                expected_pharmacy_id=expected_pharmacy_id,
            )
        )

    session.add.assert_not_called()
    session.flush.assert_not_called()


@pytest.mark.anyio
async def test_recall_routes_are_protected_and_health_still_works() -> None:
    app = create_app()
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        health = await client.get("/api/v1/health")
        recalls = await client.get("/api/v1/quality/recalls")

    assert health.status_code == 200
    assert recalls.status_code in {401, 403}
    assert "/api/v1/quality/recalls/batches/{batch_id}/trace" in app.openapi()["paths"]
    assert "/api/v1/portal/recalls" in app.openapi()["paths"]
    assert "/api/v1/institution/recalls" in app.openapi()["paths"]
