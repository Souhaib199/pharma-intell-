from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from app.core.config import Settings
from app.db.base import Base
from app.db.metadata import target_metadata
from app.db.mixins import utc_now
from app.domains.auth.models import AuthSession, UserCredential
from app.domains.auth.schemas import AuthenticatedUserRead
from app.domains.users.models import User, UserStatus
from app.services.authentication import (
    AuthenticationService,
    hash_session_token,
)
from app.services.passwords import PasswordHasherService


def scope_aware(session, results):
    """A stub session that lets tenant scoping through.

    Authentication widens scope to find a user across tenants and narrows it
    again to read that tenant's roles, so the real session sees `set_config`
    statements between the two queries. Swallowing them here keeps this test
    about what it is for — that an actor is built from the permissions found
    — rather than about how many statements it took. The scoping itself is
    proved against a real database in test_auth_under_rls.py.
    """
    pending = list(results)

    async def execute(statement, *args, **kwargs):
        if "set_config" in str(statement):
            return Mock()
        return pending.pop(0)

    session.execute = AsyncMock(side_effect=execute)
    # No tenant was bound before: the scope restores to nothing afterwards.
    session.scalar = AsyncMock(return_value=None)
    return session


class OneResult:
    def __init__(self, value):
        self.value = value

    def one_or_none(self):
        return self.value


class ScalarListResult:
    def __init__(self, values):
        self.values = values

    def scalars(self):
        return self

    def all(self):
        return self.values


def build_user(*, status: str = UserStatus.ACTIVE.value) -> User:
    user = User(
        id=uuid4(),
        tenant_id=uuid4(),
        email="person@example.com",
        normalized_email="person@example.com",
        first_name="First",
        last_name="Last",
        status=status,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    return user


def test_password_hash_is_argon2id_and_verifies_without_exposing_raw_password() -> None:
    password = "correct horse battery staple"
    passwords = PasswordHasherService(time_cost=1, memory_cost=8192, parallelism=1)

    password_hash = passwords.hash_password(password)

    assert password_hash.startswith("$argon2id$")
    assert password_hash != password
    assert passwords.verify_password(password, password_hash) is True
    assert passwords.verify_password("wrong password", password_hash) is False


def test_password_hasher_detects_hashes_needing_upgrade() -> None:
    old_hasher = PasswordHasherService(time_cost=1, memory_cost=8192, parallelism=1)
    current_hasher = PasswordHasherService(time_cost=2, memory_cost=8192, parallelism=1)
    old_hash = old_hasher.hash_password("password")

    assert current_hasher.needs_rehash(old_hash) is True


@pytest.mark.anyio
async def test_authentication_service_verifies_password_and_creates_hashed_session() -> None:
    session = Mock()
    session.execute = AsyncMock(return_value=OneResult(None))
    session.flush = AsyncMock()
    settings = Settings(
        password_hash_time_cost=1, password_hash_memory_cost=8192, password_hash_parallelism=1
    )
    service = AuthenticationService(session, settings)
    user = build_user()
    credential = UserCredential(
        user_id=user.id,
        password_hash=service.passwords.hash_password("correct password"),
    )
    session.execute = AsyncMock(return_value=OneResult((user, credential)))

    authenticated_user = await service.authenticate_password(
        " PERSON@example.com ",
        "correct password",
    )
    auth_session, raw_token = await service.create_session(user.id)

    assert authenticated_user is user
    assert raw_token not in auth_session.token_hash
    assert auth_session.token_hash == hash_session_token(raw_token)
    assert len(auth_session.token_hash) == 64
    assert auth_session.expires_at > datetime.now(UTC)
    session.add.assert_called_once_with(auth_session)
    session.flush.assert_awaited()


@pytest.mark.anyio
async def test_authentication_service_rejects_bad_and_inactive_credentials() -> None:
    session = Mock()
    session.flush = AsyncMock()
    settings = Settings(
        password_hash_time_cost=1, password_hash_memory_cost=8192, password_hash_parallelism=1
    )
    service = AuthenticationService(session, settings)
    active_user = build_user()
    credential = UserCredential(
        user_id=active_user.id,
        password_hash=service.passwords.hash_password("correct password"),
    )

    session.execute = AsyncMock(return_value=OneResult((active_user, credential)))
    assert await service.authenticate_password("person@example.com", "wrong") is None

    inactive_user = build_user(status=UserStatus.INACTIVE.value)
    inactive_credential = UserCredential(
        user_id=inactive_user.id,
        password_hash=service.passwords.hash_password("correct password"),
    )
    session.execute = AsyncMock(return_value=OneResult((inactive_user, inactive_credential)))
    assert await service.authenticate_password("person@example.com", "correct password") is None


@pytest.mark.anyio
async def test_session_resolution_builds_current_actor_with_effective_permissions() -> None:
    session = Mock()
    session.execute = AsyncMock()
    settings = Settings(
        password_hash_time_cost=1, password_hash_memory_cost=8192, password_hash_parallelism=1
    )
    service = AuthenticationService(session, settings)
    user = build_user()
    auth_session = AuthSession(
        id=uuid4(),
        user_id=user.id,
        token_hash=hash_session_token("raw-token"),
        expires_at=utc_now() + timedelta(minutes=5),
    )
    scope_aware(
        session,
        [
            OneResult((auth_session, user)),
            ScalarListResult(["users.read", "users.manage"]),
        ],
    )

    context = await service.resolve_session("raw-token")

    assert context is not None
    assert context.actor.user_id == user.id
    assert context.actor.tenant_id == user.tenant_id
    assert context.actor.permissions == frozenset({"users.read", "users.manage"})
    assert context.user is user
    assert context.session is auth_session


@pytest.mark.anyio
async def test_revoke_session_updates_only_matching_active_session() -> None:
    session = Mock()
    session.execute = AsyncMock(return_value=Mock(rowcount=1))
    settings = Settings()
    service = AuthenticationService(session, settings)

    assert await service.revoke_session("raw-token") is True
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_revoke_all_sessions_for_user_updates_every_active_session() -> None:
    session = Mock()
    session.execute = AsyncMock(return_value=Mock(rowcount=3))
    service = AuthenticationService(session, Settings())

    assert await service.revoke_all_sessions_for_user(uuid4()) == 3
    session.execute.assert_awaited_once()


def test_authentication_models_are_registered_without_password_exposure_in_schema() -> None:
    assert target_metadata is Base.metadata
    assert "user_credentials" in target_metadata.tables
    assert "auth_sessions" in target_metadata.tables
    assert "password_hash" in UserCredential.__table__.c
    assert "token_hash" in AuthSession.__table__.c
    assert "password_hash" not in AuthenticatedUserRead.model_fields
    assert "token_hash" not in AuthenticatedUserRead.model_fields
