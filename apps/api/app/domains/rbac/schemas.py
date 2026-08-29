import re
from datetime import datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domains.rbac.models import RoleStatus
from app.domains.rbac.permissions import FOUNDATIONAL_PERMISSION_CODES

ROLE_KEY_PATTERN = re.compile(r"^[a-z0-9]+(?:_[a-z0-9]+)*$")
PERMISSION_CODE_PATTERN = re.compile(r"^[a-z]+(?:\.[a-z][a-z0-9_]*)+$")


def validate_role_key(value: str) -> str:
    normalized = value.strip().lower()
    if not ROLE_KEY_PATTERN.fullmatch(normalized):
        raise ValueError("Role key must use lowercase letters, numbers, and underscores.")

    return normalized


def validate_permission_code(value: str) -> str:
    normalized = value.strip().lower()
    if not PERMISSION_CODE_PATTERN.fullmatch(normalized):
        raise ValueError("Permission code must use dot-separated lowercase words.")

    if normalized not in FOUNDATIONAL_PERMISSION_CODES:
        raise ValueError("Permission code is not registered as an application capability.")

    return normalized


class RoleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    key: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)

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


class RoleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    status: RoleStatus | None = None

    @field_validator("name")
    @classmethod
    def clean_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return value

        normalized = value.strip()
        if not normalized:
            raise ValueError("Role name must not be blank.")

        return normalized

    @field_validator("description")
    @classmethod
    def clean_optional_description(cls, value: str | None) -> str | None:
        if value is None:
            return value

        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def require_at_least_one_change(self) -> Self:
        if not self.model_fields_set or all(
            getattr(self, field_name) is None for field_name in self.model_fields_set
        ):
            raise ValueError("At least one role field must be provided for update.")

        return self


class PermissionCreate(BaseModel):
    code: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)

    @field_validator("code")
    @classmethod
    def clean_code(cls, value: str) -> str:
        return validate_permission_code(value)

    @field_validator("description")
    @classmethod
    def clean_permission_description(cls, value: str | None) -> str | None:
        if value is None:
            return value

        normalized = value.strip()
        return normalized or None


class RoleRead(BaseModel):
    id: UUID
    tenant_id: UUID
    name: str
    key: str
    description: str | None
    status: RoleStatus
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PermissionRead(BaseModel):
    id: UUID
    code: str
    description: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
