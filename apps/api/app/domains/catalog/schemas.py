import re
from datetime import datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.domains.catalog.models import (
    DosageForm,
    ManufacturerStatus,
    ProductCategory,
    ProductStatus,
    StorageClass,
    SupplierStatus,
)
from app.domains.tenants.schemas import validate_country_code

CODE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9-]{2,63}$")
SUPPLIER_CODE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9-]{2,31}$")
GTIN_PATTERN = re.compile(r"^[0-9]{8,14}$")


def clean_required_text(value: str, *, max_length: int, label: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{label} must not be blank.")
    if len(normalized) > max_length:
        raise ValueError(f"{label} must be at most {max_length} characters.")
    return normalized


def clean_optional_text(value: str | None, *, max_length: int) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    if not normalized:
        return None
    if len(normalized) > max_length:
        raise ValueError(f"Value must be at most {max_length} characters.")
    return normalized


def clean_code(value: str, *, pattern: re.Pattern[str], label: str) -> str:
    normalized = value.strip().upper()
    if not pattern.fullmatch(normalized):
        raise ValueError(f"{label} must use uppercase letters, numbers, or hyphens.")
    return normalized


class ManufacturerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    country_code: str = Field(default="DZ", min_length=2, max_length=2)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        return clean_required_text(value, max_length=255, label="Manufacturer name")

    @field_validator("country_code")
    @classmethod
    def clean_country_code(cls, value: str) -> str:
        return validate_country_code(value)


class ManufacturerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    status: ManufacturerStatus | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        return (
            clean_required_text(value, max_length=255, label="Manufacturer name")
            if value
            else value
        )

    @field_validator("country_code")
    @classmethod
    def clean_country_code(cls, value: str | None) -> str | None:
        return validate_country_code(value) if value is not None else None

    @model_validator(mode="after")
    def require_change(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("At least one manufacturer field must be provided for update.")
        return self


class ManufacturerRead(BaseModel):
    id: UUID
    tenant_id: UUID
    name: str
    country_code: str
    status: ManufacturerStatus
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SupplierCreate(BaseModel):
    supplier_code: str = Field(min_length=3, max_length=32)
    legal_name: str = Field(min_length=1, max_length=255)
    display_name: str | None = Field(default=None, max_length=255)
    country_code: str = Field(default="DZ", min_length=2, max_length=2)
    business_phone: str | None = Field(default=None, max_length=32)
    business_email: EmailStr | None = Field(default=None, max_length=320)
    address: str | None = Field(default=None, max_length=500)

    @field_validator("supplier_code")
    @classmethod
    def clean_supplier_code(cls, value: str) -> str:
        return clean_code(value, pattern=SUPPLIER_CODE_PATTERN, label="Supplier code")

    @field_validator("legal_name")
    @classmethod
    def clean_legal_name(cls, value: str) -> str:
        return clean_required_text(value, max_length=255, label="Legal name")

    @field_validator("display_name", "business_phone", "address")
    @classmethod
    def clean_optional_fields(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=500)

    @field_validator("country_code")
    @classmethod
    def clean_country_code(cls, value: str) -> str:
        return validate_country_code(value)

    @field_validator("business_email")
    @classmethod
    def clean_business_email(cls, value: EmailStr | None) -> str | None:
        return str(value).strip().lower() if value is not None else None


class SupplierUpdate(BaseModel):
    legal_name: str | None = Field(default=None, min_length=1, max_length=255)
    display_name: str | None = Field(default=None, max_length=255)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    business_phone: str | None = Field(default=None, max_length=32)
    business_email: EmailStr | None = Field(default=None, max_length=320)
    address: str | None = Field(default=None, max_length=500)
    status: SupplierStatus | None = None

    @field_validator("legal_name")
    @classmethod
    def clean_legal_name(cls, value: str | None) -> str | None:
        return clean_required_text(value, max_length=255, label="Legal name") if value else value

    @field_validator("display_name", "business_phone", "address")
    @classmethod
    def clean_optional_fields(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=500)

    @field_validator("country_code")
    @classmethod
    def clean_country_code(cls, value: str | None) -> str | None:
        return validate_country_code(value) if value is not None else None

    @field_validator("business_email")
    @classmethod
    def clean_business_email(cls, value: EmailStr | None) -> str | None:
        return str(value).strip().lower() if value is not None else None

    @model_validator(mode="after")
    def require_change(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("At least one supplier field must be provided for update.")
        return self


class SupplierRead(BaseModel):
    id: UUID
    tenant_id: UUID
    supplier_code: str
    legal_name: str
    display_name: str | None
    country_code: str
    business_phone: str | None
    business_email: EmailStr | None
    address: str | None
    status: SupplierStatus
    product_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ProductCreate(BaseModel):
    product_code: str = Field(min_length=3, max_length=64)
    commercial_name: str = Field(min_length=1, max_length=255)
    generic_name: str | None = Field(default=None, max_length=255)
    category: ProductCategory = ProductCategory.MEDICINE
    strength: str | None = Field(default=None, max_length=120)
    dosage_form: DosageForm | None = None
    presentation: str | None = Field(default=None, max_length=255)
    manufacturer_id: UUID | None = None
    country_of_manufacture: str | None = Field(default=None, min_length=2, max_length=2)
    barcode_gtin: str | None = Field(default=None, max_length=14)
    registration_reference: str | None = Field(default=None, max_length=120)
    storage_class: StorageClass = StorageClass.AMBIENT

    @field_validator("product_code")
    @classmethod
    def clean_product_code(cls, value: str) -> str:
        return clean_code(value, pattern=CODE_PATTERN, label="Product code")

    @field_validator("commercial_name")
    @classmethod
    def clean_commercial_name(cls, value: str) -> str:
        return clean_required_text(value, max_length=255, label="Commercial name")

    @field_validator("generic_name", "strength", "presentation", "registration_reference")
    @classmethod
    def clean_optional_fields(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=255)

    @field_validator("country_of_manufacture")
    @classmethod
    def clean_country_of_manufacture(cls, value: str | None) -> str | None:
        return validate_country_code(value) if value is not None else None

    @field_validator("barcode_gtin")
    @classmethod
    def clean_barcode(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not GTIN_PATTERN.fullmatch(normalized):
            raise ValueError("Barcode must contain 8-14 digits.")
        return normalized


class ProductUpdate(BaseModel):
    commercial_name: str | None = Field(default=None, min_length=1, max_length=255)
    generic_name: str | None = Field(default=None, max_length=255)
    category: ProductCategory | None = None
    strength: str | None = Field(default=None, max_length=120)
    dosage_form: DosageForm | None = None
    presentation: str | None = Field(default=None, max_length=255)
    manufacturer_id: UUID | None = None
    country_of_manufacture: str | None = Field(default=None, min_length=2, max_length=2)
    barcode_gtin: str | None = Field(default=None, max_length=14)
    registration_reference: str | None = Field(default=None, max_length=120)
    storage_class: StorageClass | None = None
    status: ProductStatus | None = None

    @field_validator("commercial_name")
    @classmethod
    def clean_commercial_name(cls, value: str | None) -> str | None:
        return (
            clean_required_text(value, max_length=255, label="Commercial name") if value else value
        )

    @field_validator("generic_name", "strength", "presentation", "registration_reference")
    @classmethod
    def clean_optional_fields(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=255)

    @field_validator("country_of_manufacture")
    @classmethod
    def clean_country_of_manufacture(cls, value: str | None) -> str | None:
        return validate_country_code(value) if value is not None else None

    @field_validator("barcode_gtin")
    @classmethod
    def clean_barcode(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not GTIN_PATTERN.fullmatch(normalized):
            raise ValueError("Barcode must contain 8-14 digits.")
        return normalized

    @model_validator(mode="after")
    def require_change(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("At least one product field must be provided for update.")
        return self


class ProductRead(BaseModel):
    id: UUID
    tenant_id: UUID
    product_code: str
    commercial_name: str
    generic_name: str | None
    category: ProductCategory
    strength: str | None
    dosage_form: DosageForm | None
    presentation: str | None
    manufacturer_id: UUID | None
    manufacturer_name: str | None = None
    country_of_manufacture: str | None
    barcode_gtin: str | None
    registration_reference: str | None
    storage_class: StorageClass
    status: ProductStatus
    #: Overrides the company's pharmacy shelf time; null means its default.
    pharmacy_shelf_days: int | None = None
    supplier_count: int = 0
    #: Units across every depot, and those of them free to sell.
    stock_units: int = 0
    available_units: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ProductSupplierCreate(BaseModel):
    supplier_product_code: str | None = Field(default=None, max_length=100)
    is_preferred: bool = False

    @field_validator("supplier_product_code")
    @classmethod
    def clean_supplier_product_code(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=100)


class ProductSupplierRead(BaseModel):
    supplier_id: UUID
    supplier_code: str
    supplier_name: str
    supplier_product_code: str | None
    is_preferred: bool


class ProductPage(BaseModel):
    items: list[ProductRead]
    page: int
    page_size: int
    total: int


class SupplierPage(BaseModel):
    items: list[SupplierRead]
    page: int
    page_size: int
    total: int


class ManufacturerPage(BaseModel):
    items: list[ManufacturerRead]
    page: int
    page_size: int
    total: int
