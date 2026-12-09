"""TOTP second factor.

Which roles must hold one is a policy decision, not a user preference: the
owner approves purchase orders, the comptable moves money, and the
pharmacist releases batches. A stolen password on any of those is a very
bad afternoon, so MFA is required for roles holding those permissions and
optional for everyone else.
"""

import base64
import hashlib
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

import pyotp
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.mfa_models import UserMfaRecoveryCode, UserMfaSecret
from app.domains.rbac.permissions import PermissionCode
from app.services.passwords import PasswordHasherService

#: Holding any of these means the account can move money, approve spending,
#: release pharmaceutical stock, or hand out permissions. Those accounts
#: carry a second factor.
MFA_REQUIRED_PERMISSIONS: frozenset[str] = frozenset(
    {
        PermissionCode.PURCHASING_APPROVE.value,
        PermissionCode.PAYMENTS_MANAGE.value,
        PermissionCode.QUALITY_RELEASE.value,
        PermissionCode.ROLES_MANAGE.value,
        PermissionCode.USERS_MANAGE.value,
        PermissionCode.TENANT_MANAGE.value,
        PermissionCode.FINANCE_CREDIT_CONTROL_OVERRIDE.value,
        PermissionCode.PRICING_MANAGE.value,
    }
)

RECOVERY_CODE_COUNT = 10
TOTP_DIGITS = 6
TOTP_INTERVAL = 30
#: One step of tolerance each way, for clock drift between phone and server.
TOTP_WINDOW = 1


def mfa_is_required(permissions: frozenset[str] | set[str]) -> bool:
    return bool(MFA_REQUIRED_PERMISSIONS & set(permissions))


class MfaError(Exception):
    """A second-factor operation could not be completed."""


class MfaNotEnrolled(MfaError):
    pass


class MfaAlreadyConfirmed(MfaError):
    pass


class MfaInvalidCode(MfaError):
    pass


@dataclass(frozen=True, slots=True)
class Enrolment:
    secret: str
    otpauth_uri: str
    recovery_codes: tuple[str, ...]


