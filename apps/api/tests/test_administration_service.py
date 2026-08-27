from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from app.core.config import Settings
from app.db.mixins import utc_now
from app.domains.users.models import User, UserStatus
from app.schemas.admin import AdminUserUpdate
from app.services.administration import (
    AdministrationService,
    AdministrationValidation,
    LastAdministratorProtection,
)


def build_service() -> AdministrationService:
    session = Mock()
    session.flush = AsyncMock()
    return AdministrationService(
        session,
        Settings(),
        actor_user_id=uuid4(),
        request_id=str(uuid4()),
    )


def build_user() -> User:
    now = utc_now()
    return User(
        id=uuid4(),
        tenant_id=uuid4(),
        email="admin@example.com",
        normalized_email="admin@example.com",
        first_name="Tenant",
        last_name="Admin",
        status=UserStatus.ACTIVE.value,
        created_at=now,
        updated_at=now,
    )


def test_invalid_permission_code_is_rejected_before_persistence() -> None:
    with pytest.raises(AdministrationValidation, match="not registered"):
        AdministrationService._validate_permission("unregistered.manage")


@pytest.mark.anyio
async def test_deactivating_user_revokes_all_sessions() -> None:
    service = build_service()
    user = build_user()
    tenant_id = user.tenant_id
    service.get_user = AsyncMock(return_value=user)

    async def deactivate_user(*args, **kwargs):
        user.status = UserStatus.INACTIVE.value
        return user

    service.users.update_user_for_tenant = AsyncMock(side_effect=deactivate_user)
    service.authentication.revoke_all_sessions_for_user = AsyncMock(return_value=1)
    service._ensure_active_administrator_remains = AsyncMock()

    await service.update_user(
        tenant_id,
        user.id,
        AdminUserUpdate(status=UserStatus.INACTIVE),
    )

    service.authentication.revoke_all_sessions_for_user.assert_awaited_once_with(user.id)
    service._ensure_active_administrator_remains.assert_awaited_once_with(tenant_id)


@pytest.mark.anyio
async def test_lockout_guard_rejects_tenant_without_active_administrator() -> None:
    service = build_service()
    service.session.scalar = AsyncMock(return_value=0)

    with pytest.raises(LastAdministratorProtection):
        await service._ensure_active_administrator_remains(uuid4())


@pytest.mark.anyio
async def test_failed_deactivation_does_not_record_success_audit_event() -> None:
    service = build_service()
    user = build_user()
    service.get_user = AsyncMock(return_value=user)

    async def deactivate_user(*args, **kwargs):
        user.status = UserStatus.INACTIVE.value
        return user

    service.users.update_user_for_tenant = AsyncMock(side_effect=deactivate_user)
    service.authentication.revoke_all_sessions_for_user = AsyncMock(return_value=1)
    service._ensure_active_administrator_remains = AsyncMock(
        side_effect=LastAdministratorProtection()
    )
    service.audit.record_event = AsyncMock()

    with pytest.raises(LastAdministratorProtection):
        await service.update_user(user.tenant_id, user.id, AdminUserUpdate(status="inactive"))

    service.audit.record_event.assert_not_awaited()
