from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class PaymentTermsUpdate(BaseModel):
    payment_term_days: int | None = Field(default=None, ge=0, le=365)
    grace_period_days: int | None = Field(default=None, ge=0, le=365)
    payment_terms_enabled: bool | None = None
    #: Customer terms only. Sending null clears the limit; leaving the field
    #: out leaves it as it was.
    credit_limit: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)


class ContactAttemptCreate(BaseModel):
    pharmacy_id: UUID
    invoice_id: UUID | None = None
    channel: str = Field(min_length=1, max_length=16)
    outcome: str = Field(min_length=1, max_length=120)
    notes: str | None = Field(default=None, max_length=1000)
    promised_payment_date: date | None = None


class GraceCreate(BaseModel):
    invoice_id: UUID
    contact_attempt_id: UUID
    grace_days: int | None = Field(default=None, ge=0, le=365)
    reason: str = Field(min_length=1, max_length=500)


class HoldCreate(BaseModel):
    pharmacy_id: UUID
    reason: str = Field(min_length=1, max_length=32)
    notes: str | None = Field(default=None, max_length=1000)


class HoldRelease(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class OrderOverrideCreate(BaseModel):
    reason: str = Field(min_length=1, max_length=500)
    idempotency_key: str = Field(min_length=1, max_length=128)


class TermsRead(BaseModel):
    payment_term_days: int
    grace_period_days: int
    payment_terms_enabled: bool
    source: str
    credit_limit: Decimal | None = None


class ReceivableRead(BaseModel):
    invoice_id: UUID
    invoice_number: str
    pharmacy_id: UUID
    pharmacy_name: str
    currency_code: str
    grand_total: Decimal
    amount_paid: Decimal
    outstanding: Decimal
    due_date: date
    status: str
    days_overdue: int
    aging_bucket: str
    state: str
    active_grace_until: date | None = None
    hold_active: bool = False
    hold_eligible_for_review: bool = False


class ReceivablePage(BaseModel):
    items: list[ReceivableRead]
    page: int
    page_size: int
    total: int


class CreditControlSummary(BaseModel):
    currency_code: str
    outstanding: Decimal
    overdue: Decimal
    grace_amount: Decimal
    customers_on_hold: int
    open_invoice_count: int


class ContactAttemptRead(BaseModel):
    id: UUID
    pharmacy_id: UUID
    invoice_id: UUID | None
    channel: str
    outcome: str
    notes: str | None
    promised_payment_date: date | None
    created_at: datetime


class GraceRead(BaseModel):
    id: UUID
    invoice_id: UUID
    grace_days_snapshot: int
    grace_until: date
    reason: str
    is_extension: bool
    granted_at: datetime


class HoldRead(BaseModel):
    id: UUID
    pharmacy_id: UUID
    status: str
    reason: str
    notes: str | None
    effective_at: datetime
    released_at: datetime | None


class CustomerCreditRead(BaseModel):
    pharmacy_id: UUID
    terms: TermsRead
    outstanding: Decimal
    overdue: Decimal
    hold: HoldRead | None
    contacts: list[ContactAttemptRead]
    grace_periods: list[GraceRead]
