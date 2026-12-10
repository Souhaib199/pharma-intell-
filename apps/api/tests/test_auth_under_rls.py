"""Signing in, with row-level security actually switched on.

Authentication is the one lookup that cannot know its tenant in advance:
the only thing a person types is an email address, and which tenant that
belongs to is the answer, not the question. Under RLS a query with no
tenant context sees nothing — fail-closed, by design — so the login query
must declare itself cross-tenant or it silently matches no user at all.

The failure mode is total and silent: correct credentials, a flat
"Invalid email or password", nothing in the logs. These tests exist
because the application ran for weeks connected as the database owner,
where RLS is bypassed and everything looked fine.
"""

import os
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

import app.db.metadata  # noqa: F401  (registers every model)
from app.core.config import get_settings
from app.db.session import create_db_engine, create_session_factory
from app.db.tenancy import clear_tenant, tenant_scope
from app.domains.auth.models import UserCredential
from app.domains.users.models import User
from app.services.authentication import AuthenticationService
from app.services.passwords import PasswordHasherService

DATABASE_URL = os.environ.get("DATABASE_URL", "")
POSTGRES = DATABASE_URL.startswith(("postgresql://", "postgresql+"))

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(not POSTGRES, reason="requires a live PostgreSQL"),
]

PASSWORD = "Str0ng!Test-Passphrase"


@pytest.fixture
async def session():
    engine = create_db_engine(DATABASE_URL)
    factory = create_session_factory(engine)
    async with factory() as s:
        yield s
        await s.rollback()
    await engine.dispose()


@pytest.fixture
async def account(session: AsyncSession):
    """One tenant, one user with a password, then the context thrown away.

    Discarding the context is the point: a browser arriving at the login
    form carries nothing the database can scope by.
    """
    settings = get_settings()
    tenant_id = uuid4()
    email = f"pdt-{uuid4().hex[:10]}@atpharm.dz"

    await session.execute(
        text(
            "insert into tenants (id, legal_name, display_name, slug, status, "
            "country_code, default_currency_code, default_timezone, "
            "created_at, updated_at) "
            "values (:id, :name, :name, :slug, 'active', 'DZ', 'DZD', "
            "'Africa/Algiers', now(), now())"
        ),
        {"id": tenant_id, "name": "AT PHARM", "slug": f"at-pharm-{uuid4().hex[:8]}"},
    )

    # Writing the user needs the tenant's own scope; reading it back at login
    # will not have one, which is exactly what is under test.
    async with tenant_scope(session, tenant_id):
        user = User(
            tenant_id=tenant_id,
            email=email,
            normalized_email=email,
            first_name="Amina",
            last_name="Belkacem",
        )
        session.add(user)
        await session.flush()

    hasher = PasswordHasherService(
        time_cost=settings.password_hash_time_cost,
        memory_cost=settings.password_hash_memory_cost,
        parallelism=settings.password_hash_parallelism,
        hash_len=settings.password_hash_hash_len,
        salt_len=settings.password_hash_salt_len,
    )
    session.add(UserCredential(user_id=user.id, password_hash=hasher.hash_password(PASSWORD)))
    await session.flush()
    await clear_tenant(session)
    return user, email


async def test_a_person_can_sign_in_with_no_tenant_context(session: AsyncSession, account) -> None:
    """The query that finds a user by email spans tenants, and must say so.

    Without it the lookup returns no rows, the service cannot distinguish
    that from a wrong password, and every account in the product is locked
    out the moment RLS is enforced properly.
    """
    _, email = account
    service = AuthenticationService(session, get_settings())

    user = await service.authenticate_password(email, PASSWORD)

    assert user is not None, "correct credentials were rejected under row-level security"
    assert user.email == email


async def test_a_wrong_password_is_still_refused(session: AsyncSession, account) -> None:
    """Opening the lookup across tenants must not open the door."""
    _, email = account
    service = AuthenticationService(session, get_settings())

    assert await service.authenticate_password(email, "not-the-password") is None
    assert await service.authenticate_password("nobody@atpharm.dz", PASSWORD) is None


async def test_a_session_cookie_resolves_with_no_tenant_context(
    session: AsyncSession, account
) -> None:
    """Every request after login arrives the same way the first one did.

    The cookie names a session, the session names a user, and only the user
    names the tenant. Resolving it is therefore cross-tenant too — and if
    this fails, every authenticated request 401s however good the cookie is.
    """
    _, email = account
    service = AuthenticationService(session, get_settings())

    user = await service.authenticate_password(email, PASSWORD)
    assert user is not None
    _, raw_token = await service.create_session(user.id)
    await session.flush()
    await clear_tenant(session)

    context = await service.resolve_session(raw_token)

    assert context is not None, "a valid session cookie was rejected under row-level security"
    assert context.user.id == user.id
    # Carrying the right tenant is the proof that the scope was widened
    # for the lookup and narrowed again, rather than left open.
    assert context.actor.tenant_id == user.tenant_id


async def test_a_nonsense_token_resolves_to_nothing(session: AsyncSession, account) -> None:
    service = AuthenticationService(session, get_settings())
    assert await service.resolve_session("not-a-real-token") is None
    assert await service.resolve_session(None) is None


# ------------------------------------------------------ the pharmacy's side


