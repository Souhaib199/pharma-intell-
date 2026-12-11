import re
from datetime import datetime
from decimal import Decimal
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.domains.pharmacies.models import PharmacyStatus
from app.domains.tenants.schemas import validate_country_code

LEGAL_IDENTITY_FIELDS = (
    "legal_form",
    "register_number",
    "tax_id",
    "statistical_id",
    "taxation_article",
    "pharmacist_licence_number",
)
CUSTOMER_CODE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9-]{2,31}$")


def clean_optional_text(value: str | None, *, max_length: int) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    if not normalized:
        return None
    if len(normalized) > max_length:
        raise ValueError(f"Value must be at most {max_length} characters.")
    return normalized


def validate_customer_code(value: str) -> str:
    normalized = value.strip().upper()
    if not CUSTOMER_CODE_PATTERN.fullmatch(normalized):
        raise ValueError("Customer code must use 3-32 uppercase letters, numbers, or hyphens.")
    return normalized


class PharmacyCreate(BaseModel):
    legal_name: str = Field(min_length=1, max_length=255)
    trade_name: str | None = Field(default=None, max_length=255)
    customer_code: str = Field(min_length=3, max_length=32)
    country_code: str = Field(default="DZ", min_length=2, max_length=2)
    region_code: str | None = Field(default=None, max_length=32)
    region_name: str | None = Field(default=None, max_length=120)
    locality: str | None = Field(default=None, max_length=120)
    postal_address: str | None = Field(default=None, max_length=500)
    latitude: Decimal | None = Field(
        default=None, ge=Decimal("-90"), le=Decimal("90"), max_digits=9, decimal_places=6
    )
    longitude: Decimal | None = Field(
        default=None, ge=Decimal("-180"), le=Decimal("180"), max_digits=9, decimal_places=6
    )
    business_phone: str | None = Field(default=None, max_length=32)
    business_email: EmailStr | None = Field(default=None, max_length=320)
    legal_form: str | None = Field(default=None, max_length=80)
    register_number: str | None = Field(default=None, max_length=40)
    tax_id: str | None = Field(default=None, max_length=32)
    statistical_id: str | None = Field(default=None, max_length=32)
    taxation_article: str | None = Field(default=None, max_length=40)
    pharmacist_licence_number: str | None = Field(default=None, max_length=40)

    @field_validator("legal_name")
    @classmethod
    def clean_legal_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Legal name must not be blank.")
        return normalized

    @field_validator("trade_name")
    @classmethod
    def clean_trade_name(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=255)

    @field_validator("customer_code")
    @classmethod
    def clean_customer_code(cls, value: str) -> str:
        return validate_customer_code(value)

    @field_validator("country_code")
    @classmethod
    def clean_country_code(cls, value: str) -> str:
        return validate_country_code(value)

    @field_validator("region_code")
    @classmethod
    def clean_region_code(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=32)

    @field_validator("region_name")
    @classmethod
    def clean_region_name(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=120)

    @field_validator("locality")
    @classmethod
    def clean_locality(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=120)

    @field_validator("postal_address")
    @classmethod
    def clean_postal_address(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=500)

    @field_validator("business_phone")
    @classmethod
    def clean_business_phone(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=32)

    @field_validator("business_email")
    @classmethod
    def clean_business_email(cls, value: EmailStr | None) -> str | None:
        return str(value).strip().lower() if value is not None else None

    @field_validator(*LEGAL_IDENTITY_FIELDS, mode="before")
    @classmethod
    def clean_legal_identity(cls, value: object) -> object:
        # Stored exactly as typed, trimmed, like the company's own numbers:
        # a guess at the official shape would refuse a real number.
        if isinstance(value, str):
            return value.strip() or None
        return value

    @model_validator(mode="after")
    def validate_coordinates(self) -> Self:
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude and longitude must be provided together.")
        return self


class PharmacyUpdate(BaseModel):
    legal_name: str | None = Field(default=None, min_length=1, max_length=255)
    trade_name: str | None = Field(default=None, max_length=255)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    region_code: str | None = Field(default=None, max_length=32)
    region_name: str | None = Field(default=None, max_length=120)
    locality: str | None = Field(default=None, max_length=120)
    postal_address: str | None = Field(default=None, max_length=500)
    latitude: Decimal | None = Field(
        default=None, ge=Decimal("-90"), le=Decimal("90"), max_digits=9, decimal_places=6
    )
    longitude: Decimal | None = Field(
        default=None, ge=Decimal("-180"), le=Decimal("180"), max_digits=9, decimal_places=6
    )
    business_phone: str | None = Field(default=None, max_length=32)
    business_email: EmailStr | None = Field(default=None, max_length=320)
    legal_form: str | None = Field(default=None, max_length=80)
    register_number: str | None = Field(default=None, max_length=40)
    tax_id: str | None = Field(default=None, max_length=32)
    statistical_id: str | None = Field(default=None, max_length=32)
    taxation_article: str | None = Field(default=None, max_length=40)
    pharmacist_licence_number: str | None = Field(default=None, max_length=40)
    status: PharmacyStatus | None = None

    @field_validator("legal_name")
    @classmethod
    def clean_legal_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Legal name must not be blank.")
        return normalized

    @field_validator("trade_name")
    @classmethod
    def clean_trade_name(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=255)

    @field_validator("country_code")
    @classmethod
    def clean_country_code(cls, value: str | None) -> str | None:
        return validate_country_code(value) if value is not None else None

    @field_validator("region_code")
    @classmethod
    def clean_region_code(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=32)

    @field_validator("region_name")
    @classmethod
    def clean_region_name(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=120)

    @field_validator("locality")
    @classmethod
    def clean_locality(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=120)

    @field_validator("postal_address")
    @classmethod
    def clean_postal_address(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=500)

    @field_validator("business_phone")
    @classmethod
    def clean_business_phone(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=32)

    @field_validator("business_email")
    @classmethod
    def clean_business_email(cls, value: EmailStr | None) -> str | None:
        return str(value).strip().lower() if value is not None else None

    @field_validator(*LEGAL_IDENTITY_FIELDS, mode="before")
    @classmethod
    def clean_legal_identity(cls, value: object) -> object:
        # Stored exactly as typed, trimmed, like the company's own numbers:
        # a guess at the official shape would refuse a real number.
        if isinstance(value, str):
            return value.strip() or None
        return value

    @model_validator(mode="after")
    def require_change(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("At least one pharmacy field must be provided for update.")
        return self


class PharmacyRead(BaseModel):
    id: UUID
    tenant_id: UUID
    legal_name: str
    trade_name: str | None
    customer_code: str
    status: PharmacyStatus
    country_code: str
    region_code: str | None
    region_name: str | None
    locality: str | None
    postal_address: str | None
    latitude: Decimal | None
    longitude: Decimal | None
    business_phone: str | None
    business_email: EmailStr | None
    legal_form: str | None = None
    register_number: str | None = None
    tax_id: str | None = None
    statistical_id: str | None = None
    taxation_article: str | None = None
    pharmacist_licence_number: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PharmacyPage(BaseModel):
    items: list[PharmacyRead]
    page: int
    page_size: int
    total: int
