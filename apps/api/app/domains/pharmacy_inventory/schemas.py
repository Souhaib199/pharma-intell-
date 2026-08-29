from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PharmacyProductCreate(BaseModel):
    catalog_product_id: UUID | None = None
    name: str = Field(min_length=1, max_length=255)
    barcode_gtin: str | None = Field(default=None, min_length=8, max_length=14, pattern=r"^[0-9]+$")
    manufacturer: str | None = Field(default=None, max_length=255)
    dosage_form: str | None = Field(default=None, max_length=80)
    pack_size: str | None = Field(default=None, max_length=120)
    stock_unit: str = Field(default="unit", min_length=1, max_length=32)
    retail_price: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)


class PharmacyProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    barcode_gtin: str | None
    manufacturer: str | None
    dosage_form: str | None
    pack_size: str | None
    stock_unit: str
    active: bool
    retail_price: Decimal | None = None
    total_quantity: int = 0
    usable_quantity: int = 0
    low_stock: bool = False
    reorder_point: int | None = None
    target_stock: int | None = None


class PharmacyInventorySummary(BaseModel):
    products: int
    units: int
    low_stock: int
    out_of_stock: int
    expiring: int
    expired: int


class PharmacyBatchRead(BaseModel):
    id: UUID
    product_id: UUID
    lot_number: str
    expiry_date: date
    received_date: date
    quantity: int
    usable_quantity: int
    disposed_quantity: int
    expired: bool
    days_to_expiry: int


class PharmacyProductDetail(PharmacyProductRead):
    batches: list[PharmacyBatchRead]


class PharmacyStockInputCreate(BaseModel):
    product_id: UUID
    lot_number: str = Field(min_length=1, max_length=120)
    expiry_date: date
    quantity: int = Field(gt=0, le=1_000_000)
    source_type: str = Field(default="manual", min_length=1, max_length=32)
    purchase_reference: str | None = Field(default=None, max_length=120)
    unit_cost: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=4)
    idempotency_key: str | None = Field(default=None, max_length=180)


class PharmacyStockOutputCreate(BaseModel):
    product_id: UUID
    batch_id: UUID | None = None
    quantity: int = Field(gt=0, le=1_000_000)
    output_type: str = Field(min_length=1, max_length=32)
    reason: str | None = Field(default=None, max_length=500)
    reference: str | None = Field(default=None, max_length=180)


class PharmacyStockAdjustmentCreate(BaseModel):
    product_id: UUID
    batch_id: UUID | None = None
    direction: str = Field(pattern=r"^(in|out)$")
    quantity: int = Field(gt=0, le=1_000_000)
    reason: str = Field(min_length=1, max_length=500)
    lot_number: str | None = Field(default=None, max_length=120)
    expiry_date: date | None = None


class PharmacyReorderPolicyUpsert(BaseModel):
    product_id: UUID
    reorder_point: int = Field(ge=0, le=1_000_000)
    target_stock: int = Field(ge=0, le=1_000_000)
    enabled: bool = True


class PharmacyReorderPolicyRead(PharmacyReorderPolicyUpsert):
    id: UUID


class PharmacyInventorySettingsRead(BaseModel):
    expiry_warning_days: int
    market_visibility: str


class PharmacyInventorySettingsUpdate(BaseModel):
    expiry_warning_days: int = Field(ge=1, le=365)
    market_visibility: str = Field(
        default="private", pattern="^(private|market_availability_only)$"
    )


class PharmacyMovementRead(BaseModel):
    id: UUID
    product_id: UUID
    product_name: str
    batch_id: UUID
    lot_number: str
    quantity: int
    direction: str
    movement_type: str
    reference: str | None
    reason: str | None
    occurred_at: datetime


class PharmacyMovementPage(BaseModel):
    items: list[PharmacyMovementRead]
    page: int
    page_size: int
    total: int


class PharmacyDeliveryImportRead(BaseModel):
    receipt_id: UUID
    fulfillment_id: UUID
    imported_lines: int
    duplicate: bool = False
