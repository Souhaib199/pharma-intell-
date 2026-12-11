"""Conditions that become true while nobody is touching anything.

Most triggers fire at the moment someone acts: a release, a put-away, a
delivery proof. Two cannot. A certificate expires on a date, and an invoice
falls overdue on a date, and on that date nobody clicks anything. Without a
sweep the first anyone hears of either is an inspector or an empty bank
account. A lot drifting towards expiry faster than it sells is the same:
nothing happens on the day it crosses the line.

Each sweep is idempotent through the Action's dedupe key, so running it
every night raises one Action per problem, not one per night. A problem that
was closed and is still true when the sweep next runs is reopened, which is
the Action Center's way of saying the fix did not hold.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.actions.service import ActionService
from app.domains.actions.triggers import ActionTrigger
from app.domains.compliance.service import raise_document_actions
from app.domains.credit_control.models import ReceivableGracePeriod
from app.domains.credit_control.service import ZERO, aging_state, collection_state
from app.domains.inventory.destruction import raise_expired_stock_actions
from app.domains.inventory.models import Batch, InventoryBalance
from app.domains.inventory.near_expiry import raise_near_expiry_actions
from app.domains.inventory.reorder import raise_reorder_actions
from app.domains.quality.models import QualityCertificate
from app.domains.receivables.models import Invoice, InvoiceStatus, PaymentAllocation

#: Invoices that can still be owed money. A draft was never sent and a void
#: one was withdrawn; a paid one is the outcome everyone wanted.
OPEN_INVOICE_STATUSES = (InvoiceStatus.ISSUED.value, InvoiceStatus.PARTIALLY_PAID.value)


@dataclass(slots=True)
class SweepCounts:
    certificates_expired: int = 0
    payments_overdue: int = 0
    near_expiry_at_risk: int = 0
    reorder_points_breached: int = 0
    expired_stock_on_hand: int = 0
    documents_expiring: int = 0


async def raise_expired_certificates(
    session: AsyncSession, tenant_id: UUID, actions: ActionService, today: date
) -> int:
    """Raise one Action per lot still in stock whose certificate has lapsed.

    Judged per certificate type: a lot whose analysis certificate expired
    but was replaced by a newer one is fine, and a lot with two different
    papers, one current and one lapsed, still has a lapsed paper. A
    certificate with no expiry date never lapses. Lots with nothing on hand
    are left alone, because there is nothing left to sell or to explain.
    """
    in_stock = (
        select(InventoryBalance.batch_id)
        .where(InventoryBalance.tenant_id == tenant_id)
        .group_by(InventoryBalance.batch_id)
        .having(func.sum(InventoryBalance.quantity) > 0)
    )
    rows = (
        await session.execute(
            select(QualityCertificate, Batch)
            .join(
                Batch,
                (Batch.tenant_id == QualityCertificate.tenant_id)
                & (Batch.id == QualityCertificate.batch_id),
            )
            .where(
                QualityCertificate.tenant_id == tenant_id,
                QualityCertificate.batch_id.in_(in_stock),
            )
        )
    ).all()

    latest: dict[tuple[UUID, str], tuple[QualityCertificate, Batch]] = {}
    for certificate, batch in rows:
        key = (batch.id, certificate.certificate_type)
        held = latest.get(key)
        if held is None or _outlasts(certificate, held[0]):
            latest[key] = (certificate, batch)

    raised = 0
    for (batch_id, certificate_type), (certificate, batch) in latest.items():
        if certificate.expiry_date is None or certificate.expiry_date >= today:
            continue
        result = await actions.raise_action(
            tenant_id=tenant_id,
            trigger=ActionTrigger.CERTIFICATE_EXPIRED,
            dedupe_key=f"certificate-expired:{batch_id}:{certificate_type}",
            title=(
                f"Lot {batch.batch_number} : certificat « {certificate_type} » "
                f"expiré le {certificate.expiry_date.isoformat()}"
            ),
            description=(
                f"Émis par {certificate.issuing_entity}. Le lot est toujours en stock. "
                f"Joindre le certificat renouvelé."
            ),
            source_type="batch",
            source_id=batch_id,
        )
        raised += int(result.created)
    return raised


def _outlasts(candidate: QualityCertificate, held: QualityCertificate) -> bool:
    if held.expiry_date is None:
        return False
    if candidate.expiry_date is None:
        return True
    return candidate.expiry_date > held.expiry_date


async def raise_overdue_payments(
    session: AsyncSession, tenant_id: UUID, actions: ActionService, today: date
) -> int:
    """Raise one Action per invoice past its due date with money still owed.

    Uses the same aging and grace rules as the receivables screen, so an
    invoice the comptable granted grace on is not raised until that grace
    runs out. Nothing here decides what the payment term is: the due date
    was fixed on the invoice when it was issued.
    """
    paid = (
        select(
            PaymentAllocation.invoice_id,
            func.coalesce(func.sum(PaymentAllocation.amount), ZERO).label("paid"),
        )
        .where(PaymentAllocation.tenant_id == tenant_id)
        .group_by(PaymentAllocation.invoice_id)
        .subquery()
    )
    rows = (
        await session.execute(
            select(Invoice, func.coalesce(paid.c.paid, ZERO))
            .outerjoin(paid, paid.c.invoice_id == Invoice.id)
            .where(
                Invoice.tenant_id == tenant_id,
                Invoice.pharmacy_id.is_not(None),
                Invoice.status.in_(OPEN_INVOICE_STATUSES),
                Invoice.due_date < today,
            )
            .order_by(Invoice.due_date, Invoice.id)
        )
    ).all()
    if not rows:
        return 0

    grace_rows = await session.execute(
        select(ReceivableGracePeriod.invoice_id, func.max(ReceivableGracePeriod.grace_until))
        .where(
            ReceivableGracePeriod.tenant_id == tenant_id,
            ReceivableGracePeriod.invoice_id.in_([invoice.id for invoice, _ in rows]),
        )
        .group_by(ReceivableGracePeriod.invoice_id)
    )
    grace_until = dict(grace_rows.tuples().all())

    raised = 0
    for invoice, amount_paid in rows:
        outstanding = max(invoice.grand_total - Decimal(amount_paid), ZERO)
        state, days, _ = aging_state(invoice.due_date, outstanding, today)
        if collection_state(state, grace_until.get(invoice.id), today) == "grace_period":
            continue
        if state != "overdue":
            continue
        result = await actions.raise_action(
            tenant_id=tenant_id,
            trigger=ActionTrigger.PAYMENT_OVERDUE,
            dedupe_key=f"payment-overdue:{invoice.id}",
            title=(
                f"Facture {invoice.invoice_number} ({invoice.pharmacy_name_snapshot}) : "
                f"{outstanding} {invoice.currency_code} impayés depuis {days} jours"
            ),
            description=(
                f"Échéance le {invoice.due_date.isoformat()}. "
                f"Reste dû {outstanding} {invoice.currency_code} sur {invoice.grand_total}."
            ),
            source_type="invoice",
            source_id=invoice.id,
        )
        raised += int(result.created)
    return raised


async def run_detection_sweeps(
    session: AsyncSession, tenant_id: UUID, actions: ActionService, today: date
) -> SweepCounts:
    counts = SweepCounts(
        certificates_expired=await raise_expired_certificates(session, tenant_id, actions, today),
        payments_overdue=await raise_overdue_payments(session, tenant_id, actions, today),
        near_expiry_at_risk=await raise_near_expiry_actions(session, tenant_id, actions, today),
        reorder_points_breached=await raise_reorder_actions(session, tenant_id, actions, today),
        expired_stock_on_hand=await raise_expired_stock_actions(session, tenant_id, actions, today),
        documents_expiring=await raise_document_actions(session, tenant_id, actions, today),
    )
    await session.flush()
    return counts
