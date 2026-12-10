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
