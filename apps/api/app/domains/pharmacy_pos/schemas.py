from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class POSSearchRead(BaseModel):
    id: UUID
    name: str
    barcode_gtin: str | None
    dosage_form: str | None
    pack_size: str | None
    stock_unit: str
    retail_price: Decimal
    available_quantity: int
    near_expiry: bool


class RetailSaleLineCreate(BaseModel):
    product_id: UUID
    quantity: int = Field(gt=0, le=1_000_000)
    discount: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=2)


class RetailSaleCreate(BaseModel):
    lines: list[RetailSaleLineCreate] = Field(min_length=1, max_length=100)
    payment_method: str = Field(default="cash", pattern=r"^(cash|card|other)$")


class RetailSaleLineRead(BaseModel):
    id: UUID
    product_id: UUID
    product_name: str
    barcode: str | None
    quantity: int
    unit_price: Decimal
    discount: Decimal
    line_total: Decimal
    cost_available: bool


class RetailSaleRead(BaseModel):
    id: UUID
    sale_number: str
    source: str
    status: str
    subtotal: Decimal
    discount_total: Decimal
    total: Decimal
    payment_status: str
    created_at: datetime
    completed_at: datetime | None
    voided_at: datetime | None
    void_reason: str | None
    lines: list[RetailSaleLineRead] = Field(default_factory=list)
    payment: dict | None


class RetailSaleSummaryRead(BaseModel):
    business_date: date
    sales_count: int
    gross_sales: Decimal
    discounts: Decimal
    voids: Decimal
    cash_expected: Decimal
    card_recorded: Decimal


class RetailClosingCreate(BaseModel):
    business_date: date
    actual_cash: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)


class RetailClosingRead(RetailSaleSummaryRead):
    id: UUID
    actual_cash: Decimal | None
    variance: Decimal | None
    closed_at: datetime


class RetailPriceUpdate(BaseModel):
    retail_price: Decimal = Field(ge=0, max_digits=18, decimal_places=2)


class RetailReturnLineCreate(BaseModel):
    sale_line_id: UUID
    quantity: int = Field(gt=0, le=1_000_000)


class RetailReturnCreate(BaseModel):
    sale_id: UUID
    reason: str = Field(min_length=3, max_length=500)
    lines: list[RetailReturnLineCreate] = Field(min_length=1, max_length=100)
    refund_method: str | None = Field(default=None, pattern=r"^(cash|card_external|other)$")
    idempotency_key: str = Field(min_length=1, max_length=180)


class RetailReturnRestockCreate(BaseModel):
    return_line_id: UUID
    batch_id: UUID
    quantity: int = Field(gt=0, le=1_000_000)
    condition: str = Field(min_length=2, max_length=120)
    idempotency_key: str = Field(min_length=1, max_length=180)


class RetailReturnLineRead(BaseModel):
    id: UUID
    sale_line_id: UUID
    product_id: UUID
    product_name: str
    quantity: int
    refund_amount: Decimal
    cost_complete: bool


class RetailReturnRestockRead(BaseModel):
    id: UUID
    return_line_id: UUID
    batch_id: UUID
    quantity: int
    condition: str
    created_at: datetime


class RetailReturnRead(BaseModel):
    id: UUID
    pharmacy_id: UUID
    sale_id: UUID
    status: str
    reason: str
    refund_method: str | None
    refund_status: str
    created_at: datetime
    updated_at: datetime
    lines: list[RetailReturnLineRead]
    restocks: list[RetailReturnRestockRead]


class RetailReturnPage(BaseModel):
    items: list[RetailReturnRead]
    page: int
    page_size: int
    total: int