def _fernet(encryption_key: str) -> Fernet:
    """Derive a Fernet key from the configured secret.

    Fernet wants 32 url-safe base64 bytes; the application secret is an
    arbitrary string, so it is hashed to the right shape.
    """
    digest = hashlib.sha256(encryption_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


class MfaService:
    def __init__(
        self,
        session: AsyncSession,
        encryption_key: str,
        issuer: str = "MedixOS",
        hasher: PasswordHasherService | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self.session = session
        self._fernet = _fernet(encryption_key)
        self._issuer = issuer
        self._hasher = hasher or PasswordHasherService()
        # Injectable so the replay guard and the drift window can be tested
        # without waiting thirty seconds.
        self._now = now or (lambda: datetime.now(UTC))

    # ----------------------------------------------------------- enrolment

    async def begin_enrolment(self, user_id: UUID, account_name: str) -> Enrolment:
        """Create an unconfirmed secret and the recovery codes that go with it.

        Returns the only plaintext the caller will ever see. Nothing is
        active until confirm_enrolment succeeds, so an abandoned enrolment
        cannot lock anyone out.
        """
        existing = await self._load(user_id)
        if existing is not None and existing.confirmed_at is not None:
            raise MfaAlreadyConfirmed("This account already has a second factor.")

        secret = pyotp.random_base32()
        record = existing or UserMfaSecret(user_id=user_id, secret_encrypted="")
        record.secret_encrypted = self._fernet.encrypt(secret.encode()).decode()
        record.confirmed_at = None
        record.last_used_step = None
        await self.session.merge(record)

        # Replace any codes from an abandoned attempt.
        for stale in await self._recovery_codes(user_id):
            await self.session.delete(stale)

        codes = tuple(self._new_recovery_code() for _ in range(RECOVERY_CODE_COUNT))
        for code in codes:
            self.session.add(
                UserMfaRecoveryCode(user_id=user_id, code_hash=self._hasher.hash_password(code))
            )

        uri = pyotp.TOTP(secret, digits=TOTP_DIGITS, interval=TOTP_INTERVAL).provisioning_uri(
            name=account_name, issuer_name=self._issuer
        )
        return Enrolment(secret=secret, otpauth_uri=uri, recovery_codes=codes)

    async def confirm_enrolment(self, user_id: UUID, code: str) -> None:
        """Activate the second factor once the user proves possession."""
        record = await self._load(user_id)
        if record is None:
            raise MfaNotEnrolled("Start enrolment before confirming it.")
        if record.confirmed_at is not None:
            raise MfaAlreadyConfirmed("This account already has a second factor.")
        if not self._code_matches(record, code):
            raise MfaInvalidCode("That code is not valid.")

        record.confirmed_at = self._now()
        record.last_used_step = self._current_step()

    # ------------------------------------------------------------- sign-in

    async def is_enrolled(self, user_id: UUID) -> bool:
        record = await self._load(user_id)
        return record is not None and record.confirmed_at is not None

    async def verify(self, user_id: UUID, code: str) -> None:
        """Check a TOTP code, or a recovery code, and spend it."""
        record = await self._load(user_id)
        if record is None or record.confirmed_at is None:
            raise MfaNotEnrolled("This account has no second factor.")

        if self._code_matches(record, code):
            step = self._matched_step(record, code)
            # A code is valid for 30 seconds; without this, anyone who
            # observes it can replay it inside that window.
            if record.last_used_step is not None and step <= record.last_used_step:
                raise MfaInvalidCode("That code has already been used.")
            record.last_used_step = step
            return

        if await self._spend_recovery_code(user_id, code):
            return

        raise MfaInvalidCode("That code is not valid.")

    async def remaining_recovery_codes(self, user_id: UUID) -> int:
        codes = await self._recovery_codes(user_id)
        return sum(1 for code in codes if code.used_at is None)

    async def disable(self, user_id: UUID) -> None:
        record = await self._load(user_id)
        if record is not None:
            await self.session.delete(record)
        for code in await self._recovery_codes(user_id):
            await self.session.delete(code)

    # ------------------------------------------------------------ internal

    async def _load(self, user_id: UUID) -> UserMfaSecret | None:
        return await self.session.scalar(
            select(UserMfaSecret).where(UserMfaSecret.user_id == user_id)
        )

    async def _recovery_codes(self, user_id: UUID) -> list[UserMfaRecoveryCode]:
        result = await self.session.scalars(
            select(UserMfaRecoveryCode).where(UserMfaRecoveryCode.user_id == user_id)
        )
        return list(result)

    def _secret(self, record: UserMfaSecret) -> str:
        try:
            return self._fernet.decrypt(record.secret_encrypted.encode()).decode()
        except InvalidToken as exc:  # pragma: no cover - key rotation accident
            raise MfaError(
                "The stored second-factor secret cannot be read with the current key."
            ) from exc

    def _totp(self, record: UserMfaSecret) -> pyotp.TOTP:
        return pyotp.TOTP(self._secret(record), digits=TOTP_DIGITS, interval=TOTP_INTERVAL)

    def _code_matches(self, record: UserMfaSecret, code: str) -> bool:
        cleaned = code.strip().replace(" ", "")
        if not cleaned.isdigit():
            return False
        return self._totp(record).verify(cleaned, for_time=self._now(), valid_window=TOTP_WINDOW)

    def _current_step(self) -> int:
        return int(self._now().timestamp()) // TOTP_INTERVAL

    def _matched_step(self, record: UserMfaSecret, code: str) -> int:
        """Which time step the supplied code belongs to, within the window."""
        totp = self._totp(record)
        now = int(self._now().timestamp())
        for offset in range(-TOTP_WINDOW, TOTP_WINDOW + 1):
            at = now + offset * TOTP_INTERVAL
            if secrets.compare_digest(totp.at(at), code.strip().replace(" ", "")):
                return at // TOTP_INTERVAL
        return self._current_step()

    async def _spend_recovery_code(self, user_id: UUID, code: str) -> bool:
        candidate = code.strip().replace(" ", "").replace("-", "").upper()
        for record in await self._recovery_codes(user_id):
            if record.used_at is not None:
                continue
            if self._hasher.verify_password(candidate, record.code_hash):
                record.used_at = self._now()
                return True
        return False

    @staticmethod
    def _new_recovery_code() -> str:
        alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no look-alikes
        return "".join(secrets.choice(alphabet) for _ in range(10))
