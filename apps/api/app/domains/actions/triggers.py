"""The trigger catalogue.

Each entry answers four questions the moment a condition is detected: who
owns it, how urgent it is, how long they have, and what has to be attached
before it can be closed.

Keeping this as data rather than scattered `if` statements means the SLA
table can be shown to the people who have to meet it, and changed without
touching detection code.
"""

from dataclasses import dataclass
from enum import StrEnum


class ActionTrigger(StrEnum):
    # quality
    BATCH_UNRELEASED_IN_SELLABLE_LOCATION = "quality.batch_unreleased_in_sellable_location"
    CERTIFICATE_MISSING = "quality.certificate_missing"
    CERTIFICATE_EXPIRED = "quality.certificate_expired"
    TEMPERATURE_EXCURSION = "quality.temperature_excursion"
    STORAGE_CONDITION_MISMATCH = "quality.storage_condition_mismatch"

    # receiving and stock
    RECEIPT_MISMATCH = "receiving.invoice_order_receipt_mismatch"
    STOCK_COUNT_VARIANCE = "inventory.stock_count_variance"
    NEAR_EXPIRY_AT_RISK = "inventory.near_expiry_at_risk"
    REORDER_POINT_BREACHED = "inventory.reorder_point_breached"
    ESSENTIAL_COVERAGE_BELOW_OBLIGATION = "inventory.essential_coverage_below_obligation"
    PUTAWAY_INCOMPLETE = "inventory.putaway_incomplete"
    RESERVATION_EXPIRED = "orders.reservation_expired"
    EXPIRED_STOCK_ON_HAND = "inventory.expired_stock_on_hand"

    # commerce and finance
    CREDIT_LIMIT_EXCEEDED = "finance.credit_limit_exceeded"
    PAYMENT_OVERDUE = "finance.payment_overdue"
    DELIVERY_FAILED = "logistics.delivery_failed"
    DELIVERY_SHORT_RECEIVED = "logistics.delivery_short_received"

    # the house's own papers
    REGULATORY_DOCUMENT_EXPIRING = "compliance.regulatory_document_expiring"

    # raised by a person rather than detected
    STAFF_REPORTED_ERROR = "desk.staff_reported_error"


@dataclass(frozen=True, slots=True)
class TriggerPolicy:
    role: str
    severity: str
    sla_hours: int
    requires_evidence: bool


#: Notifications are filtered by permission, not by role, so routing an Action
#: to the right inbox means picking the permission that role already holds.
#:
#: This is deliberately reusing the domain read permissions instead of adding
#: `actions.quality.read`-style codes: the owner and the auditor hold every
#: `.read` code, so one notification reaches the role that owns the work *and*
#: the owner, with no fan-out and no duplicate rows. "The admin sees
#: everything" is a property of the permission model rather than something
#: this module has to arrange.
ROLE_NOTIFICATION_PERMISSION: dict[str, str] = {
    "quality_pharmacist": "quality.read",
    "warehouse": "inventory.read",
    "comptable": "finance.receivables.read",
    "order_desk": "orders.read",
    "owner": "audit.read",
}


