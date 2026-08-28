from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class InstitutionalLoginRequest(BaseModel):
    email: str
    password: str


class InstitutionalWorkspaceRead(BaseModel):
    id: UUID
    workspace_type: str
    display_name: str
    role: str
    capabilities: list[str]


class InstitutionalMeRead(BaseModel):
    portal_user_id: UUID
    email: str
    workspace: InstitutionalWorkspaceRead


class DepartmentCreate(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=160)
    department_type: str = "clinical"


class DepartmentRead(DepartmentCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    active: bool


class DepartmentMemberCreate(BaseModel):
    portal_user_id: UUID


class CareAssignmentCreate(BaseModel):
    patient_id: UUID
    department_id: UUID
    portal_user_id: UUID


class EpisodeCreate(BaseModel):
    patient_id: UUID
    department_id: UUID
    episode_type: str = "outpatient"
    attending_portal_user_id: UUID | None = None
    started_at: datetime
    reason: str | None = Field(default=None, max_length=500)


class EpisodeRead(EpisodeCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    status: str
    ended_at: datetime | None
    created_at: datetime
    updated_at: datetime


class InstitutionalPatientRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    patient_reference: str
    first_name: str
    last_name: str
    status: str


class ReferralCreate(BaseModel):
    patient_id: UUID
    source_department_id: UUID
    target_workspace_id: UUID | None = None
    target_department_id: UUID | None = None
    reason: str = Field(min_length=1, max_length=500)
    priority: str = "routine"
    safe_summary: str | None = Field(default=None, max_length=2000)


class ReferralRead(ReferralCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    referring_portal_user_id: UUID
    status: str
    created_at: datetime


class InventoryItemCreate(BaseModel):
    code: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=255)
    category: str = Field(min_length=1, max_length=64)
    reorder_level: Decimal = Field(default=Decimal("0"), ge=0)
    product_id: UUID | None = None


class InventoryItemRead(InventoryItemCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    active: bool


class InventoryLocationCreate(BaseModel):
    code: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=160)
    department_id: UUID | None = None


class InventoryLocationRead(InventoryLocationCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    active: bool


class InventoryReceiptCreate(BaseModel):
    item_id: UUID
    location_id: UUID
    lot_number: str = Field(min_length=1, max_length=120)
    quantity: Decimal = Field(gt=0)
    expiry_date: date | None = None
    received_date: date
    source_reference: str | None = Field(default=None, max_length=160)


class InventoryTransferCreate(BaseModel):
    item_id: UUID
    batch_id: UUID
    from_location_id: UUID
    to_location_id: UUID
    quantity: Decimal = Field(gt=0)
    reference: str | None = Field(default=None, max_length=160)


class InventoryOutputCreate(BaseModel):
    item_id: UUID
    batch_id: UUID
    location_id: UUID
    quantity: Decimal = Field(gt=0)
    reference: str | None = Field(default=None, max_length=160)


class InventoryMovementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    item_id: UUID
    batch_id: UUID
    movement_type: str
    quantity: Decimal
    from_location_id: UUID | None
    to_location_id: UUID | None
    reference: str | None
    created_at: datetime


class ProcurementLineCreate(BaseModel):
    item_id: UUID | None = None
    item_name_snapshot: str = Field(min_length=1, max_length=255)
    quantity: Decimal = Field(gt=0)
    reason: str | None = Field(default=None, max_length=500)


class ProcurementRequestCreate(BaseModel):
    department_id: UUID
    priority: str = "normal"
    needed_by: date | None = None
    notes: str | None = None
    lines: list[ProcurementLineCreate] = Field(min_length=1, max_length=100)


class ProcurementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    department_id: UUID
    requested_by_portal_user_id: UUID
    status: str
    priority: str
    needed_by: date | None
    notes: str | None
    created_at: datetime


class ProcurementDecision(BaseModel):
    status: str = Field(pattern="^(approved|rejected)$")
    notes: str | None = None


class InstitutionalAssetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    equipment_id: UUID
    inquiry_id: UUID
    department_id: UUID | None
    location_label: str | None
    status: str
    maintenance_status: str
    next_maintenance_due: date | None
    last_maintenance_completed: datetime | None
