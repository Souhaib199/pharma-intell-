import re
from datetime import datetime
from typing import Self
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domains.tenants.models import TenantStatus

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def validate_slug(value: str) -> str:
    normalized = value.strip()
    if not SLUG_PATTERN.fullmatch(normalized):
        raise ValueError("Slug must use lowercase letters, numbers, and single hyphens.")

    return normalized


def validate_country_code(value: str) -> str:
    normalized = value.strip().upper()
    if len(normalized) != 2 or not normalized.isalpha():
        raise ValueError("Country code must be a two-letter ISO-style code.")

    return normalized


def validate_currency_code(value: str) -> str:
    normalized = value.strip().upper()
    if len(normalized) != 3 or not normalized.isalpha():
        raise ValueError("Currency code must be a three-letter ISO 4217-style code.")

    return normalized


def validate_timezone(value: str) -> str:
    normalized = value.strip()
    try:
        ZoneInfo(normalized)
    except ZoneInfoNotFoundError as exc:
        raise ValueError("Timezone must be a valid IANA timezone.") from exc

    return normalized


class TenantCreate(BaseModel):
    legal_name: str = Field(min_length=1, max_length=255)
    display_name: str = Field(min_length=1, max_length=255)
    slug: str = Field(min_length=1, max_length=80)
    country_code: str = Field(default="DZ", min_length=2, max_length=2)
    default_currency_code: str = Field(default="DZD", min_length=3, max_length=3)
    default_timezone: str = Field(default="Africa/Algiers", min_length=1, max_length=64)

    @field_validator("legal_name", "display_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Name must not be blank.")

        return normalized

    @field_validator("slug")
    @classmethod
    def clean_slug(cls, value: str) -> str:
        return validate_slug(value)

    @field_validator("country_code")
    @classmethod
    def clean_country_code(cls, value: str) -> str:
        return validate_country_code(value)

    @field_validator("default_currency_code")
    @classmethod
    def clean_currency_code(cls, value: str) -> str:
        return validate_currency_code(value)

    @field_validator("default_timezone")
    @classmethod
    def clean_timezone(cls, value: str) -> str:
        return validate_timezone(value)


class TenantUpdate(BaseModel):
    legal_name: str | None = Field(default=None, min_length=1, max_length=255)
    display_name: str | None = Field(default=None, min_length=1, max_length=255)
    status: TenantStatus | None = None
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    default_currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    default_timezone: str | None = Field(default=None, min_length=1, max_length=64)

    @field_validator("legal_name", "display_name")
    @classmethod
    def clean_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return value

        normalized = value.strip()
        if not normalized:
            raise ValueError("Name must not be blank.")

        return normalized

    @field_validator("country_code")
    @classmethod
    def clean_optional_country_code(cls, value: str | None) -> str | None:
        return validate_country_code(value) if value is not None else value

    @field_validator("default_currency_code")
    @classmethod
    def clean_optional_currency_code(cls, value: str | None) -> str | None:
        return validate_currency_code(value) if value is not None else value

    @field_validator("default_timezone")
    @classmethod
    def clean_optional_timezone(cls, value: str | None) -> str | None:
        return validate_timezone(value) if value is not None else value

    @model_validator(mode="after")
    def require_at_least_one_change(self) -> Self:
        if not self.model_fields_set or all(
            getattr(self, field_name) is None for field_name in self.model_fields_set
        ):
            raise ValueError("At least one tenant field must be provided for update.")

        return self


class TenantRead(BaseModel):
    id: UUID
    legal_name: str
    display_name: str
    slug: str
    status: TenantStatus
    country_code: str
    default_currency_code: str
    default_timezone: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
