"""Checking a supplier invoice before it becomes stock.

The reading half of intake is a port with no implementation yet. The
checking half is what catches errors, and arithmetic does not care
whether the numbers came from a camera or a keyboard — so a comptable
typing an invoice gets the same checks a scan will get.
"""

from datetime import date, timedelta
from http import HTTPStatus
from uuid import uuid4

import httpx
import pytest

from app.api.dependencies import get_current_authentication
from app.main import create_app
from app.services.authorization import CurrentActor

pytestmark = pytest.mark.anyio

TENANT = uuid4()
USER = uuid4()


class _Context:
    def __init__(self) -> None:
        self.actor = CurrentActor(
            user_id=USER,
            tenant_id=TENANT,
            permissions=frozenset({"purchasing.read"}),
            is_active=True,
        )
        self.user = None
        self.session = None


@pytest.fixture
def app():
    application = create_app()
    application.dependency_overrides[get_current_authentication] = lambda: _Context()
    yield application
    application.dependency_overrides.clear()


async def _review(app, payload: dict) -> dict:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        response = await client.post("/api/v1/supplier-invoices/review", json=payload)
    assert response.status_code == HTTPStatus.OK, response.text
    return response.json()


def _line(**over) -> dict:
    return {
        "product_label": "Amoxicilline 500 mg",
        "product_code": "SAI-AMX-500",
        "batch_number": "AMX-4471",
        "expiry_date": str(date.today() + timedelta(days=540)),
        "quantity": 120,
        "unit_price": "620.00",
        **over,
    }


async def test_a_clean_invoice_needs_no_edits(app) -> None:
    report = await _review(
        app,
        {
            "supplier_name": "Groupe SAIDAL",
            "invoice_number": "2026-3318",
            "invoice_date": str(date.today()),
            "stated_total": "74400.00",
            "lines": [_line()],
        },
    )

    assert report["computed_total"] == "74400.00"
    assert report["difference"] == "0.00"
    assert report["flags"] == []
    assert report["can_confirm_without_edits"] is True


async def test_the_arithmetic_names_the_gap(app) -> None:
    """The check an extractor cannot mark itself down on.

    120 boxes at 620 is 74 400. A stated total of 83 520 is 9 120 more —
    which is exactly 120 x 76, so the unit price was misread, not the
    quantity. The screen shows the gap because its size names the digit.
    """
    report = await _review(
        app,
        {
            "supplier_name": "Groupe SAIDAL",
            "invoice_number": "2026-3318",
            "invoice_date": str(date.today()),
            "stated_total": "83520.00",
            "lines": [_line()],
        },
    )

    assert report["difference"] == "-9120.00"
    assert [flag["code"] for flag in report["flags"]] == ["total_mismatch"]
    assert report["blocking_count"] == 1
    assert report["can_confirm_without_edits"] is False


async def test_an_unreadable_expiry_blocks_the_draft(app) -> None:
    """A wrong date here sells stock past its date, so it cannot be waved
    through — it has to be read again by a person."""
    report = await _review(
        app,
        {
            "supplier_name": "Groupe SAIDAL",
            "invoice_number": "2026-3318",
            "invoice_date": str(date.today()),
            "stated_total": "74400.00",
            "lines": [_line(confidence={"expiry_date": "0.62"})],
        },
    )

    flags = {flag["code"]: flag for flag in report["flags"]}
    assert "expiry_unreadable" in flags
    assert flags["expiry_unreadable"]["blocking"] is True
    assert flags["expiry_unreadable"]["line_index"] == 0


async def test_a_typed_invoice_is_taken_as_read(app) -> None:
    """Somebody typing has read the document. No confidence means certain,
    so manual entry is not flagged as low-confidence on every field."""
    report = await _review(
        app,
        {
            "supplier_name": "Groupe SAIDAL",
            "invoice_number": "2026-3318",
            "invoice_date": str(date.today()),
            "stated_total": "74400.00",
            "lines": [_line()],
            "provider": "manual",
        },
    )

    assert report["flags"] == []


async def test_a_batch_number_nobody_could_read_is_flagged_but_not_blocking(app) -> None:
    """Without a batch number a recall cannot find this stock, so it is
    worth saying — but it is not worth refusing an invoice over, because
    the number can be read off the carton instead."""
    report = await _review(
        app,
        {
            "supplier_name": "Groupe SAIDAL",
            "invoice_number": "2026-3318",
            "invoice_date": str(date.today()),
            "stated_total": "74400.00",
            "lines": [_line(confidence={"batch_number": "0.5"})],
        },
    )

    flags = {flag["code"]: flag for flag in report["flags"]}
    assert flags["batch_unreadable"]["blocking"] is False
    assert report["blocking_count"] == 0


async def test_a_document_with_no_lines_is_refused(app) -> None:
    report = await _review(
        app,
        {"supplier_name": "Groupe SAIDAL", "invoice_number": "2026-3318", "lines": []},
    )

    assert "no_lines" in {flag["code"] for flag in report["flags"]}
    assert report["blocking_count"] >= 1


async def test_rounding_on_a_long_invoice_is_not_an_error(app) -> None:
    """A dinar out across twenty lines is rounding, not a misread digit."""
    report = await _review(
        app,
        {
            "supplier_name": "Groupe SAIDAL",
            "invoice_number": "2026-3318",
            "invoice_date": str(date.today()),
            "stated_total": "74399.50",
            "lines": [_line()],
        },
    )

    assert "total_mismatch" not in {flag["code"] for flag in report["flags"]}
