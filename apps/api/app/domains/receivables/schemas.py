from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.domains.receivables.models import InvoiceStatus, PaymentMethod


def _text(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _currency(value: str) -> str:
    value = value.strip().upper()
    if len(value) != 3 or not value.isalpha():
        raise ValueError("Currency must be a three-letter ISO code.")
    return value


class InvoiceCreate(BaseModel):
    due_date: date | None = None


class InvoiceLineRead(BaseModel):
    id: UUID
    product_id: UUID
    product_code: str
    product_name: str
    strength: str | None
    presentation: str | None
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class InvoiceAllocationRead(BaseModel):
    id: UUID
    payment_id: UUID
    payment_number: str
    amount: Decimal
    created_at: datetime


class InvoiceRead(BaseModel):
    id: UUID
    tenant_id: UUID
    invoice_number: str
    order_id: UUID
    order_number: str
    pharmacy_id: UUID
    pharmacy_code: str
    pharmacy_name: str
    pharmacy_address: str | None
    status: InvoiceStatus
    currency_code: str
    subtotal: Decimal
    grand_total: Decimal
    amount_paid: Decimal
    outstanding: Decimal
    overdue: bool
    issue_date: date | None
    due_date: date
    payment_term_days_snapshot: int | None
    issued_at: datetime | None
    voided_at: datetime | None
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    lines: list[InvoiceLineRead] = Field(default_factory=list)
    allocations: list[InvoiceAllocationRead] = Field(default_factory=list)


class InvoicePage(BaseModel):
    items: list[InvoiceRead]
    page: int
    page_size: int
    total: int


class PaymentAllocationCreate(BaseModel):
    invoice_id: UUID
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)


class PaymentCreate(BaseModel):
    pharmacy_id: UUID
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    currency_code: str = Field(min_length=3, max_length=3)
    payment_method: PaymentMethod
    payment_date: date = Field(default_factory=date.today)
    external_reference: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=1000)
    # Applied in the same transaction, so a payment is never left half
    # allocated because the second of three invoices was refused.
    allocations: list[PaymentAllocationCreate] = Field(default_factory=list, max_length=100)

    @field_validator("currency_code", mode="before")
    @classmethod
    def clean_currency(cls, value: str) -> str:
        return _currency(value)

    @field_validator("external_reference", "note")
    @classmethod
    def clean_text(cls, value: str | None) -> str | None:
        return _text(value)

    @model_validator(mode="after")
    def allocations_fit(self) -> "PaymentCreate":
        invoices = [item.invoice_id for item in self.allocations]
        if len(set(invoices)) != len(invoices):
            raise ValueError("Each invoice can appear only once in a payment's allocations.")
        if sum((item.amount for item in self.allocations), Decimal("0")) > self.amount:
            raise ValueError("The allocations add up to more than the payment.")
        return self


class PaymentAllocationRead(BaseModel):
    id: UUID
    invoice_id: UUID
    invoice_number: str
    amount: Decimal
    created_at: datetime


class PaymentRead(BaseModel):
    id: UUID
    tenant_id: UUID
    payment_number: str
    pharmacy_id: UUID
    pharmacy_code: str
    pharmacy_name: str
    amount: Decimal
    amount_allocated: Decimal
    amount_unallocated: Decimal
    currency_code: str
    payment_method: PaymentMethod
    payment_date: date
    external_reference: str | None
    note: str | None
    received_by: UUID
    status: str
    created_at: datetime
    updated_at: datetime
    allocations: list[PaymentAllocationRead] = Field(default_factory=list)


class PaymentPage(BaseModel):
    items: list[PaymentRead]
    page: int
    page_size: int
    total: int


class CustomerBalanceRead(BaseModel):
    pharmacy_id: UUID
    pharmacy_code: str
    pharmacy_name: str
    currency_code: str
    total_invoiced: Decimal
    total_paid: Decimal
    outstanding: Decimal
    overdue: Decimal
    open_invoice_count: int


class CustomerBalancePage(BaseModel):
    items: list[CustomerBalanceRead]
    page: int
    page_size: int
    total: int


class ReceivablesSummary(BaseModel):
    currency_code: str
    total_invoiced: Decimal
    total_paid: Decimal
    outstanding: Decimal
    overdue: Decimal
    customers_with_balance: int
    overdue_invoice_count: int
