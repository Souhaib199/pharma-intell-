"""Customer-safe institutional commercial contracts."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CommercialAccountRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    workspace_id: UUID
    account_code: str
    status: str
    payment_terms_days: int
    credit_limit: Decimal | None
    credit_hold: bool
    delivery_instructions: str | None


class CommercialAccountUpdate(BaseModel):
    account_code: str = Field(min_length=2, max_length=40)
    delivery_instructions: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=500)


class PriceListCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    currency_code: str = Field(min_length=3, max_length=3)


class PriceListItemCreate(BaseModel):
    product_id: UUID
    unit_price: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    valid_from: date
    valid_until: date | None = None


class CustomerPriceCreate(PriceListItemCreate):
    contract_reference: str | None = Field(default=None, max_length=120)


class PriceAssignmentCreate(BaseModel):
    price_list_id: UUID
    valid_from: date
    valid_until: date | None = None


class DeliveryDestinationCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=160)
    address: str | None = Field(default=None, max_length=500)


class DeliveryDestinationRead(DeliveryDestinationCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    active: bool


class InstitutionalCatalogItem(BaseModel):
    product_id: UUID
    product_code: str
    name: str
    manufacturer: str | None
    category: str
    dosage_form: str | None
    availability: int
    customer_price: Decimal | None
    currency_code: str
    price_source: str | None


class InstitutionalCatalogPage(BaseModel):
    items: list[InstitutionalCatalogItem]
    total: int


class ProcurementConvertRequest(BaseModel):
    delivery_destination_id: UUID | None = None


class CommercialOrderLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    product_id: UUID
    product_code: str
    product_name: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class CommercialOrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    order_number: str
    status: str
    currency_code: str
    subtotal: Decimal
    grand_total: Decimal
    source_procurement_request_id: UUID
    delivery_destination_id: UUID | None
    lines: list[CommercialOrderLineRead]
    created_at: datetime
    updated_at: datetime


class CommercialFulfillLine(BaseModel):
    order_line_id: UUID
    quantity: int = Field(gt=0)


class CommercialFulfillRequest(BaseModel):
    warehouse_id: UUID
    lines: list[CommercialFulfillLine] | None = None


class CommercialDeliveryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    delivery_number: str
    order_id: UUID
    status: str
    delivery_destination_id: UUID | None
    planned_date: date | None


class InstitutionalReceiptCreate(BaseModel):
    fulfillment_line_id: UUID
    inventory_location_id: UUID
    idempotency_key: str = Field(min_length=8, max_length=120)
    received_quantity: Decimal = Field(gt=0)
    damaged_quantity: Decimal = Field(default=Decimal("0"), ge=0)
    note: str | None = Field(default=None, max_length=500)


class InstitutionalReceiptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    fulfillment_line_id: UUID
    expected_quantity: Decimal
    received_quantity: Decimal
    damaged_quantity: Decimal
    status: str
    inventory_location_id: UUID
    received_at: datetime


class CommercialInvoiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    invoice_number: str
    order_id: UUID
    status: str
    currency_code: str
    grand_total: Decimal
    amount_paid: Decimal
    outstanding: Decimal
    due_date: date


class InstitutionalCreditNoteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    credit_note_number: str
    invoice_id: UUID
    return_id: UUID
    status: str
    currency_code: str
    total: Decimal
    issue_date: date | None


class CommercialPaymentCreate(BaseModel):
    invoice_id: UUID
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    payment_method: str = Field(min_length=2, max_length=20)
    payment_date: date = Field(default_factory=date.today)
    external_reference: str | None = Field(default=None, max_length=120)


class CommercialFinanceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    account: CommercialAccountRead
    invoices: list[CommercialInvoiceRead]
    total_invoiced: Decimal
    total_paid: Decimal
    outstanding: Decimal
    overdue: Decimal
    credit_notes: list[InstitutionalCreditNoteRead] = Field(default_factory=list)


class InstitutionalAnalyticsRead(BaseModel):
    workspace_id: UUID
    procurement_spend: Decimal
    orders_in_progress: int
    deliveries: int
    receipts: int
    outstanding: Decimal
    returns: int
    returned_quantity: int
    discrepancies: int


class CommercialPaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    payment_id: UUID
    invoice_id: UUID
    amount: Decimal
    outstanding: Decimal
