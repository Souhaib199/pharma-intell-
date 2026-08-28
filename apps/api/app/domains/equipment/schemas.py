from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EquipmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    manufacturer: str | None
    model: str | None
    category: str
    description: str | None
    technical_summary: str | None
    installation_requirements: str | None
    service_available: bool
    warranty_information: str | None
    training_available: bool
    maintenance_available: bool
    availability_status: str
    commercial_mode: str


class EquipmentPage(BaseModel):
    items: list[EquipmentRead]
    page: int
    page_size: int
    total: int


class EquipmentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    manufacturer: str | None = Field(default=None, max_length=255)
    model: str | None = Field(default=None, max_length=160)
    category: str = Field(min_length=2, max_length=64)
    description: str | None = Field(default=None, max_length=20_000)
    technical_summary: str | None = Field(default=None, max_length=20_000)
    installation_requirements: str | None = Field(default=None, max_length=20_000)
    service_available: bool = False
    warranty_information: str | None = Field(default=None, max_length=20_000)
    training_available: bool = False
    maintenance_available: bool = False
    availability_status: str = Field(default="available", max_length=32)
    commercial_mode: str = Field(
        default="quote_required", pattern="^(direct_order|quote_required)$"
    )


class EquipmentInquiryCreate(BaseModel):
    quantity: int = Field(default=1, ge=1, le=1000)
    delivery_address: str | None = Field(default=None, max_length=500)
    planned_delivery_date: date | None = None
    notes: str | None = Field(default=None, max_length=10_000)


class EquipmentInquiryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    equipment_id: UUID
    quantity: int
    delivery_address: str | None
    planned_delivery_date: date | None
    notes: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class EquipmentQuotationCreate(BaseModel):
    quantity: int = Field(default=1, ge=1, le=1000)
    currency_code: str = Field(default="DZD", min_length=3, max_length=3)
    equipment_price: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    transport_price: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=2)
    installation_price: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=2)
    training_price: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=2)
    maintenance_price: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=2)
    valid_until: date | None = None
    notes: str | None = Field(default=None, max_length=10_000)


class EquipmentQuotationRead(EquipmentQuotationCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    inquiry_id: UUID
    status: str
    total: Decimal
    created_at: datetime
    updated_at: datetime


class EquipmentMilestoneRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    inquiry_id: UUID
    milestone_type: str
    status: str
    planned_date: date | None
    completed_date: date | None
    customer_safe_notes: str | None


class EquipmentAssetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    workspace_id: UUID
    equipment_id: UUID
    inquiry_id: UUID
    serial_number: str | None
    installation_date: date | None
    warranty_start: date | None
    warranty_end: date | None
    status: str


class EquipmentRequestDetailRead(EquipmentInquiryRead):
    quotations: list[EquipmentQuotationRead] = Field(default_factory=list)
    milestones: list[EquipmentMilestoneRead] = Field(default_factory=list)
    assets: list[EquipmentAssetRead] = Field(default_factory=list)


class EquipmentMilestoneCreate(BaseModel):
    milestone_type: str = Field(pattern="^(delivery|installation|commissioning|training)$")
    planned_date: date | None = None
    customer_safe_notes: str | None = Field(default=None, max_length=10_000)


class EquipmentAssetCreate(BaseModel):
    inquiry_id: UUID
    serial_number: str | None = Field(default=None, max_length=160)
    installation_date: date | None = None
    warranty_start: date | None = None
    warranty_end: date | None = None
    status: str = Field(default="installed", max_length=32)


class SupportTicketCreate(BaseModel):
    subject: str = Field(min_length=2, max_length=255)
    asset_id: UUID | None = None
    category: str = Field(min_length=2, max_length=64)
    description: str = Field(min_length=2, max_length=20_000)
    priority: str = Field(default="normal", pattern="^(normal|high|urgent)$")


class SupportTicketRead(SupportTicketCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    status: str
    created_at: datetime
    updated_at: datetime
