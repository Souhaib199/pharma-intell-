"""A person's own account: changing the password and two-step sign-in.

Against real PostgreSQL with row-level security on, as the application
role, because sign-in is exactly where a too-narrow scope locks everyone out.
"""

from uuid import uuid4

import pyotp
import pytest
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.db.tenancy import tenant_scope
from app.domains.audit.actions import AuditActionCode
from app.domains.audit.models import AuditEvent
from app.domains.auth.models import AuthSession
from app.domains.rbac.permissions import PermissionCode
from app.services.account import (
    AccountService,
    MfaCodeRefused,
    MfaRequiredByRole,
    MfaUnavailable,
    WrongPassword,
)
from app.services.administration import AdministrationService
from app.services.authentication import AuthenticationService
from app.services.mfa import MfaError
from tests import test_auth_under_rls as rls

session = rls.session
account = rls.account
PASSWORD = rls.PASSWORD
NEW_PASSWORD = "An0ther!Test-Passphrase"
KEY = "a-test-key-for-two-step-sign-in-only"

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(not rls.POSTGRES, reason="requires a live PostgreSQL"),
]


def _settings(key: str | None = KEY) -> Settings:
    return get_settings().model_copy(update={"mfa_encryption_key": key})


def _account(session, user, settings=None, permissions=frozenset()) -> AccountService:
    return AccountService(
        session,
        settings or _settings(),
        user_id=user.id,
        tenant_id=user.tenant_id,
        permissions=permissions,
        request_id=str(uuid4()),
    )


async def _audited(session, user, action: AuditActionCode) -> int:
    async with tenant_scope(session, user.tenant_id):
        events = await session.scalars(
            select(AuditEvent).where(
                AuditEvent.target_id == user.id, AuditEvent.action_code == action.value
            )
        )
        return len(list(events))


async def test_password_change_needs_the_current_one_and_signs_out_other_sessions(
    session, account
) -> None:
    user, email = account
    auth = AuthenticationService(session, get_settings())
    here, _ = await auth.create_session(user.id)
    elsewhere, _ = await auth.create_session(user.id)

    service = _account(session, user)
    async with tenant_scope(session, user.tenant_id):
        with pytest.raises(WrongPassword):
            await service.change_password("not-it", NEW_PASSWORD, keep_session_id=here.id)
        with pytest.raises(ValueError):
            await service.change_password(PASSWORD, "short", keep_session_id=here.id)
        closed = await service.change_password(PASSWORD, NEW_PASSWORD, keep_session_id=here.id)

    assert closed == 1
    await session.refresh(here)
    await session.refresh(elsewhere)
    assert here.revoked_at is None
    assert elsewhere.revoked_at is not None
    assert await auth.authenticate_password(email, PASSWORD) is None
    assert await auth.authenticate_password(email, NEW_PASSWORD) is not None
    assert await _audited(session, user, AuditActionCode.USER_PASSWORD_CHANGED) == 1


async def test_two_step_sign_in_is_asked_for_only_once_confirmed(session, account) -> None:
    user, _ = account
    auth = AuthenticationService(session, _settings())
    service = _account(session, user)

    async with tenant_scope(session, user.tenant_id):
        enrolment = await service.begin_mfa(user.email)
        # Started but not confirmed: sign-in is unchanged, so an abandoned
        # set-up cannot lock anyone out.
        assert not await auth.second_factor_enabled(user.id)
        with pytest.raises(MfaCodeRefused):
            await service.confirm_mfa("000000")
        await service.confirm_mfa(pyotp.TOTP(enrolment.secret).now())

    assert await auth.second_factor_enabled(user.id)
    status = await service.mfa_status()
    assert status.enabled and status.available and status.recovery_codes_left == 10
    assert await _audited(session, user, AuditActionCode.USER_MFA_ENABLED) == 1

    # A recovery code works once at sign-in.
    code = enrolment.recovery_codes[0]
    await auth.verify_second_factor(user.id, code)
    with pytest.raises(MfaError):
        await auth.verify_second_factor(user.id, code)


async def test_turning_it_off_needs_a_code_and_is_refused_for_privileged_roles(
    session, account
) -> None:
    user, _ = account
    service = _account(session, user)
    async with tenant_scope(session, user.tenant_id):
        enrolment = await service.begin_mfa(user.email)
        await service.confirm_mfa(pyotp.TOTP(enrolment.secret).now())

        admin = _account(session, user, permissions=frozenset({PermissionCode.USERS_MANAGE.value}))
        with pytest.raises(MfaRequiredByRole):
            await admin.disable_mfa(enrolment.recovery_codes[1])

        with pytest.raises(MfaCodeRefused):
            await service.disable_mfa("123456")
        await service.disable_mfa(enrolment.recovery_codes[1])

    assert not await AuthenticationService(session, _settings()).second_factor_enabled(user.id)
    assert await _audited(session, user, AuditActionCode.USER_MFA_DISABLED) == 1


async def test_without_a_key_nobody_can_turn_it_on(session, account) -> None:
    user, _ = account
    service = _account(session, user, settings=_settings(None))
    assert (await service.mfa_status()).available is False
    async with tenant_scope(session, user.tenant_id):
        with pytest.raises(MfaUnavailable):
            await service.begin_mfa(user.email)


async def test_an_administrator_can_reset_a_lost_second_factor(session, account) -> None:
    user, _ = account
    auth = AuthenticationService(session, _settings())
    open_session, _ = await auth.create_session(user.id)
    service = _account(session, user)
    async with tenant_scope(session, user.tenant_id):
        enrolment = await service.begin_mfa(user.email)
        await service.confirm_mfa(pyotp.TOTP(enrolment.secret).now())

        admin = AdministrationService(
            session, _settings(), actor_user_id=user.id, request_id=str(uuid4())
        )
        assert await admin.reset_user_mfa(user.tenant_id, user.id) is True
        assert await admin.reset_user_mfa(user.tenant_id, user.id) is False

    assert not await auth.second_factor_enabled(user.id)
    revoked = await session.scalar(
        select(AuthSession.revoked_at).where(AuthSession.id == open_session.id)
    )
    assert revoked is not None
    assert await _audited(session, user, AuditActionCode.USER_MFA_RESET) == 1
