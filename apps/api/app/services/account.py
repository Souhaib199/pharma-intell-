"""What a signed-in person may change about their own account.

Kept apart from administration: these act on the caller alone, need no
permission beyond being signed in, and each one asks for proof (the current
password, or a code from the authenticator) rather than trusting the
session cookie, because a session left open on a shared counter PC should
not be enough to take the account over.
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.auth.mfa_models import UserMfaSecret
from app.domains.auth.models import AuthSession, UserCredential
from app.services.audit import AuditService
from app.services.mfa import Enrolment, MfaError, MfaService, mfa_is_required
from app.services.password_policy import validate_new_password
from app.services.passwords import PasswordHasherService


class AccountError(Exception):
    """An account change was refused."""


class WrongPassword(AccountError):
    pass


class MfaUnavailable(AccountError):
    """The server has no key to protect second-factor secrets with."""


class MfaRequiredByRole(AccountError):
    """The account's roles call for a second factor, so it cannot be removed."""


class MfaCodeRefused(AccountError):
    pass


@dataclass(frozen=True, slots=True)
class MfaStatus:
    available: bool
    enabled: bool
    required: bool
    recovery_codes_left: int


async def mfa_enabled(session: AsyncSession, user_id: UUID) -> bool:
    """Whether sign-in must ask this person for a code. Needs no key."""
    confirmed = await session.scalar(
        select(UserMfaSecret.confirmed_at).where(UserMfaSecret.user_id == user_id)
    )
    return confirmed is not None


def mfa_service(session: AsyncSession, settings: Settings) -> MfaService:
    if not settings.mfa_encryption_key:
        raise MfaUnavailable("Two-step sign-in is not configured on this server.")
    return MfaService(session, settings.mfa_encryption_key, hasher=_hasher(settings))


def _hasher(settings: Settings) -> PasswordHasherService:
    return PasswordHasherService(
        time_cost=settings.password_hash_time_cost,
        memory_cost=settings.password_hash_memory_cost,
        parallelism=settings.password_hash_parallelism,
        hash_len=settings.password_hash_hash_len,
        salt_len=settings.password_hash_salt_len,
    )


class AccountService:
    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        *,
        user_id: UUID,
        tenant_id: UUID,
        permissions: frozenset[str],
        request_id: str,
    ) -> None:
        self.session = session
        self.settings = settings
        self.user_id = user_id
        self.tenant_id = tenant_id
        self.permissions = permissions
        self.request_id = request_id
        self.passwords = _hasher(settings)
        self.audit = AuditService(session)

    # ------------------------------------------------------------ password

    async def change_password(self, current: str, new: str, *, keep_session_id: UUID) -> int:
        """Replace the password and sign out every other session.

        Returns how many other sessions were closed. The one making the
        change stays signed in: being thrown out right after proving the
        password would only teach people to avoid changing it.
        """
        credential = await self.session.get(UserCredential, self.user_id)
        if credential is None or not self.passwords.verify_password(
            current, credential.password_hash
        ):
            raise WrongPassword("The current password is not right.")
        validate_new_password(new, self.settings)

        credential.password_hash = self.passwords.hash_password(new)
        now = utc_now()
        result = await self.session.execute(
            update(AuthSession)
            .where(
                AuthSession.user_id == self.user_id,
                AuthSession.id != keep_session_id,
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=now, updated_at=now)
        )
        await self._record(AuditActionCode.USER_PASSWORD_CHANGED)
        return int(result.rowcount or 0)

    # ------------------------------------------------------ two-step sign-in

    async def mfa_status(self) -> MfaStatus:
        enabled = await mfa_enabled(self.session, self.user_id)
        left = 0
        if enabled and self.settings.mfa_encryption_key:
            left = await mfa_service(self.session, self.settings).remaining_recovery_codes(
                self.user_id
            )
        return MfaStatus(
            available=bool(self.settings.mfa_encryption_key),
            enabled=enabled,
            required=mfa_is_required(self.permissions),
            recovery_codes_left=left,
        )

    async def begin_mfa(self, account_name: str) -> Enrolment:
        try:
            return await mfa_service(self.session, self.settings).begin_enrolment(
                self.user_id, account_name
            )
        except MfaError as exc:
            raise AccountError(str(exc)) from exc

    async def confirm_mfa(self, code: str) -> None:
        try:
            await mfa_service(self.session, self.settings).confirm_enrolment(self.user_id, code)
        except MfaError as exc:
            raise MfaCodeRefused(str(exc)) from exc
        await self._record(AuditActionCode.USER_MFA_ENABLED)

    async def disable_mfa(self, code: str) -> None:
        if mfa_is_required(self.permissions):
            raise MfaRequiredByRole("This account's roles need two-step sign-in.")
        service = mfa_service(self.session, self.settings)
        try:
            await service.verify(self.user_id, code)
        except MfaError as exc:
            raise MfaCodeRefused(str(exc)) from exc
        await service.disable(self.user_id)
        await self._record(AuditActionCode.USER_MFA_DISABLED)

    async def _record(self, action: AuditActionCode) -> None:
        await self.session.flush()
        await self.audit.record_event(
            tenant_id=self.tenant_id,
            actor_user_id=self.user_id,
            action_code=action,
            target_type="user",
            target_id=self.user_id,
            request_id=self.request_id,
        )
