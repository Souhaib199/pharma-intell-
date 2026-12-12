from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Self
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


class PurchaseOrderStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    PARTIALLY_RECEIVED = "partially_received"
    RECEIVED = "received"
    CANCELLED = "cancelled"


def clean_optional_text(value: str | None, max_length: int) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if len(value) > max_length:
        raise ValueError(f"Value must be at most {max_length} characters.")
    return value


class PurchaseOrderLineCreate(BaseModel):
    product_id: UUID
    quantity: int = Field(gt=0, le=1_000_000_000)
    unit_cost: Decimal = Field(gt=0, max_digits=18, decimal_places=2)


class PurchaseOrderCreate(BaseModel):
    supplier_id: UUID
    expected_delivery_date: date | None = None
    supplier_reference: str | None = Field(default=None, max_length=120)
    internal_note: str | None = Field(default=None, max_length=1000)
    lines: list[PurchaseOrderLineCreate] = Field(min_length=1, max_length=100)

    @field_validator("supplier_reference")
    @classmethod
    def clean_reference(cls, value: str | None) -> str | None:
        return clean_optional_text(value, 120)

    @field_validator("internal_note")
    @classmethod
    def clean_note(cls, value: str | None) -> str | None:
        return clean_optional_text(value, 1000)

    @model_validator(mode="after")
    def unique_products(self) -> Self:
        product_ids = [line.product_id for line in self.lines]
        if len(product_ids) != len(set(product_ids)):
            raise ValueError("Each product may appear only once on a purchase order.")
        return self


class PurchaseOrderUpdate(BaseModel):
    expected_delivery_date: date | None = None
    supplier_reference: str | None = Field(default=None, max_length=120)
    internal_note: str | None = Field(default=None, max_length=1000)
    lines: list[PurchaseOrderLineCreate] | None = Field(default=None, min_length=1, max_length=100)

    @field_validator("supplier_reference")
    @classmethod
    def clean_reference(cls, value: str | None) -> str | None:
        return clean_optional_text(value, 120)

    @field_validator("internal_note")
    @classmethod
    def clean_note(cls, value: str | None) -> str | None:
        return clean_optional_text(value, 1000)

    @model_validator(mode="after")
    def require_change(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("At least one purchase order field must be provided for update.")
        if self.lines is not None:
            product_ids = [line.product_id for line in self.lines]
            if len(product_ids) != len(set(product_ids)):
                raise ValueError("Each product may appear only once on a purchase order.")
        return self


class PurchaseOrderLineRead(BaseModel):
    id: UUID
    product_id: UUID
    product_code: str
    product_name: str
    ordered_quantity: int
    received_quantity: int
    remaining_quantity: int
    unit_cost: Decimal
    line_subtotal: Decimal
    created_at: datetime


class PurchaseReceiptLineRead(BaseModel):
    id: UUID
    purchase_order_line_id: UUID
    product_id: UUID
    batch_id: UUID
    quantity: int
    created_at: datetime


class PurchaseReceiptRead(BaseModel):
    id: UUID
    receipt_number: str
    purchase_order_id: UUID
    supplier_id: UUID
    warehouse_id: UUID
    location_id: UUID
    received_date: date
    supplier_document_reference: str | None
    idempotency_key: str
    received_by: UUID
    created_at: datetime
    lines: list[PurchaseReceiptLineRead]


class PurchaseOrderRead(BaseModel):
    id: UUID
    tenant_id: UUID
    po_number: str
    supplier_id: UUID
    supplier_code: str
    supplier_name: str
    status: PurchaseOrderStatus
    currency_code: str
    subtotal: Decimal
    expected_delivery_date: date | None
    supplier_reference: str | None
    internal_note: str | None
    created_by: UUID
    approved_by: UUID | None
    submitted_at: datetime | None
    approved_at: datetime | None
    cancelled_at: datetime | None
    created_at: datetime
    updated_at: datetime
    lines: list[PurchaseOrderLineRead]
    receipts: list[PurchaseReceiptRead]


class PurchaseOrderPage(BaseModel):
    items: list[PurchaseOrderRead]
    page: int
    page_size: int
    total: int


class PurchaseReceiptCreate(BaseModel):
    purchase_order_line_id: UUID
    warehouse_id: UUID
    location_id: UUID
    quantity: int = Field(gt=0, le=1_000_000_000)
    batch_id: UUID | None = None
    batch_number: str | None = Field(default=None, min_length=1, max_length=120)
    manufacture_date: date | None = None
    expiry_date: date | None = None
    received_date: date | None = None
    supplier_document_reference: str | None = Field(default=None, max_length=120)
    idempotency_key: str = Field(min_length=8, max_length=128)

    @field_validator("batch_number", "supplier_document_reference", "idempotency_key")
    @classmethod
    def clean_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Value must not be blank.")
        return normalized

    @model_validator(mode="after")
    def validate_batch(self) -> Self:
        if self.batch_id is None and (not self.batch_number or self.expiry_date is None):
            raise ValueError("Provide an existing batch or a batch number and expiry date.")
        if self.batch_id is not None and any(
            value is not None
            for value in (self.batch_number, self.manufacture_date, self.expiry_date)
        ):
            raise ValueError("Use either an existing batch or new batch details, not both.")
        if self.manufacture_date and self.expiry_date and self.manufacture_date > self.expiry_date:
            raise ValueError("Manufacture date cannot be after expiry date.")
        return self


class PurchaseDeliveryLineCreate(BaseModel):
    purchase_order_line_id: UUID
    quantity: int = Field(gt=0, le=1_000_000_000)
    batch_number: str = Field(min_length=1, max_length=120)
    manufacture_date: date | None = None
    expiry_date: date

    @field_validator("batch_number")
    @classmethod
    def clean_batch(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Value must not be blank.")
        return normalized

    @model_validator(mode="after")
    def validate_dates(self) -> Self:
        if self.manufacture_date and self.manufacture_date > self.expiry_date:
            raise ValueError("Manufacture date cannot be after expiry date.")
        return self


class PurchaseDeliveryCreate(BaseModel):
    """One supplier delivery against one order: several lines, saved together.

    A delivery note covers several products. Saving them one call at a time
    would leave half a delivery in stock when the third line is refused, so
    the whole note is one receipt and one transaction.
    """

    warehouse_id: UUID
    location_id: UUID
    received_date: date | None = None
    supplier_document_reference: str | None = Field(default=None, max_length=120)
    idempotency_key: str = Field(min_length=8, max_length=128)
    lines: list[PurchaseDeliveryLineCreate] = Field(min_length=1, max_length=100)

    @field_validator("supplier_document_reference", "idempotency_key")
    @classmethod
    def clean_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Value must not be blank.")
        return normalized

    @model_validator(mode="after")
    def one_entry_per_line(self) -> Self:
        ids = [line.purchase_order_line_id for line in self.lines]
        if len(ids) != len(set(ids)):
            raise ValueError("Each order line can appear only once in a delivery.")
        return self


class PurchaseReceiptPage(BaseModel):
    items: list[PurchaseReceiptRead]
    page: int
    page_size: int
    total: int
