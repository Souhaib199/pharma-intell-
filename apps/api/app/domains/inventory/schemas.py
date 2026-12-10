from datetime import date, datetime
from enum import StrEnum
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domains.inventory.gates import TemperatureClass
from app.domains.inventory.models import (
    BatchQualityStatus,
    BatchStatus,
    LocationStatus,
    LocationType,
    MovementType,
    WarehouseStatus,
)
from app.domains.tenants.schemas import validate_country_code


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


def clean_code(value: str, *, max_length: int, label: str) -> str:
    normalized = value.strip().upper()
    if len(normalized) < 3 or len(normalized) > max_length:
        raise ValueError(f"{label} must be between 3 and {max_length} characters.")
    if not all(character.isalnum() or character == "-" for character in normalized):
        raise ValueError(f"{label} must use letters, numbers, or hyphens.")
    return normalized


class AdjustmentDirection(StrEnum):
    IN = "in"
    OUT = "out"


class InventoryStatus(StrEnum):
    AVAILABLE = "available"
    NEAR_EXPIRY = "near_expiry"
    EXPIRED = "expired"
    OUT_OF_STOCK = "out_of_stock"


class ExpiryBucket(StrEnum):
    EXPIRED = "expired"
    WITHIN_30_DAYS = "within_30_days"
    WITHIN_60_DAYS = "within_60_days"
    WITHIN_90_DAYS = "within_90_days"
    OVER_90_DAYS = "over_90_days"


class WarehouseCreate(BaseModel):
    warehouse_code: str = Field(min_length=3, max_length=32)
    name: str = Field(min_length=1, max_length=255)
    country_code: str = Field(default="DZ", min_length=2, max_length=2)
    region_code: str | None = Field(default=None, max_length=32)
    city: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=500)

    @field_validator("warehouse_code")
    @classmethod
    def validate_warehouse_code(cls, value: str) -> str:
        return clean_code(value, max_length=32, label="Warehouse code")

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return clean_required_text(value, max_length=255, label="Warehouse name")

    @field_validator("country_code")
    @classmethod
    def validate_country(cls, value: str) -> str:
        return validate_country_code(value)

    @field_validator("region_code", "city", "address")
    @classmethod
    def validate_optional_text(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=500)


class WarehouseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    region_code: str | None = Field(default=None, max_length=32)
    city: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=500)
    status: WarehouseStatus | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        return (
            clean_required_text(value, max_length=255, label="Warehouse name") if value else value
        )

    @field_validator("country_code")
    @classmethod
    def validate_country(cls, value: str | None) -> str | None:
        return validate_country_code(value) if value is not None else None

    @field_validator("region_code", "city", "address")
    @classmethod
    def validate_optional_text(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=500)

    @model_validator(mode="after")
    def require_change(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("At least one warehouse field must be provided for update.")
        return self


class WarehouseRead(BaseModel):
    id: UUID
    tenant_id: UUID
    warehouse_code: str
    name: str
    status: WarehouseStatus
    country_code: str
    region_code: str | None
    city: str | None
    address: str | None
    location_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class WarehousePage(BaseModel):
    items: list[WarehouseRead]
    page: int
    page_size: int
    total: int


class LocationCreate(BaseModel):
    location_code: str = Field(min_length=3, max_length=32)
    name: str = Field(min_length=1, max_length=255)
    #: What the location is for. Separate from what it can hold, below.
    location_type: LocationType = LocationType.STORAGE
    temperature_class: TemperatureClass = TemperatureClass.AMBIENT
    #: Locked storage for psychotropes and stupéfiants.
    secure: bool = False

    @field_validator("location_code")
    @classmethod
    def validate_location_code(cls, value: str) -> str:
        return clean_code(value, max_length=32, label="Location code")

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return clean_required_text(value, max_length=255, label="Location name")


class LocationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    location_type: LocationType | None = None
    temperature_class: TemperatureClass | None = None
    secure: bool | None = None
    status: LocationStatus | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        return clean_required_text(value, max_length=255, label="Location name") if value else value

    @model_validator(mode="after")
    def require_change(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("At least one location field must be provided for update.")
        return self


class LocationRead(BaseModel):
    id: UUID
    tenant_id: UUID
    warehouse_id: UUID
    location_code: str
    name: str
    location_type: LocationType
    temperature_class: TemperatureClass
    secure: bool
    status: LocationStatus
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class LocationPage(BaseModel):
    items: list[LocationRead]
    page: int
    page_size: int
    total: int


class BatchCreate(BaseModel):
    product_id: UUID
    batch_number: str = Field(min_length=1, max_length=120)
    manufacture_date: date | None = None
    expiry_date: date
    supplier_id: UUID | None = None
    received_date: date | None = None
    status: BatchStatus = BatchStatus.ACTIVE

    @field_validator("batch_number")
    @classmethod
    def validate_batch_number(cls, value: str) -> str:
        return clean_required_text(value, max_length=120, label="Batch number")

    @model_validator(mode="after")
    def validate_dates(self) -> Self:
        if self.manufacture_date and self.manufacture_date > self.expiry_date:
            raise ValueError("Manufacture date cannot be after expiry date.")
        return self


class BatchUpdate(BaseModel):
    status: BatchStatus


class BatchRead(BaseModel):
    id: UUID
    tenant_id: UUID
    product_id: UUID
    product_code: str
    product_name: str
    batch_number: str
    manufacture_date: date | None
    expiry_date: date
    supplier_id: UUID | None
    supplier_name: str | None
    received_date: date | None
    status: BatchStatus
    quality_status: BatchQualityStatus = BatchQualityStatus.RELEASED
    quantity: int = 0
    expiry_days: int
    expiry_bucket: ExpiryBucket
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BatchPage(BaseModel):
    items: list[BatchRead]
    page: int
    page_size: int
    total: int


class InventoryRead(BaseModel):
    tenant_id: UUID
    location_id: UUID
    warehouse_id: UUID
    product_id: UUID
    batch_id: UUID
    warehouse_code: str
    warehouse_name: str
    location_code: str
    location_name: str
    product_code: str
    product_name: str
    batch_number: str
    expiry_date: date
    quantity: int
    available_quantity: int
    status: InventoryStatus
    quality_status: BatchQualityStatus = BatchQualityStatus.RELEASED
    expiry_days: int
    expiry_bucket: ExpiryBucket


class InventoryPage(BaseModel):
    items: list[InventoryRead]
    page: int
    page_size: int
    total: int


class InventorySummary(BaseModel):
    stocked_products: int
    total_units: int
    near_expiry_batches: int
    expired_batches: int
    warehouse_count: int


class StockReceiptCreate(BaseModel):
    warehouse_id: UUID
    location_id: UUID
    product_id: UUID
    batch_id: UUID | None = None
    batch_number: str | None = Field(default=None, min_length=1, max_length=120)
    manufacture_date: date | None = None
    expiry_date: date | None = None
    supplier_id: UUID | None = None
    received_date: date | None = None
    quantity: int = Field(gt=0, le=1_000_000_000)
    reference: str | None = Field(default=None, max_length=120)

    @field_validator("batch_number", "reference")
    @classmethod
    def validate_optional_text(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=120)

    @model_validator(mode="after")
    def validate_batch_input(self) -> Self:
        if self.batch_id is None and (not self.batch_number or self.expiry_date is None):
            raise ValueError("Provide an existing batch or a batch number and expiry date.")
        if self.batch_id is not None and self.batch_number is not None:
            raise ValueError("Use either an existing batch or new batch details, not both.")
        if self.manufacture_date and self.expiry_date and self.manufacture_date > self.expiry_date:
            raise ValueError("Manufacture date cannot be after expiry date.")
        return self


class StockAdjustmentCreate(BaseModel):
    location_id: UUID
    product_id: UUID
    batch_id: UUID
    direction: AdjustmentDirection
    quantity: int = Field(gt=0, le=1_000_000_000)
    reason: str = Field(min_length=1, max_length=255)
    reference: str | None = Field(default=None, max_length=120)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        return clean_required_text(value, max_length=255, label="Adjustment reason")

    @field_validator("reference")
    @classmethod
    def validate_reference(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=120)


class StockTransferCreate(BaseModel):
    source_location_id: UUID
    destination_location_id: UUID
    product_id: UUID
    batch_id: UUID
    quantity: int = Field(gt=0, le=1_000_000_000)
    reference: str | None = Field(default=None, max_length=120)

    @field_validator("reference")
    @classmethod
    def validate_reference(cls, value: str | None) -> str | None:
        return clean_optional_text(value, max_length=120)

    @model_validator(mode="after")
    def validate_locations(self) -> Self:
        if self.source_location_id == self.destination_location_id:
            raise ValueError("Source and destination locations must be different.")
        return self


class StockMovementRead(BaseModel):
    id: UUID
    tenant_id: UUID
    product_id: UUID
    batch_id: UUID
    source_location_id: UUID | None
    destination_location_id: UUID | None
    quantity: int
    movement_type: MovementType
    movement_group_id: UUID | None
    reference: str | None
    reason: str | None
    actor_user_id: UUID
    occurred_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class StockMovementPage(BaseModel):
    items: list[StockMovementRead]
    page: int
    page_size: int
    total: int


class InventoryOperation(BaseModel):
    balances: list[InventoryRead]
    movements: list[StockMovementRead]


class PutAwayCreate(BaseModel):
    """Gate three, as an instruction rather than an accident.

    Receiving drops goods on the dock or in quarantine. Put-away is the
    deliberate act of placing them on a pick face that suits them, and it
    is the step that finally lets the gates open — so the movement log can
    answer "when did this become sellable, and who made it so".
    """

    batch_id: UUID
    from_location_id: UUID
    to_location_id: UUID
    quantity: int = Field(gt=0)


class PutAwayCandidate(BaseModel):
    """A lot standing where it cannot be sold from, and where it may go."""

    batch_id: UUID
    product_id: UUID
    product_code: str
    product_name: str
    storage_class: str
    batch_number: str
    expiry_date: date
    quality_status: str
    quantity: int
    from_location_id: UUID
    from_location_code: str
    from_location_name: str
    #: Computed by the server's own gate, so the screen never has to guess.
    suitable_location_ids: list[UUID]


class PutAwayQueue(BaseModel):
    items: list[PutAwayCandidate]
    #: Every active location, so a destination can be named without a
    #: second call and no offered id is one the client cannot resolve.
    locations: list[LocationRead]
