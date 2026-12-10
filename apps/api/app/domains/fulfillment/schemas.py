from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domains.fulfillment.models import FulfillmentStatus


def _text(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


class FulfillmentCreate(BaseModel):
    warehouse_id: UUID


class FulfillmentLineRead(BaseModel):
    id: UUID
    reservation_id: UUID
    order_line_id: UUID
    product_id: UUID
    product_code: str
    product_name: str
    batch_id: UUID
    batch_number: str
    location_id: UUID
    location_code: str
    quantity: int
    created_at: datetime


class FulfillmentRead(BaseModel):
    id: UUID
    tenant_id: UUID
    order_id: UUID
    order_number: str
    pharmacy_id: UUID
    pharmacy_code: str
    pharmacy_name: str
    warehouse_id: UUID
    warehouse_name: str
    status: FulfillmentStatus
    created_by: UUID
    prepared_by: UUID | None
    prepared_at: datetime | None
    dispatched_at: datetime | None
    delivered_at: datetime | None
    created_at: datetime
    updated_at: datetime
    lines: list[FulfillmentLineRead]


class FulfillmentPage(BaseModel):
    items: list[FulfillmentRead]
    page: int
    page_size: int
    total: int


class DeliveryCreate(BaseModel):
    fulfillment_id: UUID
    planned_date: date | None = None
    delivery_notes: str | None = Field(default=None, max_length=1000)

    @field_validator("delivery_notes")
    @classmethod
    def clean_notes(cls, value: str | None) -> str | None:
        return _text(value)


class DeliveryUpdate(BaseModel):
    vehicle_id: UUID | None = None
    planned_date: date | None = None
    delivery_notes: str | None = Field(default=None, max_length=1000)

    @field_validator("delivery_notes")
    @classmethod
    def clean_notes(cls, value: str | None) -> str | None:
        return _text(value)

    @model_validator(mode="after")
    def require_field(self) -> "DeliveryUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one delivery field must be provided for update.")
        return self


class VehicleCreate(BaseModel):
    vehicle_code: str = Field(min_length=3, max_length=32)
    registration_plate: str = Field(min_length=2, max_length=32)
    vehicle_type: str = Field(min_length=2, max_length=80)
    capacity_notes: str | None = Field(default=None, max_length=255)

    @field_validator("vehicle_code", "registration_plate", "vehicle_type", "capacity_notes")
    @classmethod
    def clean_text(cls, value: str | None) -> str | None:
        return _text(value)


class VehicleUpdate(BaseModel):
    registration_plate: str | None = Field(default=None, min_length=2, max_length=32)
    vehicle_type: str | None = Field(default=None, min_length=2, max_length=80)
    capacity_notes: str | None = Field(default=None, max_length=255)
    status: str | None = None
    maintenance_state: str | None = None

    @field_validator("registration_plate", "vehicle_type", "capacity_notes")
    @classmethod
    def clean_text(cls, value: str | None) -> str | None:
        return _text(value)

    @model_validator(mode="after")
    def require_field(self) -> "VehicleUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one vehicle field must be provided for update.")
        return self


class VehicleRead(BaseModel):
    id: UUID
    tenant_id: UUID
    vehicle_code: str
    registration_plate: str
    vehicle_type: str
    capacity_notes: str | None
    status: str
    maintenance_state: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class VehiclePage(BaseModel):
    items: list[VehicleRead]
    page: int
    page_size: int
    total: int


class DeliveryRead(BaseModel):
    id: UUID
    tenant_id: UUID
    delivery_number: str
    fulfillment_id: UUID
    order_id: UUID
    order_number: str
    pharmacy_id: UUID
    pharmacy_code: str
    pharmacy_name: str
    vehicle_id: UUID | None
    vehicle_code: str | None
    status: str
    planned_date: date | None
    assigned_at: datetime | None
    dispatched_at: datetime | None
    delivered_at: datetime | None
    delivery_notes: str | None
    created_by: UUID
    delivered_by: UUID | None
    created_at: datetime
    updated_at: datetime


class DeliveryPage(BaseModel):
    items: list[DeliveryRead]
    page: int
    page_size: int
    total: int


class ProofLineCount(BaseModel):
    batch_id: UUID
    received_quantity: int = Field(ge=0)


class DeliveryProofCreate(BaseModel):
    """What the driver's device, or the pharmacist's portal, sends back.

    A lot left out of `counted` is treated as received in full: counting
    silence as a total shortage would turn every partly completed form into
    a fictional dispute.
    """

    source: Literal["driver_device", "pharmacy_portal", "order_desk"]
    received_by_name: str = Field(min_length=2, max_length=160)
    received_by_capacity: Literal["pharmacist", "pharmacy_employee", "owner", "other"]
    counted: list[ProofLineCount] = Field(default_factory=list, max_length=200)
    signature_document_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=2000)


class DeliveryProofLineRead(BaseModel):
    product_id: UUID
    batch_id: UUID
    expected_quantity: int
    received_quantity: int
    shortfall: int


class DeliveryProofRead(BaseModel):
    id: UUID
    delivery_id: UUID
    source: str
    received_by_name: str
    received_by_capacity: str
    signature_document_id: UUID | None
    received_at: datetime
    notes: str | None
    accepted_in_full: bool
    shortfall: int
    lines: list[DeliveryProofLineRead]