#: Severity drives the SLA, and the SLA drives the overdue flag that the
#: performance score weighs. These are starting values: section 139 of the
#: build plan lists "SLA targets per action severity" as a business answer
#: still owed, so expect them to change once the warehouse sees them.
TRIGGER_POLICIES: dict[ActionTrigger, TriggerPolicy] = {
    ActionTrigger.BATCH_UNRELEASED_IN_SELLABLE_LOCATION: TriggerPolicy(
        role="quality_pharmacist",
        severity="critical",
        sla_hours=4,
        requires_evidence=True,
    ),
    ActionTrigger.CERTIFICATE_MISSING: TriggerPolicy(
        role="quality_pharmacist", severity="high", sla_hours=24, requires_evidence=True
    ),
    ActionTrigger.CERTIFICATE_EXPIRED: TriggerPolicy(
        role="quality_pharmacist", severity="high", sla_hours=24, requires_evidence=True
    ),
    ActionTrigger.TEMPERATURE_EXCURSION: TriggerPolicy(
        role="quality_pharmacist",
        severity="critical",
        sla_hours=2,
        requires_evidence=True,
    ),
    ActionTrigger.STORAGE_CONDITION_MISMATCH: TriggerPolicy(
        role="warehouse", severity="high", sla_hours=4, requires_evidence=False
    ),
    # Released stock still sitting in quarantine or staging. Not dangerous,
    # but it is stock the business has paid for and cannot sell, which is
    # the most common way a warehouse quietly loses working capital.
    ActionTrigger.PUTAWAY_INCOMPLETE: TriggerPolicy(
        role="warehouse", severity="normal", sla_hours=24, requires_evidence=False
    ),
    # A confirmed order held stock for two days without being picked, and
    # the stock has gone back on sale. The customer still wants the order,
    # so somebody has to re-allocate it or close it.
    ActionTrigger.RESERVATION_EXPIRED: TriggerPolicy(
        role="order_desk", severity="normal", sla_hours=8, requires_evidence=False
    ),
    # Expired stock that is still physically on a pick face. The sale is
    # already blocked by the gate; this is about getting it off the shelf
    # before someone picks it by hand.
    ActionTrigger.EXPIRED_STOCK_ON_HAND: TriggerPolicy(
        role="warehouse", severity="high", sla_hours=24, requires_evidence=True
    ),
    ActionTrigger.RECEIPT_MISMATCH: TriggerPolicy(
        role="comptable", severity="high", sla_hours=48, requires_evidence=True
    ),
    ActionTrigger.STOCK_COUNT_VARIANCE: TriggerPolicy(
        role="warehouse",
        severity="high",
        sla_hours=48,
        requires_evidence=True,
    ),
    ActionTrigger.NEAR_EXPIRY_AT_RISK: TriggerPolicy(
        role="order_desk", severity="normal", sla_hours=72, requires_evidence=False
    ),
    ActionTrigger.REORDER_POINT_BREACHED: TriggerPolicy(
        role="comptable", severity="normal", sla_hours=72, requires_evidence=False
    ),
    ActionTrigger.ESSENTIAL_COVERAGE_BELOW_OBLIGATION: TriggerPolicy(
        # The arrêté of 30 September 2025 requires 30 days of cover on
        # essential products across two thirds of the nomenclature. Falling
        # below it is a licence problem, not a stock problem.
        role="comptable",
        severity="critical",
        sla_hours=24,
        requires_evidence=False,
    ),
    ActionTrigger.CREDIT_LIMIT_EXCEEDED: TriggerPolicy(
        role="comptable", severity="normal", sla_hours=24, requires_evidence=False
    ),
    ActionTrigger.PAYMENT_OVERDUE: TriggerPolicy(
        role="comptable", severity="normal", sla_hours=72, requires_evidence=False
    ),
    ActionTrigger.DELIVERY_FAILED: TriggerPolicy(
        role="order_desk", severity="high", sla_hours=8, requires_evidence=True
    ),
    # A pharmacy counted fewer boxes than went on the van. It goes to the
    # desk because they are the ones the pharmacy will ring, and it needs
    # evidence because the next step is either a credit note or a claim
    # against the driver.
    ActionTrigger.DELIVERY_SHORT_RECEIVED: TriggerPolicy(
        role="order_desk", severity="high", sla_hours=24, requires_evidence=True
    ),
    # A licence or cahier des charges inside the warning period its owner
    # set, or already past its date. Trading without it is the business's
    # problem, not one department's, so it goes to the owner.
    ActionTrigger.REGULATORY_DOCUMENT_EXPIRING: TriggerPolicy(
        role="owner", severity="high", sla_hours=72, requires_evidence=True
    ),
    ActionTrigger.STAFF_REPORTED_ERROR: TriggerPolicy(
        # Routed by category once triaged; the desk owns it until then.
        role="order_desk",
        severity="normal",
        sla_hours=24,
        requires_evidence=False,
    ),
}


def policy_for(trigger: ActionTrigger) -> TriggerPolicy:
    return TRIGGER_POLICIES[trigger]


def notification_permission_for(trigger: ActionTrigger) -> str:
    """The permission that decides whose inbox this Action lands in."""
    return ROLE_NOTIFICATION_PERMISSION[TRIGGER_POLICIES[trigger].role]
