"""Recording what actually arrived.

The shortfall is the point. A delivery confirmed as a boolean leaves a
short delivery to surface two weeks later as a disputed invoice; a
delivery confirmed lot by lot turns it into a number, raised to the order
desk the moment the driver's device syncs.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.actions.service import ActionService
from app.domains.actions.triggers import ActionTrigger
from app.domains.catalog.models import Product
from app.domains.fulfillment.models import FulfillmentLine
from app.domains.inventory.models import Batch
from app.domains.logistics.models import Delivery, DeliveryStatus
from app.domains.logistics.proof_models import DeliveryProof, DeliveryProofLine


class ProofError(Exception):
    pass


class ProofNotFound(ProofError):
    pass


class ProofConflict(ProofError):
    pass


@dataclass(frozen=True, slots=True)
class CountedLine:
    batch_id: UUID
    received_quantity: int


@dataclass(frozen=True, slots=True)
class ProofRecord:
    proof: DeliveryProof
    lines: list[DeliveryProofLine]

    @property
    def shortfall(self) -> int:
        return sum(line.shortfall for line in self.lines)

    @property
    def accepted_in_full(self) -> bool:
        return self.shortfall == 0


class DeliveryProofService:
    def __init__(
        self,
        session: AsyncSession,
        actor_user_id: UUID | None = None,
        actions: ActionService | None = None,
    ) -> None:
        self.session = session
        self.actor_user_id = actor_user_id
        self.actions = actions or ActionService(session, actor_user_id)

    async def record(
        self,
        tenant_id: UUID,
        delivery_id: UUID,
        *,
        source: str,
        received_by_name: str,
        received_by_capacity: str,
        counted: list[CountedLine],
        signature_document_id: UUID | None = None,
        notes: str | None = None,
        received_at: datetime | None = None,
    ) -> ProofRecord:
        """Attach a proof to a delivery that is out for delivery or done.

        Allowed while the delivery is still dispatched as well as after it
        is marked delivered, because the two happen in either order: a
        driver signs on the doorstep and syncs later, and a pharmacist
        confirms receipt in the portal after the delivery is already closed.
        """
        delivery = await self.session.scalar(
            select(Delivery)
            .where(Delivery.tenant_id == tenant_id, Delivery.id == delivery_id)
            .with_for_update()
        )
        if delivery is None:
            raise ProofNotFound
        if delivery.status not in (
            DeliveryStatus.DISPATCHED.value,
            DeliveryStatus.DELIVERED.value,
        ):
            raise ProofConflict(
                "A proof can only be recorded for a delivery that has left the depot."
            )

        existing = await self.session.scalar(
            select(DeliveryProof).where(
                DeliveryProof.tenant_id == tenant_id, DeliveryProof.delivery_id == delivery_id
            )
        )
        if existing is not None:
            raise ProofConflict(
                "This delivery already has a proof. A further attempt is a new delivery."
            )
        if not received_by_name.strip():
            raise ProofConflict("A proof needs the name of the person who signed.")

        # What the driver handed over, lot by lot, taken from the picked
        # lines rather than from the order: the order says what was wanted,
        # the fulfilment says what went on the van.
        expected = {
            row.batch_id: row
            for row in (
                await self.session.scalars(
                    select(FulfillmentLine).where(
                        FulfillmentLine.tenant_id == tenant_id,
                        FulfillmentLine.fulfillment_id == delivery.fulfillment_id,
                    )
                )
            ).all()
        }
        if not expected:
            raise ProofConflict("This delivery has nothing on it to receive.")

        counts = {item.batch_id: item.received_quantity for item in counted}
        unknown = set(counts) - set(expected)
        if unknown:
            raise ProofConflict("A counted lot is not on this delivery.")

        proof = DeliveryProof(
            tenant_id=tenant_id,
            delivery_id=delivery_id,
            source=source,
            received_by_name=received_by_name.strip(),
            received_by_capacity=received_by_capacity,
            signature_document_id=signature_document_id,
            received_at=received_at or datetime.now(UTC),
            notes=(notes or "").strip() or None,
            recorded_by=self.actor_user_id,
        )
        self.session.add(proof)
        await self.session.flush()

        lines: list[DeliveryProofLine] = []
        for batch_id, picked in expected.items():
            # A lot nobody counted is treated as received in full. The
            # alternative — counting silence as a total shortage — would
            # turn every partially completed form into a fictional dispute.
            received = counts.get(batch_id, picked.quantity)
            if received > picked.quantity:
                raise ProofConflict("More was received than was ever loaded.")
            line = DeliveryProofLine(
                tenant_id=tenant_id,
                proof_id=proof.id,
                product_id=picked.product_id,
                batch_id=batch_id,
                expected_quantity=picked.quantity,
                received_quantity=max(received, 0),
            )
            self.session.add(line)
            lines.append(line)
        await self.session.flush()

        record = ProofRecord(proof=proof, lines=lines)
        if not record.accepted_in_full:
            await self._raise_shortfall(tenant_id, delivery, record)
        return record

    async def get(self, tenant_id: UUID, delivery_id: UUID) -> ProofRecord:
        proof = await self.session.scalar(
            select(DeliveryProof).where(
                DeliveryProof.tenant_id == tenant_id, DeliveryProof.delivery_id == delivery_id
            )
        )
        if proof is None:
            raise ProofNotFound
        lines = list(
            await self.session.scalars(
                select(DeliveryProofLine).where(
                    DeliveryProofLine.tenant_id == tenant_id,
                    DeliveryProofLine.proof_id == proof.id,
                )
            )
        )
        return ProofRecord(proof=proof, lines=lines)

    async def _raise_shortfall(
        self, tenant_id: UUID, delivery: Delivery, record: ProofRecord
    ) -> None:
        """A short delivery is somebody's job before it is an invoice query.

        It goes to the order desk, who are the ones the pharmacy will ring.
        """
        short = [line for line in record.lines if line.shortfall]
        names = await self._product_names(tenant_id, [line.product_id for line in short])
        detail = ", ".join(
            f"{names.get(line.product_id, 'produit')} {line.shortfall}" for line in short
        )
        await self.actions.raise_action(
            tenant_id=tenant_id,
            trigger=ActionTrigger.DELIVERY_SHORT_RECEIVED,
            dedupe_key=f"delivery-short:{delivery.id}",
            title=(
                f"Livraison {delivery.delivery_number} : {record.shortfall} unités "
                f"manquantes à la réception"
            ),
            description=(
                f"Reçu par {record.proof.received_by_name} "
                f"({record.proof.received_by_capacity}). Écart : {detail}."
                + (f" Note : {record.proof.notes}" if record.proof.notes else "")
            ),
            source_type="delivery",
            source_id=delivery.id,
        )

    async def _product_names(self, tenant_id: UUID, product_ids: list[UUID]) -> dict[UUID, str]:
        if not product_ids:
            return {}
        rows = (
            await self.session.execute(
                select(Product.id, Product.commercial_name).where(
                    Product.tenant_id == tenant_id, Product.id.in_(product_ids)
                )
            )
        ).all()
        return {row[0]: row[1] for row in rows}


async def expected_lines(
    session: AsyncSession, tenant_id: UUID, delivery_id: UUID
) -> list[tuple[FulfillmentLine, Batch, Product]]:
    """What is on the van, for the form the driver is about to fill in."""
    delivery = await session.scalar(
        select(Delivery).where(Delivery.tenant_id == tenant_id, Delivery.id == delivery_id)
    )
    if delivery is None:
        raise ProofNotFound
    return [
        tuple(row)
        for row in (
            await session.execute(
                select(FulfillmentLine, Batch, Product)
                .join(
                    Batch,
                    and_(
                        Batch.tenant_id == FulfillmentLine.tenant_id,
                        Batch.id == FulfillmentLine.batch_id,
                    ),
                )
                .join(
                    Product,
                    and_(
                        Product.tenant_id == FulfillmentLine.tenant_id,
                        Product.id == FulfillmentLine.product_id,
                    ),
                )
                .where(
                    FulfillmentLine.tenant_id == tenant_id,
                    FulfillmentLine.fulfillment_id == delivery.fulfillment_id,
                )
            )
        ).all()
    ]
