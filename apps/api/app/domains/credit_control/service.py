from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, func, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.credit_control.models import (
    CreditOrderOverride,
    CustomerCreditHold,
    ReceivableContactAttempt,
    ReceivableGracePeriod,
)
from app.domains.orders.models import OrderStatus, SalesOrder
from app.domains.pharmacies.models import Pharmacy
from app.domains.receivables.models import Invoice, InvoiceStatus, PaymentAllocation
from app.domains.tenants.models import Tenant
from app.services.audit import AuditService

ZERO = Decimal("0.00")


def aging_state(due_date: date, outstanding: Decimal, as_of: date) -> tuple[str, int, str]:
    """Return stable read-time state, days overdue, and aging bucket."""
    if outstanding <= ZERO:
        return "paid", 0, "current"
    days = max((as_of - due_date).days, 0)
    state = "overdue" if due_date < as_of else "due" if due_date == as_of else "not_due"
    bucket = (
        "current"
        if days == 0
        else "1_30"
        if days <= 30
        else "31_60"
        if days <= 60
        else "61_90"
        if days <= 90
        else "90_plus"
    )
    return state, days, bucket


def collection_state(state: str, grace_until: date | None, as_of: date) -> str:
    if state != "overdue" or grace_until is None:
        return state
    return "grace_period" if grace_until >= as_of else "escalation_review"


class CreditControlNotFound(Exception):
    pass


class CreditControlConflict(Exception):
    pass


class CreditControlValidation(Exception):
    pass


@dataclass(frozen=True, slots=True)
class EffectiveTerms:
    payment_term_days: int
    grace_period_days: int
    payment_terms_enabled: bool
    source: str
    credit_limit: Decimal | None = None


#: An order holds the customer's money from confirmation until it is
#: invoiced: after that the invoice carries it.
EXPOSED_ORDER_STATUSES = (
    OrderStatus.CONFIRMED.value,
    OrderStatus.PREPARING.value,
    OrderStatus.PARTIALLY_FULFILLED.value,
    OrderStatus.READY.value,
    OrderStatus.DISPATCHED.value,
    OrderStatus.DELIVERED.value,
)


async def customer_exposure(
    session: AsyncSession,
    tenant_id: UUID,
    pharmacy_id: UUID,
    *,
    exclude_order_id: UUID | None = None,
) -> Decimal:
    """What this customer owes or has committed to, before the order in hand.

    Open invoices count for what is left unpaid on them. Orders count in
    full from confirmation until an invoice exists for them, so ten orders
    confirmed on the same morning cannot each pass the limit on their own.
    Credit notes are not netted off, matching the receivables screen.
    """
    paid = (
        select(func.coalesce(func.sum(PaymentAllocation.amount), ZERO))
        .where(
            PaymentAllocation.tenant_id == Invoice.tenant_id,
            PaymentAllocation.invoice_id == Invoice.id,
        )
        .correlate(Invoice)
        .scalar_subquery()
    )
    invoiced = await session.scalar(
        select(
            func.coalesce(func.sum(func.greatest(Invoice.grand_total - paid, ZERO)), ZERO)
        ).where(
            Invoice.tenant_id == tenant_id,
            Invoice.pharmacy_id == pharmacy_id,
            Invoice.status.in_((InvoiceStatus.ISSUED.value, InvoiceStatus.PARTIALLY_PAID.value)),
        )
    )
    has_invoice = (
        select(Invoice.id)
        .where(
            Invoice.tenant_id == SalesOrder.tenant_id,
            Invoice.order_id == SalesOrder.id,
            Invoice.status != InvoiceStatus.VOID.value,
        )
        .correlate(SalesOrder)
        .exists()
    )
    uninvoiced = await session.scalar(
        select(func.coalesce(func.sum(SalesOrder.grand_total), ZERO)).where(
            SalesOrder.tenant_id == tenant_id,
            SalesOrder.pharmacy_id == pharmacy_id,
            SalesOrder.id != exclude_order_id if exclude_order_id else true(),
            SalesOrder.status.in_(EXPOSED_ORDER_STATUSES),
            ~has_invoice,
        )
    )
    return Decimal(invoiced or ZERO) + Decimal(uninvoiced or ZERO)


