"""Application service for password login and opaque server-side sessions."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.mixins import utc_now
from app.db.tenancy import platform_scope, tenant_scope
from app.domains.auth.models import AuthSession, UserCredential
from app.domains.rbac.service import RBACService
from app.domains.tenants.models import Tenant, TenantStatus
from app.domains.users.models import User, UserStatus
from app.domains.users.schemas import normalize_email
from app.services.authorization import CurrentActor
from app.services.passwords import PasswordHasherService

SESSION_TOKEN_BYTES = 32
_DUMMY_PASSWORD_HASH = PasswordHasherService().hash_password(
    "pharma-intelligence-invalid-password-sentinel"
)


@dataclass(frozen=True, slots=True)
class AuthenticatedContext:
    actor: CurrentActor
    user: User
    session: AuthSession


class AuthenticationService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.passwords = PasswordHasherService(
            time_cost=settings.password_hash_time_cost,
            memory_cost=settings.password_hash_memory_cost,
            parallelism=settings.password_hash_parallelism,
            hash_len=settings.password_hash_hash_len,
            salt_len=settings.password_hash_salt_len,
        )

    async def authenticate_password(self, email: str, password: str) -> User | None:
        statement = (
            select(User, UserCredential)
            .join(UserCredential, UserCredential.user_id == User.id)
            .join(Tenant, Tenant.id == User.tenant_id)
            .where(
                User.normalized_email == normalize_email(email),
                Tenant.status == TenantStatus.ACTIVE.value,
            )
        )
        # Cross-tenant by necessity. All a person types is an email address;
        # which tenant it belongs to is the answer, not something that can be
        # known in advance. `users` carries a policy, so without this the
        # query matches nothing and every correct password is rejected as
        # wrong — silently, because a missing row and a bad password look
        # identical from here.
        async with platform_scope(self.session):
            result = await self.session.execute(statement)
        row = result.one_or_none()

        if row is None:
            self.passwords.verify_password(password, _DUMMY_PASSWORD_HASH)
            return None

        user, credential = row
        password_valid = self.passwords.verify_password(password, credential.password_hash)

        if not password_valid:
            return None

        if user.status != UserStatus.ACTIVE.value:
            return None

        if credential.password_hash and self.passwords.needs_rehash(credential.password_hash):
            credential.password_hash = self.passwords.hash_password(password)
            await self.session.flush()

        return user

    async def second_factor_enabled(self, user_id: UUID) -> bool:
        from app.services.account import mfa_enabled

        return await mfa_enabled(self.session, user_id)

    async def verify_second_factor(self, user_id: UUID, code: str) -> None:
        """Check and spend a code; raises MfaError or MfaUnavailable."""
        from app.services.account import mfa_service

        await mfa_service(self.session, self.settings).verify(user_id, code)

    async def create_session(self, user_id: UUID) -> tuple[AuthSession, str]:
        raw_token = secrets.token_urlsafe(SESSION_TOKEN_BYTES)
        session = AuthSession(
            user_id=user_id,
            token_hash=hash_session_token(raw_token),
            expires_at=utc_now() + timedelta(seconds=self.settings.session_ttl_seconds),
        )
        self.session.add(session)
        await self.session.flush()
        return session, raw_token

    async def resolve_permissions(self, user: User) -> frozenset[str]:
        """The permission codes this user effectively holds in their tenant.

        Shared by login and session resolution so that both describe the same
        user the same way. A login response that omits them is a trap: a client
        that trusts it renders an application with every screen withheld.

        Bound to the user's own tenant rather than relying on an ambient
        context: at login there is none yet, and roles are tenant-scoped, so
        without this the answer is an empty set.
        """
        async with tenant_scope(self.session, user.tenant_id):
            codes = await RBACService(self.session).resolve_effective_permissions_for_tenant_user(
                user.tenant_id,
                user,
            )
        return frozenset(codes)

    async def resolve_session(self, raw_token: str | None) -> AuthenticatedContext | None:
        if not raw_token or len(raw_token) > 512:
            return None

        now = utc_now()
        statement = (
            select(AuthSession, User)
            .join(User, User.id == AuthSession.user_id)
            .join(Tenant, Tenant.id == User.tenant_id)
            .where(
                AuthSession.token_hash == hash_session_token(raw_token),
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > now,
                User.status == UserStatus.ACTIVE.value,
                Tenant.status == TenantStatus.ACTIVE.value,
            )
        )
        # Same reason as the login lookup: the cookie names a session, the
        # session names a user, and only the user names the tenant. Every
        # authenticated request passes through here, so a scope that is too
        # narrow locks the whole product out rather than one screen.
        async with platform_scope(self.session):
            result = await self.session.execute(statement)
        row = result.one_or_none()

        if row is None:
            return None

        session, user = row
        actor = CurrentActor(
            user_id=user.id,
            tenant_id=user.tenant_id,
            permissions=await self.resolve_permissions(user),
            is_active=True,
        )
        return AuthenticatedContext(actor=actor, user=user, session=session)

    async def revoke_session(self, raw_token: str | None) -> bool:
        if not raw_token or len(raw_token) > 512:
            return False

        revoked_at = utc_now()
        result = await self.session.execute(
            update(AuthSession)
            .where(
                AuthSession.token_hash == hash_session_token(raw_token),
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at, updated_at=revoked_at)
        )
        return bool(result.rowcount)

    async def revoke_all_sessions_for_user(self, user_id: UUID) -> int:
        """Invalidate every active session for administrative deactivation flows."""

        revoked_at = utc_now()
        result = await self.session.execute(
            update(AuthSession)
            .where(
                AuthSession.user_id == user_id,
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at, updated_at=revoked_at)
        )
        return int(result.rowcount or 0)


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(SESSION_TOKEN_BYTES)


def csrf_token_for_session(raw_session_token: str) -> str:
    """The anti-forgery token that belongs to one session.

    Derived from the session rather than stored in a second cookie, so it
    survives a proxy that passes on only one Set-Cookie header. Another site
    can neither read the session cookie (http-only) nor this value (it travels
    only in same-origin JSON), so it still proves the request came from our
    own page. The prefix keeps it distinct from the stored session hash.
    """

    return hashlib.sha256(b"csrf:" + raw_session_token.encode("utf-8")).hexdigest()


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
