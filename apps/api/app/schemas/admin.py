"""API contracts for tenant-administrator operations."""

from datetime import datetime
from decimal import Decimal
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.domains.rbac.models import RoleStatus
from app.domains.rbac.schemas import validate_permission_code, validate_role_key
from app.domains.tenants.schemas import (
    validate_country_code,
    validate_currency_code,
    validate_timezone,
)
from app.domains.users.models import UserStatus
from app.domains.users.schemas import normalize_email


class AdminTenantUpdate(BaseModel):
    legal_name: str | None = Field(default=None, min_length=1, max_length=255)
    display_name: str | None = Field(default=None, min_length=1, max_length=255)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    default_currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    default_timezone: str | None = Field(default=None, min_length=1, max_length=64)

    @field_validator("legal_name", "display_name")
    @classmethod
    def clean_names(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("Name must not be blank.")
        return normalized

    @field_validator("country_code")
    @classmethod
    def clean_country_code(cls, value: str | None) -> str | None:
        return validate_country_code(value) if value is not None else value

    @field_validator("default_currency_code")
    @classmethod
    def clean_currency_code(cls, value: str | None) -> str | None:
        return validate_currency_code(value) if value is not None else value

    @field_validator("default_timezone")
    @classmethod
    def clean_timezone(cls, value: str | None) -> str | None:
        return validate_timezone(value) if value is not None else value

    @model_validator(mode="after")
    def require_change(self) -> Self:
        if not self.model_fields_set or all(
            getattr(self, field_name) is None for field_name in self.model_fields_set
        ):
            raise ValueError("At least one tenant field must be provided for update.")
        return self


class AdminTenantIdentity(BaseModel):
    """What the company prints about itself on invoices and delivery notes.

    Sent whole, like the paper form it replaces: a field left empty is
    cleared. Nothing here is checked against an official format; the
    registry numbers are stored exactly as typed, trimmed, because a wrong
    guess at their shape would refuse a real number.
    """

    legal_form: str | None = Field(default=None, max_length=80)
    activity_nature: str | None = Field(default=None, max_length=160)
    share_capital: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    register_number: str | None = Field(default=None, max_length=40)
    tax_id: str | None = Field(default=None, max_length=32)
    statistical_id: str | None = Field(default=None, max_length=32)
    taxation_article: str | None = Field(default=None, max_length=40)
    postal_address: str | None = Field(default=None, max_length=500)
    business_phone: str | None = Field(default=None, max_length=32)
    business_fax: str | None = Field(default=None, max_length=32)
    business_email: EmailStr | None = Field(default=None, max_length=320)
    bank_name: str | None = Field(default=None, max_length=160)
    bank_account_number: str | None = Field(default=None, max_length=40)

    model_config = ConfigDict(from_attributes=True)

    @field_validator(
        "legal_form",
        "activity_nature",
        "register_number",
        "tax_id",
        "statistical_id",
        "taxation_article",
        "postal_address",
        "business_phone",
        "business_fax",
        "business_email",
        "bank_name",
        "bank_account_number",
        mode="before",
    )
    @classmethod
    def empty_is_cleared(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @field_validator("share_capital", mode="before")
    @classmethod
    def empty_capital_is_cleared(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class AdminUserCreate(BaseModel):
    email: EmailStr = Field(max_length=320)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=1024)

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str) -> str:
        return normalize_email(value)

    @field_validator("first_name", "last_name")
    @classmethod
    def clean_names(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Name must not be blank.")
        return normalized


class AdminUserUpdate(BaseModel):
    email: EmailStr | None = Field(default=None, max_length=320)
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    status: UserStatus | None = None

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str | None) -> str | None:
        return normalize_email(value) if value is not None else value

    @field_validator("first_name", "last_name")
    @classmethod
    def clean_names(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("Name must not be blank.")
        return normalized

    @model_validator(mode="after")
    def require_change(self) -> Self:
        if not self.model_fields_set or all(
            getattr(self, field_name) is None for field_name in self.model_fields_set
        ):
            raise ValueError("At least one user field must be provided for update.")
        return self


class AdminUserRead(BaseModel):
    id: UUID
    tenant_id: UUID
    email: EmailStr
    first_name: str
    last_name: str
    status: UserStatus
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AdminUserPage(BaseModel):
    items: list[AdminUserRead]
    page: int
    page_size: int
    total: int


class AdminRoleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    key: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    permission_codes: list[str] = Field(default_factory=list, max_length=100)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Role name must not be blank.")
        return normalized

    @field_validator("key")
    @classmethod
    def clean_key(cls, value: str) -> str:
        return validate_role_key(value)

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        return normalized or None

    @field_validator("permission_codes")
    @classmethod
    def clean_permission_codes(cls, values: list[str]) -> list[str]:
        return sorted({validate_permission_code(value) for value in values})


class AdminRoleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    status: RoleStatus | None = None
    permission_codes: list[str] | None = Field(default=None, max_length=100)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("Role name must not be blank.")
        return normalized

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        return normalized or None

    @field_validator("permission_codes")
    @classmethod
    def clean_permission_codes(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        return sorted({validate_permission_code(value) for value in values})

    @model_validator(mode="after")
    def require_change(self) -> Self:
        if not self.model_fields_set or all(
            getattr(self, field_name) is None for field_name in self.model_fields_set
        ):
            raise ValueError("At least one role field must be provided for update.")
        return self


class AdminRoleRead(BaseModel):
    id: UUID
    tenant_id: UUID
    name: str
    key: str
    description: str | None
    status: RoleStatus
    permission_codes: list[str]
    created_at: datetime
    updated_at: datetime


class AdminRolePage(BaseModel):
    items: list[AdminRoleRead]
    page: int
    page_size: int
    total: int


class AdminPermissionRead(BaseModel):
    code: str
    description: str


class AdminAssignmentRead(BaseModel):
    status: str
