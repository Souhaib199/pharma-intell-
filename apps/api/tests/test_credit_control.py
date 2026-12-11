from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest

from app.api.dependencies import get_credit_control_service, get_current_authentication
from app.core.middleware import REQUEST_ID_HEADER
from app.domains.auth.models import AuthSession
from app.domains.credit_control.models import (
    CreditOrderOverride,
    CustomerCreditHold,
    ReceivableContactAttempt,
    ReceivableGracePeriod,
)
from app.domains.credit_control.schemas import PaymentTermsUpdate
from app.domains.credit_control.service import CreditControlNotFound, aging_state, collection_state
from app.main import create_app
from app.services.authentication import AuthenticatedContext, hash_session_token
from app.services.authorization import CurrentActor


class MissingCustomerCreditService:
    async def terms(self, tenant_id, pharmacy_id):
        raise CreditControlNotFound


def test_aging_is_decimal_and_read_time_derived() -> None:
    as_of = date(2026, 9, 1)
    assert aging_state(date(2026, 8, 1), Decimal("100.00"), as_of) == ("overdue", 31, "31_60")
    assert aging_state(date(2026, 9, 2), Decimal("100.00"), as_of) == ("not_due", 0, "current")
    assert aging_state(date(2026, 8, 1), Decimal("0.00"), as_of) == ("paid", 0, "current")


def test_collection_state_surfaces_expired_grace_for_escalation_review() -> None:
    as_of = date(2026, 9, 1)
    assert collection_state("overdue", date(2026, 9, 2), as_of) == "grace_period"
    assert collection_state("overdue", date(2026, 8, 31), as_of) == "escalation_review"


def test_payment_terms_are_bounded_and_optional_for_customer_inheritance() -> None:
    assert PaymentTermsUpdate(payment_term_days=45, grace_period_days=10).model_dump() == {
        "payment_term_days": 45,
        "grace_period_days": 10,
        "payment_terms_enabled": None,
        "credit_limit": None,
    }
    with pytest.raises(ValueError):
        PaymentTermsUpdate(payment_term_days=366)
    with pytest.raises(ValueError):
        PaymentTermsUpdate(credit_limit=-1)


def test_credit_control_tables_have_tenant_scoped_ids_and_expected_constraints() -> None:
    for model in (
        ReceivableContactAttempt,
        ReceivableGracePeriod,
        CustomerCreditHold,
        CreditOrderOverride,
    ):
        assert model.__table__.c.tenant_id is not None
        assert model.__table__.c.id.primary_key
    assert any(
        index.name == "uq_credit_holds_active" and index.unique
        for index in CustomerCreditHold.__table__.indexes
    )
    assert any(
        constraint.name == "uq_credit_order_override_order"
        for constraint in CreditOrderOverride.__table__.constraints
    )


def test_credit_hold_is_manual_history_and_not_an_auth_state() -> None:
    hold = CustomerCreditHold(
        id=uuid4(),
        tenant_id=uuid4(),
        pharmacy_id=uuid4(),
        status="active",
        reason="overdue_payment",
        effective_at=datetime.now(UTC),
        placed_by=uuid4(),
    )
    assert hold.status == "active"
    assert not hasattr(hold, "is_active_user")


@pytest.mark.anyio
async def test_missing_customer_terms_is_a_safe_not_found_response() -> None:
    app = create_app()
    user_id = uuid4()
    tenant_id = uuid4()
    app.dependency_overrides[get_current_authentication] = lambda: AuthenticatedContext(
        actor=CurrentActor(
            user_id=user_id,
            tenant_id=tenant_id,
            permissions=frozenset({"finance.credit_control.read"}),
        ),
        user=object(),
        session=AuthSession(
            id=uuid4(),
            user_id=user_id,
            token_hash=hash_session_token("phase54-test-session"),
            expires_at=datetime.now(UTC),
        ),
    )
    app.dependency_overrides[get_credit_control_service] = MissingCustomerCreditService
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get(f"/api/v1/finance/credit-control/customers/{uuid4()}/terms")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert response.headers[REQUEST_ID_HEADER]
