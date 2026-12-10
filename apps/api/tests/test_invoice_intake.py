"""Invoice extraction review: what a person must look at before it is stock."""

from datetime import date
from decimal import Decimal

from app.domains.purchasing.intake import (
    ExtractedField,
    ExtractedInvoice,
    ExtractedLine,
    FieldStatus,
    review,
)

SURE = Decimal("0.99")
UNSURE = Decimal("0.62")


def f(value, confidence=SURE, raw=None):
    return ExtractedField(value=value, confidence=confidence, raw_text=raw)


def line(**kwargs):
    base = {
        "product_label": f("Amoxicilline 500 mg"),
        "product_code": f("SAI-AMX-500"),
        "batch_number": f("AMX-4471"),
        "expiry_date": f(date(2028, 6, 30)),
        "quantity": f(240),
        "unit_price": f(Decimal("1840.00")),
    }
    base.update(kwargs)
    return ExtractedLine(**base)


def invoice(lines=None, **kwargs):
    base = {
        "supplier_name": f("SAIDAL"),
        "invoice_number": f("2026-3318"),
        "invoice_date": f(date(2026, 12, 1)),
        "stated_total": f(Decimal("441600.00")),
        "lines": lines if lines is not None else [line()],
        "provider": "test",
    }
    base.update(kwargs)
    return ExtractedInvoice(**base)


# ------------------------------------------------------------------ fields


def test_a_confident_field_needs_no_attention() -> None:
    assert f("SAIDAL").status is FieldStatus.OK
    assert f("SAIDAL").needs_attention is False


def test_an_unsure_field_is_flagged_rather_than_accepted() -> None:
    assert f("SAIDAL", UNSURE).status is FieldStatus.NEEDS_REVIEW


def test_a_missing_field_is_missing_not_merely_unsure() -> None:
    """Different fix: one is "check this", the other is "type this"."""
    assert f(None, SURE).status is FieldStatus.MISSING


def test_the_raw_text_is_kept_so_a_reviewer_can_see_what_was_read() -> None:
    """ "1l0" read as 110 is obvious to a person and invisible in a score."""
    assert f(110, SURE, raw="1l0").raw_text == "1l0"


# ------------------------------------------------------------------ totals


def test_a_clean_invoice_needs_no_edits() -> None:
    assert review(invoice()).can_confirm_without_edits is True


def test_lines_that_do_not_sum_to_the_stated_total_are_flagged() -> None:
    """The one check the extractor cannot mark itself down on: every field
    can be read with total confidence and the invoice still be wrong."""
    report = review(invoice(stated_total=f(Decimal("500000.00"))))
    codes = [flag.code for flag in report.flags]
    assert "total_mismatch" in codes
    assert report.blocking


def test_rounding_on_a_long_invoice_is_not_treated_as_a_misread() -> None:
    report = review(invoice(stated_total=f(Decimal("441599.50"))))
    assert "total_mismatch" not in [flag.code for flag in report.flags]


def test_a_missing_stated_total_is_not_a_mismatch() -> None:
    report = review(invoice(stated_total=f(None)))
    assert "total_mismatch" not in [flag.code for flag in report.flags]


def test_the_computed_total_ignores_lines_it_cannot_price() -> None:
    draft = invoice(lines=[line(), line(unit_price=f(None))])
    assert draft.computed_total == Decimal("441600.00")


# ------------------------------------------------------------------- lines


def test_an_unreadable_expiry_date_blocks_confirmation() -> None:
    """A wrong date here sells stock three months past its date."""
    report = review(invoice(lines=[line(expiry_date=f(date(2028, 6, 30), UNSURE))]))
    assert "expiry_unreadable" in [flag.code for flag in report.flags]
    assert report.blocking


def test_an_unreadable_quantity_blocks_confirmation() -> None:
    report = review(invoice(lines=[line(quantity=f(240, UNSURE))]))
    assert "quantity_unreadable" in [flag.code for flag in report.flags]
    assert report.blocking


def test_an_unreadable_batch_is_flagged_because_a_recall_needs_it() -> None:
    report = review(invoice(lines=[line(batch_number=f("AMX-4471", UNSURE))]))
    assert "batch_unreadable" in [flag.code for flag in report.flags]


def test_a_product_is_unidentified_only_when_both_code_and_name_fail() -> None:
    """Either one is enough to match a catalogue entry, so flagging on one
    alone would send the accountant chasing readable lines."""
    one_bad = review(invoice(lines=[line(product_code=f("SAI-AMX-500", UNSURE))]))
    assert "product_unidentified" not in [flag.code for flag in one_bad.flags]

    both_bad = review(
        invoice(
            lines=[
                line(
                    product_code=f("SAI-AMX-500", UNSURE),
                    product_label=f("Amoxicilline 500 mg", UNSURE),
                )
            ]
        )
    )
    assert "product_unidentified" in [flag.code for flag in both_bad.flags]


def test_a_flag_points_at_the_line_it_came_from() -> None:
    report = review(invoice(lines=[line(), line(expiry_date=f(date(2028, 1, 1), UNSURE))]))
    expiry = [flag for flag in report.flags if flag.code == "expiry_unreadable"]
    assert [flag.line_index for flag in expiry] == [1]


def test_a_document_with_no_lines_cannot_be_confirmed() -> None:
    report = review(invoice(lines=[]))
    assert "no_lines" in [flag.code for flag in report.flags]
    assert report.blocking


def test_header_doubts_are_flagged_but_do_not_block() -> None:
    """A supplier name that reads oddly is worth a glance. It is not worth
    stopping a delivery over, because the supplier is already known from
    the purchase order."""
    report = review(invoice(supplier_name=f("SAIDAL", UNSURE)))
    assert "supplier_unclear" in [flag.code for flag in report.flags]
    assert not report.blocking


def test_a_line_knows_when_any_of_its_fields_needs_attention() -> None:
    assert line().needs_attention is False
    assert line(quantity=f(240, UNSURE)).needs_attention is True
