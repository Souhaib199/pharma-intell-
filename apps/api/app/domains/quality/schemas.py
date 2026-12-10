from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domains.inventory.models import BatchQualityStatus
from app.domains.quality.models import InspectionStatus


class InspectionCreate(BaseModel):
    test_type: str = Field(min_length=1, max_length=80)
    laboratory_reference: str | None = Field(default=None, max_length=120)
    test_date: date
    result_summary: str | None = Field(default=None, max_length=1000)

    @field_validator("test_type", "laboratory_reference", "result_summary")
    @classmethod
    def clean_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class InspectionComplete(BaseModel):
    status: InspectionStatus
    result_summary: str | None = Field(default=None, max_length=1000)

    @field_validator("result_summary")
    @classmethod
    def clean_summary(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def require_summary_for_failure(self):
        if self.status == InspectionStatus.FAILED and not self.result_summary:
            raise ValueError("A failed inspection requires a result summary.")
        return self


class InspectionRead(BaseModel):
    id: UUID
    tenant_id: UUID
    batch_id: UUID
    product_id: UUID
    test_type: str
    status: InspectionStatus
    laboratory_reference: str | None
    test_date: date
    result_summary: str | None
    created_by: UUID
    reviewed_by: UUID | None
    created_at: datetime
    reviewed_at: datetime | None
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CertificateRead(BaseModel):
    id: UUID
    tenant_id: UUID
    batch_id: UUID
    product_id: UUID
    inspection_id: UUID | None
    certificate_type: str
    certificate_number: str | None
    issuing_entity: str
    issue_date: date
    expiry_date: date | None
    original_filename: str
    content_type: str | None
    size_bytes: int | None
    has_document: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class QualityBatchRead(BaseModel):
    id: UUID
    tenant_id: UUID
    product_id: UUID
    product_code: str
    product_name: str
    batch_number: str
    expiry_date: date
    quantity: int
    quality_status: BatchQualityStatus
    inspection_status: str
    inspection_count: int
    certificate_count: int
    supplier_name: str | None
    created_at: datetime
    updated_at: datetime


class QualityBatchPage(BaseModel):
    items: list[QualityBatchRead]
    page: int
    page_size: int
    total: int


class BatchPlacement(BaseModel):
    """One place this lot stands, and what release would do to it there."""

    location_id: UUID
    location_code: str
    location_name: str
    quantity: int
    available_quantity: int
    sellable_after_release: bool
    #: GateFailure values. Empty when releasing would make this stock sellable.
    failures: list[str]


class QualityBatchDetail(QualityBatchRead):
    #: What the product needs: ambient, refrigerated, frozen, controlled.
    storage_class: str
    inspections: list[InspectionRead]
    certificates: list[CertificateRead]
    #: Empty when nothing has been booked in against the lot yet.
    placements: list[BatchPlacement]
    #: What the signature actually frees, and what it leaves held.
    units_sellable_after_release: int
    units_held_after_release: int


class QualitySummary(BaseModel):
    quarantined: int
    under_review: int
    released: int
    rejected: int
    storage_configured: bool