@pytest.fixture
async def pharmacy_account(session: AsyncSession):
    """A pharmacy that can sign in, then the tenant context thrown away."""
    from app.domains.pharmacies.models import Pharmacy
    from app.domains.portal.models import (
        PharmacyMembership,
        PortalMembershipRole,
        PortalMembershipStatus,
        PortalUser,
        PortalUserStatus,
    )

    settings = get_settings()
    tenant_id = uuid4()
    email = f"pharmacie-{uuid4().hex[:10]}@elnour.dz"

    await session.execute(
        text(
            "insert into tenants (id, legal_name, display_name, slug, status, "
            "country_code, default_currency_code, default_timezone, "
            "created_at, updated_at) "
            "values (:id, :name, :name, :slug, 'active', 'DZ', 'DZD', "
            "'Africa/Algiers', now(), now())"
        ),
        {"id": tenant_id, "name": "AT PHARM", "slug": f"at-pharm-{uuid4().hex[:8]}"},
    )

    hasher = PasswordHasherService(
        time_cost=settings.password_hash_time_cost,
        memory_cost=settings.password_hash_memory_cost,
        parallelism=settings.password_hash_parallelism,
    )

    async with tenant_scope(session, tenant_id):
        pharmacy = Pharmacy(
            tenant_id=tenant_id,
            legal_name="Pharmacie El Nour",
            customer_code=f"PH-{uuid4().hex[:4].upper()}",
            status="active",
            country_code="DZ",
        )
        session.add(pharmacy)
        portal_user = PortalUser(
            tenant_id=tenant_id,
            email=email,
            normalized_email=email,
            password_hash=hasher.hash_password(PASSWORD),
            status=PortalUserStatus.ACTIVE.value,
        )
        session.add(portal_user)
        await session.flush()
        session.add(
            PharmacyMembership(
                tenant_id=tenant_id,
                pharmacy_id=pharmacy.id,
                portal_user_id=portal_user.id,
                role=PortalMembershipRole.PHARMACY_ADMIN.value,
                status=PortalMembershipStatus.ACTIVE.value,
            )
        )
        await session.flush()

    await clear_tenant(session)
    return tenant_id, email


async def test_a_pharmacy_can_sign_in_with_no_tenant_context(
    session: AsyncSession, pharmacy_account
) -> None:
    """Same shape as staff login, and the same failure if it is missed."""
    from app.domains.portal.service import PortalAuthService

    _, email = pharmacy_account
    service = PortalAuthService(session, get_settings())

    result = await service.authenticate(email, PASSWORD)

    assert result is not None, "a pharmacy was refused its own correct password"
    context, raw_token = result
    assert context.user.normalized_email == email


async def test_writing_the_portal_session_row_is_not_refused(
    session: AsyncSession, pharmacy_account
) -> None:
    """portal_sessions carries a policy, unlike the staff session table.

    At login no tenant is bound — the lookup that just ran is what worked
    out which tenant this is — so writing the row without binding it first
    is refused outright, and a correct password ends in a 500.
    """
    from app.domains.portal.service import PortalAuthService

    _, email = pharmacy_account
    service = PortalAuthService(session, get_settings())

    context, raw_token = await service.authenticate(email, PASSWORD)
    await session.flush()

    assert context.session.id is not None
    assert raw_token


async def test_a_portal_cookie_resolves_with_no_tenant_context(
    session: AsyncSession, pharmacy_account
) -> None:
    from app.domains.portal.service import PortalAuthService

    tenant_id, email = pharmacy_account
    service = PortalAuthService(session, get_settings())
    _, raw_token = await service.authenticate(email, PASSWORD)
    await session.flush()
    await clear_tenant(session)

    resolved = await service.resolve_session(raw_token)

    assert resolved is not None, "a valid portal cookie was rejected under row-level security"
    assert resolved.membership.tenant_id == tenant_id


# ------------------------------------------------- standing a tenant up


async def test_provisioning_a_tenant_is_not_refused_by_its_own_policies(
    session: AsyncSession,
) -> None:
    """The first command run against a new deployment.

    Bringing a tenant into existence is cross-tenant by definition — there
    is no tenant to be scoped to yet — so the user and role rows it writes
    are refused by their own policies unless it says so. Without this,
    standing up a new company fails on the very first command, and the
    only configuration where it works is the one that must not be used.
    """
    from app.domains.tenants.schemas import TenantCreate
    from app.domains.users.schemas import UserCreate
    from app.services.provisioning import TenantAdminProvisioningService

    await clear_tenant(session)
    # provision() owns its transaction, so hand it a session with none open.
    await session.rollback()

    email = f"owner-{uuid4().hex[:10]}@atpharm.dz"
    result = await TenantAdminProvisioningService(session, get_settings()).provision(
        tenant=TenantCreate(
            legal_name="AT PHARM SARL",
            display_name="AT PHARM",
            slug=f"at-pharm-{uuid4().hex[:8]}",
        ),
        user=UserCreate(email=email, first_name="Sohaib", last_name="Owner"),
        password=PASSWORD,
    )

    assert result.tenant_id is not None
    assert result.email == email
    # And the account it just made can be signed in with, which is the
    # only thing that makes the provisioning useful.
    assert await AuthenticationService(session, get_settings()).authenticate_password(
        email, PASSWORD
    )
