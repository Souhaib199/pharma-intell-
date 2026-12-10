"""Reading a supplier invoice, then letting a person correct it.

Sohaib's accountant photographs an invoice and wants the boxes, the
medicines, the expiry dates and the supplier pulled out of it. The
extraction itself is a vision model's job and belongs behind a port: which
service does it will change, it will be wrong sometimes, and the part that
must not change is what happens next.

What happens next is the point of this module. An extraction is a *draft*,
never a posting. Nothing reaches stock until a person has looked at every
line and confirmed it, because an OCR error on an expiry date is a batch
that sells three months past its date, and an OCR error on a quantity is
an invoice dispute. So:

  * Every field keeps the confidence the extractor gave it, and anything
    below the review threshold is flagged for a human rather than quietly
    accepted.
  * Every field keeps the raw text it came from, so a reviewer can see
    what the machine actually read instead of guessing why a number looks
    odd.
  * A draft that disagrees with its own arithmetic — lines that do not sum
    to the stated total — is flagged whatever the confidence scores say,
    because that is the one check the extractor cannot mark itself down
    on.
  * Confirming is a separate, audited act by someone holding the
    permission, and it is idempotent on the supplier's own document
    reference so a double-tap on a phone cannot book the same delivery
    twice.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Protocol

#: Below this, a field is shown to the reviewer as needing attention. Set
#: high on purpose: the cost of checking a correct line is seconds, the
#: cost of accepting a wrong expiry date is a recall.
REVIEW_THRESHOLD = Decimal("0.90")

#: Lines are allowed to miss the stated total by this much before the draft
#: is flagged — rounding on a long invoice, not a misread digit.
TOTAL_TOLERANCE = Decimal("1.00")


class FieldStatus(StrEnum):
    OK = "ok"
    NEEDS_REVIEW = "needs_review"
    MISSING = "missing"


@dataclass(frozen=True, slots=True)
class ExtractedField[T]:
    """One value, with how sure the extractor was and what it read.

    The raw text is kept because "1l0" read as 110 is obvious to a person
    and invisible in a confidence score.
    """

    value: T | None
    confidence: Decimal
    raw_text: str | None = None

    @property
    def status(self) -> FieldStatus:
        if self.value is None:
            return FieldStatus.MISSING
        return FieldStatus.OK if self.confidence >= REVIEW_THRESHOLD else FieldStatus.NEEDS_REVIEW

    @property
    def needs_attention(self) -> bool:
        return self.status is not FieldStatus.OK


@dataclass(frozen=True, slots=True)
class ExtractedLine:
    product_label: ExtractedField[str]
    #: The supplier's own code, which is what actually matches a product.
    product_code: ExtractedField[str]
    batch_number: ExtractedField[str]
    expiry_date: ExtractedField[date]
    quantity: ExtractedField[int]
    unit_price: ExtractedField[Decimal]

    @property
    def fields(self) -> tuple[ExtractedField, ...]:
        return (
            self.product_label,
            self.product_code,
            self.batch_number,
            self.expiry_date,
            self.quantity,
            self.unit_price,
        )

    @property
    def line_total(self) -> Decimal | None:
        if self.quantity.value is None or self.unit_price.value is None:
            return None
        return (self.unit_price.value * self.quantity.value).quantize(Decimal("0.01"))

    @property
    def needs_attention(self) -> bool:
        return any(item.needs_attention for item in self.fields)


@dataclass(frozen=True, slots=True)
class ExtractedInvoice:
    supplier_name: ExtractedField[str]
    invoice_number: ExtractedField[str]
    invoice_date: ExtractedField[date]
    stated_total: ExtractedField[Decimal]
    lines: list[ExtractedLine] = field(default_factory=list)
    #: Which extractor produced this, so a bad run can be traced to a
    #: provider and a version rather than to "the OCR".
    provider: str = "unknown"
    provider_version: str = ""

    @property
    def computed_total(self) -> Decimal:
        return sum(
            (line.line_total for line in self.lines if line.line_total is not None),
            Decimal("0.00"),
        )

    @property
    def total_mismatch(self) -> Decimal | None:
        """How far the lines are from the stated total, if both are known."""
        if self.stated_total.value is None:
            return None
        return (self.computed_total - self.stated_total.value).quantize(Decimal("0.01"))


@dataclass(frozen=True, slots=True)
class ReviewFlag:
    code: str
    message: str
    line_index: int | None = None


@dataclass(frozen=True, slots=True)
class ReviewReport:
    flags: list[ReviewFlag]

    @property
    def blocking(self) -> list[ReviewFlag]:
        return [flag for flag in self.flags if flag.code in BLOCKING_FLAGS]

    @property
    def can_confirm_without_edits(self) -> bool:
        return not self.flags


#: Flags that must be resolved by editing, not waved through. An expiry
#: date nobody confirmed and a quantity that does not add up are the two
#: errors that cost real money, so neither can be accepted as read.
BLOCKING_FLAGS = frozenset(
    {"expiry_unreadable", "quantity_unreadable", "total_mismatch", "no_lines"}
)


class InvoiceExtractor(Protocol):
    """The port. A vision service, a local model, or a person typing.

    Deliberately narrow: hand it bytes and a content type, get a draft.
    Nothing about the provider leaks into the review or the posting.
    """

    name: str
    version: str

    async def extract(self, content: bytes, content_type: str) -> ExtractedInvoice: ...


def review(invoice: ExtractedInvoice) -> ReviewReport:
    """Everything a human should look at before this becomes stock."""
    flags: list[ReviewFlag] = []

    if not invoice.lines:
        flags.append(
            ReviewFlag(
                code="no_lines",
                message="No lines were read from this document.",
            )
        )

    for header, code in (
        (invoice.supplier_name, "supplier_unclear"),
        (invoice.invoice_number, "invoice_number_unclear"),
        (invoice.invoice_date, "invoice_date_unclear"),
    ):
        if header.needs_attention:
            flags.append(ReviewFlag(code=code, message=f"Check this against the document: {code}."))

    for index, line in enumerate(invoice.lines):
        if line.expiry_date.needs_attention:
            flags.append(
                ReviewFlag(
                    code="expiry_unreadable",
                    message=(
                        "The expiry date could not be read with confidence. A wrong "
                        "date here sells stock past its date."
                    ),
                    line_index=index,
                )
            )
        if line.quantity.needs_attention:
            flags.append(
                ReviewFlag(
                    code="quantity_unreadable",
                    message="The quantity could not be read with confidence.",
                    line_index=index,
                )
            )
        if line.batch_number.needs_attention:
            flags.append(
                ReviewFlag(
                    code="batch_unreadable",
                    message=(
                        "The batch number could not be read with confidence. Without "
                        "it a recall cannot find this stock."
                    ),
                    line_index=index,
                )
            )
        if line.product_code.needs_attention and line.product_label.needs_attention:
            flags.append(
                ReviewFlag(
                    code="product_unidentified",
                    message="Neither the supplier code nor the name was readable.",
                    line_index=index,
                )
            )

    # The arithmetic check the extractor cannot mark itself down on.
    mismatch = invoice.total_mismatch
    if mismatch is not None and abs(mismatch) > TOTAL_TOLERANCE:
        flags.append(
            ReviewFlag(
                code="total_mismatch",
                message=(
                    f"The lines come to {invoice.computed_total} against a stated "
                    f"total of {invoice.stated_total.value}. One of them is wrong."
                ),
            )
        )

    return ReviewReport(flags=flags)
