from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.db.base import Base
from app.db.metadata import target_metadata
from app.db.mixins import new_uuid, utc_now
from app.domains.users.models import User, UserStatus
from app.domains.users.schemas import UserCreate, UserRead, UserUpdate
from app.domains.users.service import UserService


def build_user(*, tenant_id: UUID | None = None) -> User:
    return User(
        id=new_uuid(),
        tenant_id=tenant_id or new_uuid(),
        email="person@example.com",
        normalized_email="person@example.com",
        first_name="First",
        last_name="Last",
        status=UserStatus.ACTIVE.value,
        created_at=utc_now(),
        updated_at=utc_now(),
    )


def test_user_model_uses_shared_id_timestamp_and_tenant_conventions() -> None:
    tenant_id = new_uuid()
    user = build_user(tenant_id=tenant_id)

    assert isinstance(user.id, UUID)
    assert user.tenant_id == tenant_id
    assert isinstance(user.created_at, datetime)
    assert isinstance(user.updated_at, datetime)
    assert user.created_at.tzinfo is UTC
    assert user.updated_at.tzinfo is UTC


def test_user_table_is_registered_in_metadata() -> None:
    assert target_metadata is Base.metadata
    assert "users" in target_metadata.tables


def test_user_table_constraints_indexes_and_foreign_key_are_registered() -> None:
    table = User.__table__
    constraint_names = {constraint.name for constraint in table.constraints}
    index_names = {index.name for index in table.indexes}
    foreign_keys = list(table.c.tenant_id.foreign_keys)

    assert "ck_users_status" in constraint_names
    assert "ck_users_normalized_email_lowercase" in constraint_names
    assert "ix_users_tenant_id" in index_names
    assert "ix_users_normalized_email" in index_names
    assert "ix_users_tenant_id_status" in index_names
    assert "uq_users_tenant_id_id" in constraint_names
    assert len(foreign_keys) == 1
    assert foreign_keys[0].column.table.name == "tenants"
    assert foreign_keys[0].ondelete == "RESTRICT"


def test_user_table_uses_global_normalized_email_uniqueness_without_auth_fields() -> None:
    table = User.__table__
    normalized_email_index = next(
        index for index in table.indexes if index.name == "ix_users_normalized_email"
    )

    assert normalized_email_index.unique is True
    assert "password_hash" not in table.c
    assert "refresh_token" not in table.c
    assert "mfa_secret" not in table.c


def test_user_create_schema_normalizes_email_and_names() -> None:
    user = UserCreate(
        email="  PERSON@Example.COM  ",
        first_name="  First  ",
        last_name="  Last  ",
    )

    assert user.email == "person@example.com"
    assert user.first_name == "First"
    assert user.last_name == "Last"


@pytest.mark.parametrize("email", ["not-an-email", "missing-at.example.com", "@example.com"])
def test_user_create_rejects_invalid_email(email: str) -> None:
    with pytest.raises(ValidationError):
        UserCreate(email=email, first_name="First", last_name="Last")


def test_user_update_requires_at_least_one_field() -> None:
    with pytest.raises(ValidationError):
        UserUpdate()

    with pytest.raises(ValidationError):
        UserUpdate(first_name=None)


def test_user_update_normalizes_email_and_accepts_status() -> None:
    update = UserUpdate(email=" PERSON@Example.COM ", status=UserStatus.INACTIVE)

    assert update.email == "person@example.com"
    assert update.status == UserStatus.INACTIVE


def test_user_read_schema_maps_model_attributes() -> None:
    user = build_user()

    read_model = UserRead.model_validate(user)

    assert read_model.id == user.id
    assert read_model.tenant_id == user.tenant_id
    assert read_model.email == "person@example.com"
    assert read_model.status == UserStatus.ACTIVE


@pytest.mark.anyio
async def test_user_service_create_requires_tenant_context_and_sets_active_status() -> None:
    session = Mock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    service = UserService(session)
    tenant_id = new_uuid()
    data = UserCreate(email=" PERSON@Example.COM ", first_name="First", last_name="Last")

    user = await service.create_user_for_tenant(tenant_id, data)

    assert user.tenant_id == tenant_id
    assert user.email == "person@example.com"
    assert user.normalized_email == "person@example.com"
    assert user.status == UserStatus.ACTIVE.value
    session.add.assert_called_once_with(user)
    session.flush.assert_awaited_once()
    session.refresh.assert_awaited_once_with(user)


@pytest.mark.anyio
async def test_user_service_update_requires_matching_tenant() -> None:
    session = Mock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    service = UserService(session)
    user = build_user()

    with pytest.raises(ValueError):
        await service.update_user_for_tenant(
            new_uuid(),
            user,
            UserUpdate(first_name="Updated"),
        )

    session.flush.assert_not_awaited()
    session.refresh.assert_not_awaited()


@pytest.mark.anyio
async def test_user_service_update_email_and_lifecycle_status() -> None:
    session = Mock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    service = UserService(session)
    tenant_id = new_uuid()
    user = build_user(tenant_id=tenant_id)

    updated_user = await service.update_user_for_tenant(
        tenant_id,
        user,
        UserUpdate(email=" NEW@Example.COM ", status=UserStatus.INACTIVE),
    )

    assert updated_user.email == "new@example.com"
    assert updated_user.normalized_email == "new@example.com"
    assert updated_user.status == UserStatus.INACTIVE.value
    session.flush.assert_awaited_once()
    session.refresh.assert_awaited_once_with(user)


@pytest.mark.anyio
async def test_user_service_activate_and_deactivate_keep_tenant_scope() -> None:
    session = Mock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    service = UserService(session)
    tenant_id = new_uuid()
    user = build_user(tenant_id=tenant_id)

    deactivated_user = await service.deactivate_user_for_tenant(tenant_id, user)
    assert deactivated_user.status == UserStatus.INACTIVE.value

    activated_user = await service.activate_user_for_tenant(tenant_id, user)
    assert activated_user.status == UserStatus.ACTIVE.value
