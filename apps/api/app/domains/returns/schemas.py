from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.domains.returns.models import ReturnCategory, ReturnQualityStatus, ReturnStatus


class ReturnLineRequest(BaseModel):
    order_line_id: UUID
    quantity: int = Field(gt=0, le=1_000_000)


class ReturnCreate(BaseModel):
    order_id: UUID
    category: ReturnCategory = ReturnCategory.MEDICINE
    reason: str = Field(min_length=3, max_length=500)
    lines: list[ReturnLineRequest] = Field(min_length=1, max_length=100)


class ReturnReceiptCreate(BaseModel):
    return_line_id: UUID
    batch_id: UUID
    location_id: UUID
    quantity: int = Field(gt=0, le=1_000_000)


class ReturnRejectRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class ReturnLineRead(BaseModel):
    id: UUID
    order_line_id: UUID
    product_id: UUID
    quantity: int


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


class ReturnRead(BaseModel):
    id: UUID
    pharmacy_id: UUID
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
