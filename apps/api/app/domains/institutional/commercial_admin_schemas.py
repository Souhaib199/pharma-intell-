"""Internal distributor contracts for institutional commercial administration."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CommercialAdminAccountUpdate(BaseModel):
    account_code: str = Field(min_length=2, max_length=40)
    payment_terms_days: int = Field(default=0, ge=0, le=3650)
    credit_limit: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    credit_hold: bool = False
    delivery_instructions: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=500)


class CommercialAdminWorkspaceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    workspace_id: UUID
    workspace_type: str
    display_name: str
    account_code: str | None
    account_status: str | None
    payment_terms_days: int | None
    credit_limit: Decimal | None
    credit_hold: bool | None
    outstanding: Decimal


class CommercialAdminOrderRead(BaseModel):
    order_id: UUID
    order_number: str
    workspace_id: UUID
    workspace_type: str
    customer_name: str
    procurement_request_id: UUID
    status: str
    currency_code: str
    grand_total: Decimal
    created_at: datetime


class CommercialAdminOrderPage(BaseModel):
    items: list[CommercialAdminOrderRead]
    page: int
    page_size: int
    total: int


class CreditNoteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    credit_note_number: str
    workspace_id: UUID
    invoice_id: UUID
    return_id: UUID
    status: str
    currency_code: str
    subtotal: Decimal
    total: Decimal
    reason: str
    issue_date: date | None


class CreditNoteVoidRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class CommercialAdminAnalyticsRead(BaseModel):
    orders_by_customer_type: dict[str, int]
    confirmed_value_by_customer_type: dict[str, Decimal]
    fulfilled_value: Decimal
    issued_invoices: Decimal
    payments: Decimal
    outstanding: Decimal
    returns: int
    returned_quantity: int
    restocked_quantity: int
    rejected_returns: int
    receiving_discrepancies: int