class CreditControlService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        actor_user_id: UUID,
        request_id: str,
        permissions: frozenset[str] = frozenset(),
    ):
        self.session = session
        self.actor_user_id = actor_user_id
        self.request_id = request_id
        self.permissions = permissions
        self.audit = AuditService(session)

    async def terms(self, tenant_id: UUID, pharmacy_id: UUID | None = None) -> EffectiveTerms:
        tenant = await self.session.scalar(select(Tenant).where(Tenant.id == tenant_id))
        if tenant is None:
            raise CreditControlNotFound
        if pharmacy_id is None:
            return EffectiveTerms(
                tenant.default_payment_term_days,
                tenant.default_grace_period_days,
                tenant.payment_terms_enabled,
                "tenant",
            )
        pharmacy = await self.session.scalar(
            select(Pharmacy).where(Pharmacy.tenant_id == tenant_id, Pharmacy.id == pharmacy_id)
        )
        if pharmacy is None:
            raise CreditControlNotFound
        return EffectiveTerms(
            pharmacy.payment_term_days
            if pharmacy.payment_term_days is not None
            else tenant.default_payment_term_days,
            pharmacy.grace_period_days
            if pharmacy.grace_period_days is not None
            else tenant.default_grace_period_days,
            pharmacy.payment_terms_enabled
            if pharmacy.payment_terms_enabled is not None
            else tenant.payment_terms_enabled,
            "customer"
            if any(
                value is not None
                for value in (
                    pharmacy.payment_term_days,
                    pharmacy.grace_period_days,
                    pharmacy.payment_terms_enabled,
                )
            )
            else "tenant",
            pharmacy.credit_limit,
        )

    async def update_terms(
        self, tenant_id: UUID, data, pharmacy_id: UUID | None = None
    ) -> EffectiveTerms:
        if pharmacy_id is None:
            target = await self.session.scalar(
                select(Tenant).where(Tenant.id == tenant_id).with_for_update()
            )
        else:
            target = await self.session.scalar(
                select(Pharmacy)
                .where(Pharmacy.tenant_id == tenant_id, Pharmacy.id == pharmacy_id)
                .with_for_update()
            )
        if target is None:
            raise CreditControlNotFound
        for field in ("payment_term_days", "grace_period_days", "payment_terms_enabled"):
            if getattr(data, field) is not None:
                setattr(target, field, getattr(data, field))
        if "credit_limit" in data.model_fields_set:
            if pharmacy_id is None:
                raise CreditControlValidation("A credit limit is set per customer.")
            if target.credit_limit != data.credit_limit:
                target.credit_limit = data.credit_limit
                await self.session.flush()
                await self.audit.record_event(
                    tenant_id=tenant_id,
                    actor_user_id=self.actor_user_id,
                    action_code=AuditActionCode.COMMERCIAL_CREDIT_LIMIT_CHANGED,
                    target_type="pharmacy",
                    target_id=target.id,
                    request_id=self.request_id,
                )
        await self.session.flush()
        return await self.terms(tenant_id, pharmacy_id)

    async def _invoice_finance(self, tenant_id: UUID, invoice_id: UUID):
        invoice = await self.session.scalar(
            select(Invoice)
            .where(Invoice.tenant_id == tenant_id, Invoice.id == invoice_id)
            .with_for_update()
        )
        if (
            invoice is None
            or invoice.pharmacy_id is None
            or invoice.status in (InvoiceStatus.DRAFT.value, InvoiceStatus.VOID.value)
        ):
            raise CreditControlNotFound
        paid = (
            await self.session.scalar(
                select(func.coalesce(func.sum(PaymentAllocation.amount), ZERO)).where(
                    PaymentAllocation.tenant_id == tenant_id,
                    PaymentAllocation.invoice_id == invoice_id,
                )
            )
            or ZERO
        )
        return invoice, paid, invoice.grand_total - paid

    async def list_receivables(
        self, tenant_id: UUID, *, page: int, page_size: int, as_of: date | None = None
    ) -> tuple[list[dict], int]:
        as_of = as_of or date.today()
        rows = (
            await self.session.execute(
                select(Invoice, Pharmacy)
                .join(
                    Pharmacy,
                    and_(
                        Pharmacy.tenant_id == Invoice.tenant_id, Pharmacy.id == Invoice.pharmacy_id
                    ),
                )
                .where(
                    Invoice.tenant_id == tenant_id,
                    Invoice.status.not_in([InvoiceStatus.DRAFT.value, InvoiceStatus.VOID.value]),
                )
                .order_by(Invoice.due_date, Invoice.id)
            )
        ).all()
        result = []
        for invoice, pharmacy in rows:
            paid = (
                await self.session.scalar(
                    select(func.coalesce(func.sum(PaymentAllocation.amount), ZERO)).where(
                        PaymentAllocation.tenant_id == tenant_id,
                        PaymentAllocation.invoice_id == invoice.id,
                    )
                )
                or ZERO
            )
            outstanding = max(invoice.grand_total - paid, ZERO)
            state, days, bucket = aging_state(invoice.due_date, outstanding, as_of)
            grace = await self.session.scalar(
                select(ReceivableGracePeriod)
                .where(
                    ReceivableGracePeriod.tenant_id == tenant_id,
                    ReceivableGracePeriod.invoice_id == invoice.id,
                )
                .order_by(ReceivableGracePeriod.grace_until.desc())
                .limit(1)
            )
            hold = await self.active_hold(tenant_id, pharmacy.id)
            state = collection_state(state, grace.grace_until if grace else None, as_of)
            result.append(
                {
                    "invoice_id": invoice.id,
                    "invoice_number": invoice.invoice_number,
                    "pharmacy_id": pharmacy.id,
                    "pharmacy_name": pharmacy.trade_name or pharmacy.legal_name,
                    "currency_code": invoice.currency_code,
                    "grand_total": invoice.grand_total,
                    "amount_paid": paid,
                    "outstanding": outstanding,
                    "due_date": invoice.due_date,
                    "status": invoice.status,
                    "days_overdue": days,
                    "aging_bucket": bucket,
                    "state": state,
                    "active_grace_until": grace.grace_until
                    if grace and grace.grace_until >= as_of
                    else None,
                    "hold_active": hold is not None,
                    "hold_eligible_for_review": hold is not None and outstanding <= ZERO,
                }
            )
        total = len(result)
        return result[(page - 1) * page_size : page * page_size], total

    async def summary(self, tenant_id: UUID, as_of: date | None = None) -> dict:
        items, _ = await self.list_receivables(tenant_id, page=1, page_size=10000, as_of=as_of)
        return {
            "currency_code": await self.session.scalar(
                select(Tenant.default_currency_code).where(Tenant.id == tenant_id)
            )
            or "",
            "outstanding": sum((i["outstanding"] for i in items), ZERO),
            "overdue": sum(
                (i["outstanding"] for i in items if i["state"] in {"overdue", "escalation_review"}),
                ZERO,
            ),
            "grace_amount": sum(
                (i["outstanding"] for i in items if i["state"] == "grace_period"), ZERO
            ),
            "customers_on_hold": len({i["pharmacy_id"] for i in items if i["hold_active"]}),
            "open_invoice_count": sum(1 for i in items if i["outstanding"] > ZERO),
        }

    async def active_hold(self, tenant_id: UUID, pharmacy_id: UUID) -> CustomerCreditHold | None:
        return await self.session.scalar(
            select(CustomerCreditHold).where(
                CustomerCreditHold.tenant_id == tenant_id,
                CustomerCreditHold.pharmacy_id == pharmacy_id,
                CustomerCreditHold.status == "active",
            )
        )

    async def list_holds(self, tenant_id: UUID) -> list[CustomerCreditHold]:
        result = await self.session.execute(
            select(CustomerCreditHold)
            .where(CustomerCreditHold.tenant_id == tenant_id)
            .order_by(CustomerCreditHold.created_at.desc())
        )
        return list(result.scalars())

    async def list_contacts(
        self, tenant_id: UUID, pharmacy_id: UUID | None = None
    ) -> list[ReceivableContactAttempt]:
        statement = select(ReceivableContactAttempt).where(
            ReceivableContactAttempt.tenant_id == tenant_id
        )
        if pharmacy_id is not None:
            statement = statement.where(ReceivableContactAttempt.pharmacy_id == pharmacy_id)
        result = await self.session.execute(
            statement.order_by(ReceivableContactAttempt.created_at.desc())
        )
        return list(result.scalars())

    async def list_grace(
        self, tenant_id: UUID, invoice_id: UUID | None = None
    ) -> list[ReceivableGracePeriod]:
        statement = select(ReceivableGracePeriod).where(
            ReceivableGracePeriod.tenant_id == tenant_id
        )
        if invoice_id is not None:
            statement = statement.where(ReceivableGracePeriod.invoice_id == invoice_id)
        result = await self.session.execute(
            statement.order_by(ReceivableGracePeriod.grace_until.desc())
        )
        return list(result.scalars())

    async def contact(self, tenant_id: UUID, data):
        pharmacy = await self.session.scalar(
            select(Pharmacy).where(Pharmacy.tenant_id == tenant_id, Pharmacy.id == data.pharmacy_id)
        )
        if pharmacy is None:
            raise CreditControlNotFound
        if data.invoice_id:
            invoice, _, _ = await self._invoice_finance(tenant_id, data.invoice_id)
            if invoice.pharmacy_id != data.pharmacy_id:
                raise CreditControlValidation("Invoice does not belong to this customer.")
        if data.channel not in {"phone", "email", "in_person", "other"}:
            raise CreditControlValidation("Unsupported contact channel.")
        row = ReceivableContactAttempt(
            tenant_id=tenant_id,
            pharmacy_id=data.pharmacy_id,
            invoice_id=data.invoice_id,
            actor_user_id=self.actor_user_id,
            channel=data.channel,
            outcome=data.outcome,
            notes=data.notes,
            promised_payment_date=data.promised_payment_date,
        )
        self.session.add(row)
        await self.session.flush()
        await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=AuditActionCode.CREDIT_CONTACT_RECORDED,
            target_type="receivable_contact_attempt",
            target_id=row.id,
            request_id=self.request_id,
        )
        return row

    async def grant_grace(self, tenant_id: UUID, data):
        invoice, _, outstanding = await self._invoice_finance(tenant_id, data.invoice_id)
        if invoice.due_date >= date.today() or outstanding <= ZERO:
            raise CreditControlConflict(
                "Grace is available only for an overdue outstanding invoice."
            )
        contact = await self.session.scalar(
            select(ReceivableContactAttempt).where(
                ReceivableContactAttempt.tenant_id == tenant_id,
                ReceivableContactAttempt.id == data.contact_attempt_id,
                ReceivableContactAttempt.invoice_id == invoice.id,
            )
        )
        if contact is None:
            raise CreditControlValidation("A matching contact attempt is required.")
        existing = await self.session.scalar(
            select(ReceivableGracePeriod)
            .where(
                ReceivableGracePeriod.tenant_id == tenant_id,
                ReceivableGracePeriod.invoice_id == invoice.id,
            )
            .order_by(ReceivableGracePeriod.grace_until.desc())
            .limit(1)
        )
        if (
            existing
            and existing.grace_until >= date.today()
            and "finance.credit_control.grace_extend" not in self.permissions
        ):
            raise CreditControlConflict("An active grace period already exists.")
        days = (
            data.grace_days
            if data.grace_days is not None
            else (await self.terms(tenant_id, invoice.pharmacy_id)).grace_period_days
        )
        row = ReceivableGracePeriod(
            tenant_id=tenant_id,
            pharmacy_id=invoice.pharmacy_id,
            invoice_id=invoice.id,
            contact_attempt_id=contact.id,
            granted_by=self.actor_user_id,
            granted_at=utc_now(),
            grace_days_snapshot=days,
            grace_until=date.today().fromordinal(date.today().toordinal() + days),
            reason=data.reason,
            is_extension=existing is not None,
        )
        self.session.add(row)
        await self.session.flush()
        await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=AuditActionCode.CREDIT_GRACE_GRANTED,
            target_type="receivable_grace_period",
            target_id=row.id,
            request_id=self.request_id,
        )
        return row

    async def place_hold(self, tenant_id: UUID, data):
        pharmacy = await self.session.scalar(
            select(Pharmacy)
            .where(Pharmacy.tenant_id == tenant_id, Pharmacy.id == data.pharmacy_id)
            .with_for_update()
        )
        if pharmacy is None:
            raise CreditControlNotFound
        if await self.active_hold(tenant_id, data.pharmacy_id):
            raise CreditControlConflict("Customer already has an active credit hold.")
        if data.reason == "other" and not data.notes:
            raise CreditControlValidation("A note is required for this hold reason.")
        row = CustomerCreditHold(
            tenant_id=tenant_id,
            pharmacy_id=data.pharmacy_id,
            reason=data.reason,
            notes=data.notes,
            effective_at=utc_now(),
            placed_by=self.actor_user_id,
        )
        self.session.add(row)
        await self.session.flush()
        await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=AuditActionCode.CREDIT_HOLD_PLACED,
            target_type="customer_credit_hold",
            target_id=row.id,
            request_id=self.request_id,
        )
        return row

    async def release_hold(self, tenant_id: UUID, hold_id: UUID, reason: str):
        row = await self.session.scalar(
            select(CustomerCreditHold)
            .where(CustomerCreditHold.tenant_id == tenant_id, CustomerCreditHold.id == hold_id)
            .with_for_update()
        )
        if row is None:
            raise CreditControlNotFound
        if row.status != "active":
            raise CreditControlConflict("Credit hold is already released.")
        row.status = "released"
        row.released_at = utc_now()
        row.released_by = self.actor_user_id
        row.release_reason = reason
        await self.session.flush()
        await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=AuditActionCode.CREDIT_HOLD_RELEASED,
            target_type="customer_credit_hold",
            target_id=row.id,
            request_id=self.request_id,
        )
        return row

    async def override_order(self, tenant_id: UUID, order_id: UUID, data):
        order = await self.session.scalar(
            select(SalesOrder)
            .where(SalesOrder.tenant_id == tenant_id, SalesOrder.id == order_id)
            .with_for_update()
        )
        if order is None or order.pharmacy_id is None:
            raise CreditControlNotFound
        await self.session.scalar(
            select(Pharmacy)
            .where(Pharmacy.tenant_id == tenant_id, Pharmacy.id == order.pharmacy_id)
            .with_for_update()
        )
        if await self.active_hold(tenant_id, order.pharmacy_id) is None:
            raise CreditControlConflict("This customer is not on credit hold.")
        existing = await self.session.scalar(
            select(CreditOrderOverride).where(
                CreditOrderOverride.tenant_id == tenant_id, CreditOrderOverride.order_id == order_id
            )
        )
        if existing:
            if existing.idempotency_key == data.idempotency_key:
                return existing
            raise CreditControlConflict("An override already exists for this order.")
        row = CreditOrderOverride(
            tenant_id=tenant_id,
            order_id=order_id,
            pharmacy_id=order.pharmacy_id,
            actor_user_id=self.actor_user_id,
            reason=data.reason,
            idempotency_key=data.idempotency_key,
        )
        self.session.add(row)
        await self.session.flush()
        await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=AuditActionCode.CREDIT_ORDER_OVERRIDDEN,
            target_type="sales_order",
            target_id=order_id,
            request_id=self.request_id,
        )
        return row

    async def is_order_blocked(self, tenant_id: UUID, order_id: UUID, pharmacy_id: UUID) -> bool:
        hold = await self.active_hold(tenant_id, pharmacy_id)
        override = await self.session.scalar(
            select(CreditOrderOverride.id).where(
                CreditOrderOverride.tenant_id == tenant_id, CreditOrderOverride.order_id == order_id
            )
        )
        return hold is not None and override is None
