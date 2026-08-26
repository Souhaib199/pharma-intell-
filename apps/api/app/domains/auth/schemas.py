from collections.abc import Iterable
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.domains.users.models import User


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=1024)


class AuthenticatedUserRead(BaseModel):
    id: UUID
    tenant_id: UUID
    email: EmailStr
    first_name: str
    last_name: str
    is_active: bool
    permissions: list[str] = Field(default_factory=list)

    @classmethod
    def from_user(
        cls,
        user: User,
        permissions: Iterable[str] = (),
    ) -> "AuthenticatedUserRead":
        return cls(
            id=user.id,
            tenant_id=user.tenant_id,
            email=user.email,
            first_name=user.first_name,
            last_name=user.last_name,
            is_active=user.status == "active",
            permissions=sorted(permissions),
        )
