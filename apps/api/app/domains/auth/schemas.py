from collections.abc import Iterable
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.domains.users.models import User


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=1024)
    #: The six digits from the authenticator app, or a recovery code. Only
    #: asked for, and only checked, when the account has two-step sign-in on.
    mfa_code: str | None = Field(default=None, max_length=32)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=1, max_length=1024)


class MfaCode(BaseModel):
    code: str = Field(min_length=1, max_length=32)


class MfaStatusRead(BaseModel):
    #: False when the server has no key to protect the secrets with.
    available: bool
    enabled: bool
    #: The account's roles can approve spending, move money, release stock or
    #: hand out permissions, so the policy says it should carry a second factor.
    required: bool
    recovery_codes_left: int


class MfaEnrolmentRead(BaseModel):
    secret: str
    otpauth_uri: str
    recovery_codes: list[str]


class AuthenticatedUserRead(BaseModel):
    id: UUID
    tenant_id: UUID
    email: EmailStr
    first_name: str
    last_name: str
    is_active: bool
    permissions: list[str] = Field(default_factory=list)
    #: Send back as the X-CSRF-Token header on every change. Present whenever
    #: the response comes from a cookie session.
    csrf_token: str | None = None

    @classmethod
    def from_user(
        cls,
        user: User,
        permissions: Iterable[str] = (),
        csrf_token: str | None = None,
    ) -> "AuthenticatedUserRead":
        return cls(
            id=user.id,
            tenant_id=user.tenant_id,
            email=user.email,
            first_name=user.first_name,
            last_name=user.last_name,
            is_active=user.status == "active",
            permissions=sorted(permissions),
            csrf_token=csrf_token,
        )
