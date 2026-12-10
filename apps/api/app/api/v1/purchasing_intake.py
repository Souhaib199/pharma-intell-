"""Checking a supplier invoice before it becomes stock.

The reading half of this — a photograph into fields — is a port with no
implementation yet. The checking half is built, and it is the half that
catches errors: arithmetic does not care whether the numbers came from a
camera or from a keyboard.

So this endpoint takes a draft either way. A comptable typing an invoice
gets the same checks a scan will get, and when an extractor is plugged in
behind `InvoiceExtractor` it sends the same shape with real confidences
instead of the certainty a person has about what they just read.

Stateless on purpose: nothing is written until the draft is confirmed and
posted, which is a separate act against the purchasing domain.
"""

from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.dependencies import require_permission
from app.domains.purchasing.intake import (
    BLOCKING_FLAGS,
    REVIEW_THRESHOLD,
    ExtractedField,
    ExtractedInvoice,
    ExtractedLine,
    review,
)
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor

# Flat, like the other purchasing routes, and named for whose invoice it
# is: /invoices already means the ones this depot sends to pharmacies.
router = APIRouter(prefix="/supplier-invoices", tags=["purchasing"])

#: What a person typing is taken to be sure of. They read the document.
TYPED = Decimal("1")


class DraftLine(BaseModel):
    product_label: str | None = None
    product_code: str | None = None
    batch_number: str | None = None
    expiry_date: date | None = None
    quantity: int | None = Field(default=None, ge=0, le=10_000_000)
    unit_price: Decimal | None = Field(default=None, ge=0, le=Decimal("100000000"))
    #: Per-field certainty, keyed by the field names above. Absent means
    #: certain, which is what typing something means.
    confidence: dict[str, Decimal] = Field(default_factory=dict)


class DraftInvoice(BaseModel):
    supplier_name: str | None = None
    invoice_number: str | None = None
    invoice_date: date | None = None
    stated_total: Decimal | None = Field(default=None, ge=0, le=Decimal("100000000"))
    lines: list[DraftLine] = Field(default_factory=list, max_length=500)
    confidence: dict[str, Decimal] = Field(default_factory=dict)
    #: Where the draft came from, so a bad run traces to a provider and a
    #: version rather than to "the OCR".
    provider: str = "manual"
    provider_version: str = ""


class ReviewFlagRead(BaseModel):
    code: str
    message: str
    line_index: int | None = None
    #: Whether this one has to be fixed rather than waved through.
    blocking: bool


class LineTotalRead(BaseModel):
    line_index: int
    line_total: Decimal | None


class InvoiceReviewRead(BaseModel):
    computed_total: Decimal
    stated_total: Decimal | None
    #: computed minus stated. The size of the gap often names the bad digit.
    difference: Decimal | None
    line_totals: list[LineTotalRead]
    flags: list[ReviewFlagRead]
    blocking_count: int
    can_confirm_without_edits: bool
    #: The confidence below which a field is sent back for a human to read.
    review_threshold: Decimal


def _field[T](value: T | None, confidence: Decimal | None) -> ExtractedField[T]:
    return ExtractedField(value=value, confidence=confidence if confidence is not None else TYPED)


def _to_extracted(payload: DraftInvoice) -> ExtractedInvoice:
    return ExtractedInvoice(
        supplier_name=_field(payload.supplier_name, payload.confidence.get("supplier_name")),
        invoice_number=_field(payload.invoice_number, payload.confidence.get("invoice_number")),
        invoice_date=_field(payload.invoice_date, payload.confidence.get("invoice_date")),
        stated_total=_field(payload.stated_total, payload.confidence.get("stated_total")),
        lines=[
            ExtractedLine(
                product_label=_field(line.product_label, line.confidence.get("product_label")),
                product_code=_field(line.product_code, line.confidence.get("product_code")),
                batch_number=_field(line.batch_number, line.confidence.get("batch_number")),
                expiry_date=_field(line.expiry_date, line.confidence.get("expiry_date")),
                quantity=_field(line.quantity, line.confidence.get("quantity")),
                unit_price=_field(line.unit_price, line.confidence.get("unit_price")),
            )
            for line in payload.lines
        ],
        provider=payload.provider,
        provider_version=payload.provider_version,
    )


@router.post("/review", response_model=InvoiceReviewRead)
async def review_invoice_draft(
    payload: DraftInvoice,
    _actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PURCHASING_READ))],
) -> InvoiceReviewRead:
    """Everything a person should look at before this becomes stock."""
    invoice = _to_extracted(payload)
    report = review(invoice)

    return InvoiceReviewRead(
        computed_total=invoice.computed_total,
        stated_total=invoice.stated_total.value,
        difference=invoice.total_mismatch,
        line_totals=[
            LineTotalRead(line_index=index, line_total=line.line_total)
            for index, line in enumerate(invoice.lines)
        ],
        flags=[
            ReviewFlagRead(
                code=flag.code,
                message=flag.message,
                line_index=flag.line_index,
                blocking=flag.code in BLOCKING_FLAGS,
            )
            for flag in report.flags
        ],
        blocking_count=len(report.blocking),
        can_confirm_without_edits=report.can_confirm_without_edits,
        review_threshold=REVIEW_THRESHOLD,
    )
