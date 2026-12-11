"""The three portal flows that start from a link, not a session.

An invitation, its activation and a password reset all begin with an
anonymous browser holding a token. No tenant is bound, so under row-level
security a plain lookup of the token row returns nothing: the preview said
"invalid", activation answered 404 and a reset request quietly created no
token. These run as the application role against PostgreSQL, because as the
owner every one of them passed while production refused them.
"""

import os
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

import app.db.metadata  # noqa: F401  (registers every model)
from app.core.config import get_settings
from app.db.session import create_db_engine, create_session_factory
from app.db.tenancy import clear_tenant, platform_scope, tenant_scope
from app.domains.pharmacies.models import Pharmacy
from app.domains.portal.models import PortalPasswordResetToken
from app.domains.portal.schemas import PortalInvitationCreate
from app.domains.portal.service import (
    PortalAuthService,
    PortalConflict,
    PortalNotFound,
    PortalService,
)
from app.domains.users.models import User

DATABASE_URL = os.environ.get("DATABASE_URL", "")
POSTGRES = DATABASE_URL.startswith(("postgresql://", "postgresql+"))

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(not POSTGRES, reason="requires a live PostgreSQL"),
]

PASSWORD = "Str0ng!Test-Passphrase"
NEW_PASSWORD = "An0ther!Test-Passphrase"


@pytest.fixture
async def session():
    engine = create_db_engine(DATABASE_URL)
    factory = create_session_factory(engine)
    async with factory() as s:
        yield s
        await s.rollback()
    await engine.dispose()


async def _depot(session: AsyncSession):
    tenant_id = uuid4()
    await session.execute(
        text(
            "insert into tenants (id, legal_name, display_name, slug, status, "
            "country_code, default_currency_code, default_timezone, "
            "created_at, updated_at) "
            "values (:id, :name, :name, :slug, 'active', 'DZ', 'DZD', "
            "'Africa/Algiers', now(), now())"
        ),
        {"id": tenant_id, "name": "Dépôt Test", "slug": f"depot-{uuid4().hex[:8]}"},
    )
    async with tenant_scope(session, tenant_id):
        staff_email = f"staff-{uuid4().hex[:8]}@depot.test"
        staff = User(
            tenant_id=tenant_id,
            email=staff_email,
            normalized_email=staff_email,
            first_name="Test",
            last_name="Staff",
        )
        pharmacy = Pharmacy(
            tenant_id=tenant_id,
            legal_name="Pharmacie Test",
            customer_code=f"PH-{uuid4().hex[:4].upper()}",
            status="active",
            country_code="DZ",
        )
        session.add_all([staff, pharmacy])
        await session.flush()
    return tenant_id, staff.id, pharmacy.id


async def _invite(session: AsyncSession, depot, email: str) -> str:
    tenant_id, staff_id, pharmacy_id = depot
    async with tenant_scope(session, tenant_id):
        _, link = await PortalService(session, get_settings()).create_invitation(
            tenant_id, pharmacy_id, staff_id, PortalInvitationCreate(email=email)
        )
    token = link.split("/portal/activate?token=", 1)[1]
    # What the pharmacist's browser brings: a token, and nothing else.
    await clear_tenant(session)
    return token


def _email() -> str:
    return f"pharmacie-{uuid4().hex[:10]}@test.dz"


async def test_an_invitation_link_previews_without_a_tenant(session):
    depot = await _depot(session)
    email = _email()
    token = await _invite(session, depot, email)

    preview = await PortalService(session, get_settings()).invitation_preview(token)

    assert preview["status"] == "valid"
    assert preview["email"] == email
    assert preview["pharmacy_name"] == "Pharmacie Test"


async def test_an_unknown_invitation_token_is_still_invalid(session):
    preview = await PortalService(session, get_settings()).invitation_preview("x" * 43)
    assert preview == {"status": "invalid"}


async def test_an_invitation_activates_and_the_pharmacist_can_sign_in(session):
    depot = await _depot(session)
    email = _email()
    token = await _invite(session, depot, email)
    service = PortalAuthService(session, get_settings())

    context, raw = await service.accept_invitation(token, PASSWORD)
    await session.flush()
    await clear_tenant(session)

    assert context.user.normalized_email == email
    assert context.membership.pharmacy_id == depot[2]
    assert raw
    assert await service.authenticate(email, PASSWORD) is not None
    assert (await PortalService(session, get_settings()).invitation_preview(token))[
        "status"
    ] == "accepted"


async def test_an_invitation_cannot_be_used_twice(session):
    depot = await _depot(session)
    token = await _invite(session, depot, _email())
    service = PortalAuthService(session, get_settings())
    await service.accept_invitation(token, PASSWORD)
    await clear_tenant(session)

    with pytest.raises(PortalNotFound):
        await service.accept_invitation(token, PASSWORD)


async def test_another_depot_cannot_invite_an_address_already_in_use(session):
    first, second = await _depot(session), await _depot(session)
    email = _email()
    token = await _invite(session, first, email)
    await PortalAuthService(session, get_settings()).accept_invitation(token, PASSWORD)
    await clear_tenant(session)

    with pytest.raises(PortalConflict):
        await _invite(session, second, email)


async def test_a_reset_request_creates_a_token_and_the_token_sets_a_new_password(session):
    depot = await _depot(session)
    email = _email()
    service = PortalAuthService(session, get_settings())
    await service.accept_invitation(await _invite(session, depot, email), PASSWORD)
    await clear_tenant(session)

    requested = await service.request_password_reset(email)
    await clear_tenant(session)

    assert requested is not None, "a registered pharmacy was given no reset token"
    _, reset_token = requested
    async with platform_scope(session):
        stored = await session.scalar(
            select(func.count())
            .select_from(PortalPasswordResetToken)
            .where(PortalPasswordResetToken.tenant_id == depot[0])
        )
    assert stored == 1

    await service.complete_password_reset(reset_token, NEW_PASSWORD, NEW_PASSWORD)
    await clear_tenant(session)

    assert await service.authenticate(email, NEW_PASSWORD) is not None
    assert await service.authenticate(email, PASSWORD) is None


async def test_a_reset_request_for_an_unknown_address_reveals_nothing(session):
    assert await PortalAuthService(session, get_settings()).request_password_reset(_email()) is None
