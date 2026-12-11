"""Two read models that were handed database rows and could not read them.

Pydantic reads attributes off an object only when the model says so. Both
of these were built from ORM rows without saying so, and the two screens
that call them answered 500 on every request.
"""

from uuid import uuid4

import pytest

from app.domains.customer_segments.models import CustomerWorkspace
from app.domains.customer_segments.schemas import WorkspaceRead
from app.domains.pharmacy_inventory.models import PharmacyInventorySettings
from app.domains.pharmacy_inventory.schemas import PharmacyInventorySettingsRead


def test_a_workspace_row_reads_into_its_schema():
    row = CustomerWorkspace(
        id=uuid4(),
        tenant_id=uuid4(),
        pharmacy_id=uuid4(),
        workspace_type="pharmacy",
        display_name="Pharmacie Test",
        legal_name=None,
        status="active",
    )

    read = WorkspaceRead.model_validate(row)

    assert read.display_name == "Pharmacie Test"
    assert read.pharmacy_id == row.pharmacy_id


def test_a_settings_row_reads_into_its_schema():
    row = PharmacyInventorySettings(
        id=uuid4(),
        tenant_id=uuid4(),
        pharmacy_id=uuid4(),
        expiry_warning_days=60,
        market_visibility="private",
        slow_moving_days=30,
        dead_stock_days=90,
        replenishment_days=14,
    )

    read = PharmacyInventorySettingsRead.model_validate(row)

    assert read.expiry_warning_days == 60
    assert read.market_visibility == "private"


@pytest.mark.anyio
async def test_a_return_owned_by_a_workspace_changes_status_without_crashing():
    """The notification step used to call a method that does not exist."""
    from app.domains.returns.models import CustomerReturn
    from app.domains.returns.service import ReturnsService

    told: list[str] = []

    class Notifications:
        def __getattr__(self, name):
            async def record(**_):
                told.append(name)

            return record

    service = ReturnsService.__new__(ReturnsService)
    service.notifications = Notifications()
    service.request_id = "test"
    item = CustomerReturn(id=uuid4(), pharmacy_id=None, customer_workspace_id=uuid4())

    await service._notify_result(uuid4(), item, "return_authorized")

    assert told == []
