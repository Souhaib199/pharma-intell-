from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domains.supplier_quality.models import (
    ClaimResolution,
    RejectionReason,
    SupplierClaimStatus,
    SupplierReturnStatus,
)


class DispositionCreate(BaseModel):
    receipt_line_id: UUID
    inspection_id: UUID | None = None
    accepted_quantity: int = Field(ge=0, le=1_000_000_000)
    rejected_quantity: int = Field(ge=0, le=1_000_000_000)
    rejection_reason: RejectionReason | None = None
    rejection_notes: str | None = Field(default=None, max_length=2000)
    evidence_reference: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_rejection(self):
        if self.rejected_quantity and self.rejection_reason is None:
            raise ValueError(
                "A rejection reason is required when rejected quantity is greater than zero."
            )
        if self.rejection_reason == RejectionReason.OTHER and not self.rejection_notes:
            raise ValueError("Notes are required when the rejection reason is other.")
        if self.rejection_notes:
            self.rejection_notes = self.rejection_notes.strip()
        return self


class ReturnLineCreate(BaseModel):
    disposition_id: UUID


class ReturnCreate(BaseModel):
    disposition_ids: list[UUID] = Field(min_length=1, max_length=100)
    notes: str | None = Field(default=None, max_length=2000)
    idempotency_key: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def validate_unique_dispositions(self):
        if len(self.disposition_ids) != len(set(self.disposition_ids)):
            raise ValueError("Disposition IDs must be unique.")
        return self


class ReturnDispatchLine(BaseModel):
    return_line_id: UUID
    quantity: int = Field(gt=0, le=1_000_000_000)


class ReturnDispatch(BaseModel):
    shipment_reference: str = Field(min_length=2, max_length=80)
    idempotency_key: str = Field(min_length=8, max_length=128)
    lines: list[ReturnDispatchLine] = Field(min_length=1, max_length=100)


class ClaimCreate(BaseModel):
    return_id: UUID
    notes: str | None = Field(default=None, max_length=2000)


class ClaimResolve(BaseModel):
    resolution_type: ClaimResolution
    resolution_reference: str | None = Field(default=None, max_length=160)
    resolution_notes: str | None = Field(default=None, max_length=2000)
    replacement_expected_quantity: int = Field(default=0, ge=0, le=1_000_000_000)
    idempotency_key: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def validate_resolution(self):
        if (
            self.resolution_type
            in {ClaimResolution.CREDIT_NOTE, ClaimResolution.REFUND_EXTERNAL, ClaimResolution.OTHER}
            and not self.resolution_reference
            and not self.resolution_notes
        ):
            raise ValueError("A reference or notes are required for this resolution.")
        if (
            self.resolution_type
            in {ClaimResolution.REPLACEMENT, ClaimResolution.PARTIAL_REPLACEMENT}
            and self.replacement_expected_quantity < 1
        ):
            raise ValueError("A replacement quantity is required for a replacement resolution.")
        return self


class ReplacementReceiptLink(BaseModel):
    receipt_id: UUID
    quantity: int = Field(gt=0, le=1_000_000_000)
    idempotency_key: str = Field(min_length=8, max_length=128)


class DispositionRead(BaseModel):
    id: UUID
    receipt_line_id: UUID
    inspection_id: UUID | None
    product_id: UUID
    batch_id: UUID
    warehouse_id: UUID
    location_id: UUID
    received_quantity: int
    accepted_quantity: int
    rejected_quantity: int
    status: str
    rejection_reason: RejectionReason | None
    rejection_notes: str | None
    evidence_reference: str | None
    original_acquisition_unit_cost: Decimal | None
    currency_code: str | None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ReturnLineRead(BaseModel):
    id: UUID
    disposition_id: UUID
    receipt_line_id: UUID
    product_id: UUID
    batch_id: UUID
    warehouse_id: UUID
    location_id: UUID
    rejected_quantity: int
    returned_quantity: int
    rejection_reason: RejectionReason
    original_acquisition_unit_cost: Decimal | None
    currency_code: str | None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ShipmentLineRead(BaseModel):
    return_line_id: UUID
    quantity: int
    model_config = ConfigDict(from_attributes=True)


class ShipmentRead(BaseModel):
    id: UUID
    shipment_reference: str
    status: str
    dispatched_at: datetime
    supplier_received_at: datetime | None
    lines: list[ShipmentLineRead]
    model_config = ConfigDict(from_attributes=True)


class SupplierReturnRead(BaseModel):
    id: UUID
    tenant_id: UUID
    reference: str
    status: SupplierReturnStatus
    supplier_id: UUID
    purchase_order_id: UUID
    receipt_id: UUID
    notes: str | None
    created_by: UUID
    approved_by: UUID | None
    created_at: datetime
    approved_at: datetime | None
    dispatched_at: datetime | None
    supplier_received_at: datetime | None
    closed_at: datetime | None
    lines: list[ReturnLineRead]
    shipments: list[ShipmentRead]
    model_config = ConfigDict(from_attributes=True)


class SupplierClaimRead(BaseModel):
    id: UUID
    tenant_id: UUID
    return_id: UUID
    reference: str
    status: SupplierClaimStatus
    claimed_quantity: int
    claim_value: Decimal | None
    currency_code: str | None
    resolution_type: ClaimResolution | None
    resolution_reference: str | None
    resolution_notes: str | None
    replacement_expected_quantity: int
    replacement_received_quantity: int
    replacement_receipt_id: UUID | None
    created_at: datetime
    submitted_at: datetime | None
    resolved_at: datetime | None
    model_config = ConfigDict(from_attributes=True)


class ReturnPage(BaseModel):
    items: list[SupplierReturnRead]
    page: int
    page_size: int
    total: int


class ClaimPage(BaseModel):
    items: list[SupplierClaimRead]
    page: int
    page_size: int
    total: int
