from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domains.orders.models import AllocationStatus, OrderStatus, ReservationStatus


def _text(value: str | None, *, max_length: int) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _currency(value: str) -> str:
    value = value.strip().upper()
    if len(value) != 3 or not value.isalpha():
        raise ValueError("Currency must be a three-letter ISO code.")
    return value


class PriceCreate(BaseModel):
    product_id: UUID
    currency_code: str = Field(min_length=3, max_length=3)
    unit_price: Decimal = Field(ge=Decimal("0"), max_digits=18, decimal_places=2)
    effective_from: date = Field(default_factory=date.today)
    effective_to: date | None = None
    active: bool = True

    @field_validator("currency_code", mode="before")
    @classmethod
    def clean_currency(cls, value: str) -> str:
        return _currency(value)

    @model_validator(mode="after")
    def validate_dates(self) -> "PriceCreate":
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("The price effective date range is invalid.")
        return self


class PriceUpdate(BaseModel):
    unit_price: Decimal | None = Field(
        default=None, ge=Decimal("0"), max_digits=18, decimal_places=2
    )
    effective_from: date | None = None
    effective_to: date | None = None
    active: bool | None = None

    @model_validator(mode="after")
    def validate_update(self) -> "PriceUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one price field must be provided for update.")
        if (
            self.effective_from is not None
            and self.effective_to is not None
            and self.effective_to < self.effective_from
        ):
            raise ValueError("The price effective date range is invalid.")
        return self


class PriceRead(BaseModel):
    id: UUID
    tenant_id: UUID
    product_id: UUID
    product_code: str
    product_name: str
    currency_code: str
    unit_price: Decimal
    effective_from: date
    effective_to: date | None
    active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PricePage(BaseModel):
    items: list[PriceRead]
    page: int
    page_size: int
    total: int


class OrderLineCreate(BaseModel):
    product_id: UUID
    quantity: int = Field(gt=0, le=1_000_000)


class OrderCreate(BaseModel):
    pharmacy_id: UUID
    lines: list[OrderLineCreate] = Field(min_length=1, max_length=100)
    customer_reference: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("customer_reference")
    @classmethod
    def clean_reference(cls, value: str | None) -> str | None:
        return _text(value, max_length=120)

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, value: str | None) -> str | None:
        return _text(value, max_length=1000)

    @model_validator(mode="after")
    def validate_unique_products(self) -> "OrderCreate":
        if len({line.product_id for line in self.lines}) != len(self.lines):
            raise ValueError("Each product may appear only once per order.")
        return self


class OrderUpdate(BaseModel):
    lines: list[OrderLineCreate] | None = Field(default=None, min_length=1, max_length=100)
    customer_reference: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("customer_reference")
    @classmethod
    def clean_reference(cls, value: str | None) -> str | None:
        return _text(value, max_length=120)

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, value: str | None) -> str | None:
        return _text(value, max_length=1000)

    @model_validator(mode="after")
    def validate_update(self) -> "OrderUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one order field must be provided for update.")
        if self.lines is not None and len({line.product_id for line in self.lines}) != len(
            self.lines
        ):
            raise ValueError("Each product may appear only once per order.")
        return self


class ReservationRead(BaseModel):
    id: UUID
    batch_id: UUID
    batch_number: str
    location_id: UUID
    location_code: str
    quantity: int
    status: ReservationStatus
    released_at: datetime | None
    consumed_at: datetime | None
    created_at: datetime


class OrderLineRead(BaseModel):
    id: UUID
    product_id: UUID
    product_code: str
    product_name: str
    requested_quantity: int
    unit_price: Decimal
    line_subtotal: Decimal
    available_quantity: int | None = None


class OrderRead(BaseModel):
    id: UUID
    tenant_id: UUID
    pharmacy_id: UUID
    pharmacy_code: str
    pharmacy_name: str
    order_number: str
    status: OrderStatus
    allocation_status: AllocationStatus
    currency_code: str
    subtotal: Decimal
    grand_total: Decimal
    customer_reference: str | None
    notes: str | None
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    submitted_at: datetime | None
    confirmed_at: datetime | None
    cancelled_at: datetime | None
    lines: list[OrderLineRead]
    reservations: list[ReservationRead]


class OrderPage(BaseModel):
    items: list[OrderRead]
    page: int
    page_size: int
    total: int


class CreditPosition(BaseModel):
    """Where a pharmacy stands before a new order: shown, never enforced here."""

    pharmacy_id: UUID
    credit_limit: Decimal | None
    #: Unpaid on issued invoices plus confirmed orders not yet invoiced.
    exposure: Decimal
    on_hold: bool


class AvailabilityRead(BaseModel):
    product_id: UUID
    on_hand: int
    reserved: int
    quarantined: int
    released_usable: int
    available: int
