"""The company's own invoice details: saved as typed, cleared when emptied.

Nothing could set these before, so every invoice printed the seller's
registry numbers blank. The values below are obviously fake on purpose.
"""

from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.core.config import Settings
from app.db.tenancy import tenant_scope
from app.domains.audit.actions import AuditActionCode
from app.domains.audit.models import AuditEvent
from app.domains.tenants.models import Tenant
from app.main import create_app
from app.schemas.admin import AdminTenantIdentity
from app.services.administration import AdministrationService
from tests import test_order_pipeline as pipeline
from tests.test_order_pipeline import POSTGRES

session = pipeline.session
tenant = pipeline.tenant
actor = pipeline.actor

pytestmark = pytest.mark.skipif(not POSTGRES, reason="requires a live PostgreSQL")

FAKE = {
    "legal_form": "SARL",
    "register_number": "  00/00-0000000 B 00  ",
    "tax_id": "000000000000000",
    "statistical_id": "000000000000000",
    "share_capital": "100000.00",
    "bank_name": "Banque de test",
    "bank_account_number": "00000000000000000000",
    "business_email": "contact@example.com",
}


def _service(session, actor) -> AdministrationService:
    return AdministrationService(session, Settings(), actor_user_id=actor, request_id=str(uuid4()))


async def _events(session, tenant) -> list[AuditEvent]:
    return list(
        await session.scalars(
            select(AuditEvent).where(
                AuditEvent.tenant_id == tenant,
                AuditEvent.action_code == AuditActionCode.TENANT_IDENTITY_UPDATED.value,
            )
        )
    )


@pytest.mark.anyio
async def test_saved_as_typed_and_audited_without_the_values(session, tenant, actor) -> None:
    async with tenant_scope(session, tenant):
        saved = await _service(session, actor).update_tenant_identity(
            tenant, AdminTenantIdentity(**FAKE)
        )
        assert saved.register_number == "00/00-0000000 B 00"
        assert saved.share_capital == Decimal("100000.00")
        assert saved.postal_address is None

        [event] = await _events(session, tenant)
        assert event.event_metadata == {}


@pytest.mark.anyio
async def test_an_emptied_field_is_cleared_and_an_unchanged_save_is_silent(
    session, tenant, actor
) -> None:
    async with tenant_scope(session, tenant):
        service = _service(session, actor)
        await service.update_tenant_identity(tenant, AdminTenantIdentity(**FAKE))
        await service.update_tenant_identity(tenant, AdminTenantIdentity(**FAKE))
        assert len(await _events(session, tenant)) == 1

        await service.update_tenant_identity(
            tenant, AdminTenantIdentity(**{**FAKE, "bank_account_number": "  "})
        )
        row = await session.get(Tenant, tenant)
        assert row is not None
        assert row.bank_account_number is None
        assert row.bank_name == "Banque de test"


def test_what_cannot_be_stored_is_refused() -> None:
    with pytest.raises(ValidationError):
        AdminTenantIdentity(share_capital="-1")
    with pytest.raises(ValidationError):
        AdminTenantIdentity(business_email="not an address")
    with pytest.raises(ValidationError):
        AdminTenantIdentity(tax_id="0" * 33)
    assert AdminTenantIdentity(share_capital="").share_capital is None


def test_the_identity_route_is_registered() -> None:
    paths = create_app().openapi()["paths"]
    assert {"get", "put"} <= set(paths["/api/v1/admin/tenant/identity"])
