"""What a customer may actually be billed for.

An invoice used to copy the *ordered* quantities straight off the sales
order. Two ways that bills for goods the pharmacy never got:

  * A partial pick. Two hundred ordered, a hundred and fifty on the van,
    two hundred on the invoice.
  * A short delivery. Ninety on the van, seventy-nine counted at the
    door, ninety on the invoice — which is exactly the dispute proof of
    delivery exists to prevent, arriving anyway with the invoice.

So the rule is: bill what was received where a proof says so, bill what
was picked where it does not, and never bill what was merely ordered.
Invoicing before delivery stays legitimate — on forty-five day terms an
invoice often travels with the goods — it just cannot bill more than went
on the van.
"""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.fulfillment.models import Fulfillment, FulfillmentLine, FulfillmentStatus
from app.domains.logistics.models import Delivery, DeliveryStatus
from app.domains.logistics.proof_models import DeliveryProof, DeliveryProofLine


@dataclass(frozen=True, slots=True)
class BillableLine:
    product_id: UUID
    quantity: int
    #: Lots behind the figure, so a query about one line can be answered
    #: without reconstructing the pick from movements.
    batch_ids: tuple[UUID, ...]


@dataclass(frozen=True, slots=True)
class Billable:
    lines: dict[UUID, BillableLine]
    #: True when a proof capped at least one line below what was picked.
    #: The caller notes it on the invoice so a credit note is not needed to
    #: explain a figure that is already correct.
    short_delivered: bool

    def quantity_for(self, product_id: UUID) -> int:
        line = self.lines.get(product_id)
        return line.quantity if line else 0


async def billable_for_order(session: AsyncSession, tenant_id: UUID, order_id: UUID) -> Billable:
    """Billable quantity per product for one order.

    Cancelled fulfilments and cancelled deliveries are excluded: stock that
    came back off the van was never delivered and must not be billed.
    """
    picked_rows = (
        await session.execute(
            select(FulfillmentLine, Fulfillment.id)
            .join(
                Fulfillment,
                and_(
                    Fulfillment.tenant_id == FulfillmentLine.tenant_id,
                    Fulfillment.id == FulfillmentLine.fulfillment_id,
                ),
            )
            .where(
                FulfillmentLine.tenant_id == tenant_id,
                Fulfillment.order_id == order_id,
                Fulfillment.status != FulfillmentStatus.CANCELLED.value,
            )
        )
    ).all()
    if not picked_rows:
        return Billable(lines={}, short_delivered=False)

    # Received counts, keyed by lot, from every proof attached to a live
    # delivery of this order.
    received = {
        row[0]: row[1]
        for row in (
            await session.execute(
                select(DeliveryProofLine.batch_id, DeliveryProofLine.received_quantity)
                .join(
                    DeliveryProof,
                    and_(
                        DeliveryProof.tenant_id == DeliveryProofLine.tenant_id,
                        DeliveryProof.id == DeliveryProofLine.proof_id,
                    ),
                )
                .join(
                    Delivery,
                    and_(
                        Delivery.tenant_id == DeliveryProof.tenant_id,
                        Delivery.id == DeliveryProof.delivery_id,
                    ),
                )
                .where(
                    DeliveryProofLine.tenant_id == tenant_id,
                    Delivery.order_id == order_id,
                    Delivery.status != DeliveryStatus.CANCELLED.value,
                )
            )
        ).all()
    }

    quantities: dict[UUID, int] = defaultdict(int)
    batches: dict[UUID, list[UUID]] = defaultdict(list)
    short = False
    for line, _fulfillment_id in picked_rows:
        # A lot with no proof row has not been counted yet, so the picked
        # figure stands. Treating "not yet counted" as zero would make an
        # invoice raised before delivery always come out empty.
        counted = received.get(line.batch_id, line.quantity)
        billable = min(counted, line.quantity)
        if billable < line.quantity:
            short = True
        quantities[line.product_id] += billable
        batches[line.product_id].append(line.batch_id)

    return Billable(
        lines={
            product_id: BillableLine(
                product_id=product_id,
                quantity=quantity,
                batch_ids=tuple(batches[product_id]),
            )
            for product_id, quantity in quantities.items()
            if quantity > 0
        },
        short_delivered=short,
    )


def line_total(unit_price: Decimal, quantity: int) -> Decimal:
    """Money, rounded once, at the line.

    Rounding per line and summing is what a paper invoice does, so the
    printed lines add up to the printed total. Totalling unrounded products
    and rounding at the end gives a figure a customer cannot reproduce with
    a calculator, which is the kind of discrepancy that stalls a payment.
    """
    return (unit_price * quantity).quantize(Decimal("0.01"))
