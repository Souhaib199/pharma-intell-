from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.domains.returns.models import ReturnCategory, ReturnQualityStatus, ReturnStatus


class ReturnLineRequest(BaseModel):
    order_line_id: UUID
    quantity: int = Field(gt=0, le=1_000_000)
    inventory_location_id: UUID | None = None
    inventory_batch_id: UUID | None = None


class ReturnCreate(BaseModel):
    order_id: UUID
    category: ReturnCategory = ReturnCategory.MEDICINE
    reason: str = Field(min_length=3, max_length=500)
    lines: list[ReturnLineRequest] = Field(min_length=1, max_length=100)
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=120)


class ReturnReceiptCreate(BaseModel):
    return_line_id: UUID
    batch_id: UUID
    location_id: UUID
    quantity: int = Field(gt=0, le=1_000_000)
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=120)


class InstitutionalReturnReceiptCreate(BaseModel):
    return_line_id: UUID
    distributor_batch_id: UUID
    quarantine_location_id: UUID
    quantity: int = Field(gt=0, le=1_000_000)
    idempotency_key: str = Field(min_length=8, max_length=120)


class ReturnRejectRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class ReturnLineRead(BaseModel):
    id: UUID
    order_line_id: UUID
    product_id: UUID
    quantity: int
    source_inventory_location_id: UUID | None = None
    source_inventory_batch_id: UUID | None = None


class ReturnReceiptRead(BaseModel):
    id: UUID
    return_line_id: UUID
    product_id: UUID
    batch_id: UUID
    location_id: UUID
    quantity: int
    quality_status: ReturnQualityStatus
    sellable_quantity: int
    restocked_at: datetime | None
    idempotency_key: str | None = None


class ReturnRead(BaseModel):
    id: UUID
    pharmacy_id: UUID | None
    customer_workspace_id: UUID | None = None
    order_id: UUID
    category: ReturnCategory
    status: ReturnStatus
    reason: str
    rejected_reason: str | None
    created_at: datetime
    updated_at: datetime
    lines: list[ReturnLineRead]
    receipts: list[ReturnReceiptRead]


class ReturnPage(BaseModel):
    items: list[ReturnRead]
    page: int
    page_size: int
    total: int
