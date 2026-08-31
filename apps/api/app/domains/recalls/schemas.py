from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.domains.recalls.models import (
    RecallAcknowledgementStatus,
    RecallContactStatus,
    RecallFinancialStatus,
    RecallStatus,
)


class RecallCaseCreate(BaseModel):
    reference: str = Field(min_length=2, max_length=64)
    source_authority: str = Field(min_length=1, max_length=255)
    official_reference: str = Field(min_length=1, max_length=160)
    notice_received_at: datetime
    effective_at: datetime | None = None
    target_action_deadline: datetime | None = None
    reason: str = Field(min_length=1, max_length=4000)
    instructions: str = Field(min_length=1, max_length=4000)


class RecallBatchScopeCreate(BaseModel):
    batch_id: UUID


class RecallAcknowledgeRequest(BaseModel):
    remaining_quantity: int = Field(ge=0)
    notes: str | None = Field(default=None, max_length=1000)
    channel: str = Field(default="manual", pattern="^(portal|phone|manual)$")
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=120)


class RecallReturnCreate(BaseModel):
    recipient_id: UUID
    quantity: int = Field(gt=0, le=1_000_000)
    quarantine_location_id: UUID
    notes: str | None = Field(default=None, max_length=1000)
    idempotency_key: str = Field(min_length=8, max_length=120)


class RecallFinanceLinkCreate(BaseModel):
    recipient_id: UUID | None = None
    credit_note_id: UUID | None = None
    status: RecallFinancialStatus
    amount: Decimal = Field(ge=0)
    currency_code: str = Field(min_length=3, max_length=3)
    external_reference: str | None = Field(default=None, max_length=160)
    notes: str | None = Field(default=None, max_length=1000)
    idempotency_key: str = Field(min_length=8, max_length=120)


class RecallCloseRequest(BaseModel):
    override: bool = False
    reason: str | None = Field(default=None, max_length=1000)


class RecallBatchRead(BaseModel):
    id: UUID
    batch_id: UUID
    product_id: UUID
    product_code: str
    product_name: str
    lot_number: str
    expiry_date: date
    quantity_on_hand_at_activation: int | None
    status: str


class RecallRecipientRead(BaseModel):
    id: UUID
    pharmacy_id: UUID | None
    workspace_id: UUID | None
    customer_name: str
    customer_type: str
    order_id: UUID
    delivery_id: UUID
    batch_id: UUID
    product_name: str
    lot_number: str
    quantity_delivered: int
    reported_remaining: int | None
    quantity_returned: int
    contact_status: RecallContactStatus
    acknowledgement_status: RecallAcknowledgementStatus
    acknowledged_at: datetime | None
    first_notified_at: datetime | None


class RecallReturnRead(BaseModel):
    id: UUID
    recipient_id: UUID
    batch_id: UUID
    quantity: int
    location_id: UUID
    status: str
    received_by: UUID
    received_at: datetime


class RecallFinancialLinkRead(BaseModel):
    id: UUID
    recipient_id: UUID | None
    credit_note_id: UUID | None
    status: RecallFinancialStatus
    amount: Decimal
    currency_code: str
    external_reference: str | None
    linked_by: UUID
    created_at: datetime


class RecallTimelineRead(BaseModel):
    id: UUID
    event_type: str
    actor_user_id: UUID | None
    details: dict
    created_at: datetime


class RecallCaseRead(BaseModel):
    id: UUID
    tenant_id: UUID
    reference: str
    status: RecallStatus
    source_authority: str
    official_reference: str
    notice_received_at: datetime
    effective_at: datetime | None
    target_action_deadline: datetime | None
    reason: str
    instructions: str
    activated_at: datetime | None
    closed_at: datetime | None
    closure_notes: str | None
    financial_status: RecallFinancialStatus
    affected_customers: int
    acknowledged_customers: int
    units_delivered: int
    units_reported_remaining: int
    units_returned: int
    batches: list[RecallBatchRead]
    recipients: list[RecallRecipientRead]
    returns: list[RecallReturnRead]
    financial_links: list[RecallFinancialLinkRead]
    timeline: list[RecallTimelineRead]


class RecallCasePage(BaseModel):
    items: list[RecallCaseRead]
    page: int
    page_size: int
    total: int


class BatchTraceRead(BaseModel):
    batch_id: UUID
    product_id: UUID
    product_code: str
    product_name: str
    lot_number: str
    expiry_date: date
    current_physical_quantity: int
    current_quarantine_quantity: int
    supplier_receipts: list[dict]
    allocated_orders: list[dict]
    deliveries: list[dict]
    customers: list[dict]
    returns: list[dict]
