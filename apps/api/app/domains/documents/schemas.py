"""What a printed document carries.

One module for all three documents, because they share a header: who is
selling, who is buying, and the identifiers décret exécutif 05-468 puts on
both. Keeping that in one place is the same discipline as keeping one copy
of the sellability gate — a second description of the seller would drift
from the first.
"""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class PartyIdentity(BaseModel):
    """A company as it must appear on a tax document."""

    model_config = ConfigDict(from_attributes=True)

    name: str
    legal_form: str | None = None
    activity_nature: str | None = None
    share_capital: Decimal | None = None
    address: str | None = None
    phone: str | None = None
    fax: str | None = None
    email: str | None = None
    register_number: str | None = None
    tax_id: str | None = None
    statistical_id: str | None = None
    taxation_article: str | None = None
    # Buyer only: who is licensed to receive medicines here.
    pharmacist_licence_number: str | None = None
    # Seller only: where to pay.
    bank_name: str | None = None
    bank_account_number: str | None = None
    # Customer file reference, for the depot's own records.
    customer_code: str | None = None


class InvoiceDocumentLine(BaseModel):
    designation: str
    product_code: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class InvoiceDocument(BaseModel):
    seller: PartyIdentity
    buyer: PartyIdentity
    invoice_number: str
    status: str
    order_number: str
    delivery_numbers: list[str]
    issue_date: date | None
    due_date: date
    payment_term_days: int | None
    currency_code: str
    lines: list[InvoiceDocumentLine]
    subtotal: Decimal
    grand_total: Decimal
    total_in_words: str
    # Printed verbatim from the tenant's settings. The system does not
    # compute TVA; see app/domains/documents/service.py.
    tax_mention: str | None
    # Mentions the decree requires that this invoice cannot show, because
    # the data is not there. Shown to whoever is about to print it.
    missing_mentions: list[str]


class DeliveryDocumentLine(BaseModel):
    designation: str
    product_code: str
    batch_number: str
    expiry_date: date
    storage_class: str
    # The medicine's marketing authorisation reference, which a pharmacy
    # records against the lot it took in.
    registration_reference: str | None
    quantity_loaded: int
    quantity_received: int | None


class DeliveryProofSummary(BaseModel):
    received_by_name: str
    received_by_capacity: str
    received_at: datetime
    notes: str | None


class DeliveryDocument(BaseModel):
    seller: PartyIdentity
    buyer: PartyIdentity
    delivery_number: str
    status: str
    order_number: str
    invoice_number: str | None
    planned_date: date | None
    dispatched_at: datetime | None
    delivered_at: datetime | None
    vehicle_registration: str | None
    lines: list[DeliveryDocumentLine]
    total_units_loaded: int
    total_units_received: int | None
    proof: DeliveryProofSummary | None
    notes: str | None
    missing_mentions: list[str]


class BatchLabel(BaseModel):
    batch_id: UUID
    # What the warehouse scanner reads, and the key the scan screen looks
    # the batch up by.
    batch_number: str
    product_code: str
    product_name: str
    strength: str | None
    presentation: str | None
    manufacturer: str | None
    expiry_date: date
    received_date: date | None
    storage_class: str
    quality_status: str
    quantity: int
    location_code: str | None


class BatchLabelSheet(BaseModel):
    labels: list[BatchLabel]
