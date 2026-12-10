"""Proof of delivery.

`deliver_delivery` used to take nothing but an actor and a timestamp. A
delivery marked delivered with nothing behind it is exactly the dispute
that cannot be won: the pharmacy says eleven boxes were missing, the
driver says they were not, and the system's answer is a boolean.

So a proof carries who signed, in what capacity, what they signed with,
and — the part that actually settles arguments — how many of each lot they
counted. A shortage is then a number the system knows rather than a phone
call two weeks later.

A proof may be raised by the driver on their device or by the pharmacist
confirming receipt in the portal. Both are recorded with their source,
because a proof the customer entered themselves is stronger evidence than
one the driver entered on their behalf, and a reconciliation needs to tell
them apart.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import CreatedAtMixin, IDMixin

#: Who entered the proof. Not who received the goods — that is
#: `received_by_name` — but which side of the door the record came from.
PROOF_SOURCES = ("driver_device", "pharmacy_portal", "order_desk")

#: The capacity the person signing was acting in. A delivery of controlled
#: substances signed for by a cleaner is a finding at inspection, so the
#: capacity is recorded rather than assumed.
RECEIVER_CAPACITIES = ("pharmacist", "pharmacy_employee", "owner", "other")


class DeliveryProof(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "delivery_proofs"
    __table_args__ = (
        # One proof per delivery. A second attempt is an amendment, which
        # means a new delivery attempt, not a quietly overwritten receipt.
        UniqueConstraint("tenant_id", "delivery_id", name="uq_delivery_proofs_delivery"),
        UniqueConstraint("tenant_id", "id", name="uq_delivery_proofs_tenant_id"),
        CheckConstraint(
            "source in ('driver_device', 'pharmacy_portal', 'order_desk')",
            name="ck_delivery_proofs_source",
        ),
        CheckConstraint(
            "received_by_capacity in ('pharmacist', 'pharmacy_employee', 'owner', 'other')",
            name="ck_delivery_proofs_capacity",
        ),
        CheckConstraint(
            "length(trim(received_by_name)) > 0", name="ck_delivery_proofs_name_present"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "delivery_id"],
            ["deliveries.tenant_id", "deliveries.id"],
            name="fk_delivery_proofs_tenant_delivery",
            ondelete="CASCADE",
        ),
        Index("ix_delivery_proofs_tenant_received", "tenant_id", "received_at"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    delivery_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source: Mapped[str] = mapped_column(String(24), nullable=False)
    received_by_name: Mapped[str] = mapped_column(String(160), nullable=False)
    received_by_capacity: Mapped[str] = mapped_column(String(24), nullable=False)
    #: A photographed signature, a scanned bon de livraison, a doorstep
    #: photo. Nullable because a proof with counted lines and a named
    #: receiver is already worth more than none, and refusing to record one
    #: for want of a photo teaches drivers to skip the step.
    signature_document_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    #: What the receiver said, in their words. The place a short delivery or
    #: a broken cold box is first described.
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)


class DeliveryProofLine(IDMixin, CreatedAtMixin, Base):
    """What was counted, lot by lot.

    Expected is copied in rather than joined at read time: it is what the
    driver handed over, and a later change to the fulfilment must not
    rewrite what two people agreed on at the door.
    """

    __tablename__ = "delivery_proof_lines"
    __table_args__ = (
        UniqueConstraint("tenant_id", "proof_id", "batch_id", name="uq_delivery_proof_lines_batch"),
        CheckConstraint("expected_quantity > 0", name="ck_delivery_proof_lines_expected"),
        CheckConstraint("received_quantity >= 0", name="ck_delivery_proof_lines_received"),
        CheckConstraint(
            "received_quantity <= expected_quantity",
            name="ck_delivery_proof_lines_not_over_received",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "proof_id"],
            ["delivery_proofs.tenant_id", "delivery_proofs.id"],
            name="fk_delivery_proof_lines_tenant_proof",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_delivery_proof_lines_tenant_product",
            ondelete="RESTRICT",
        ),
        Index("ix_delivery_proof_lines_proof", "tenant_id", "proof_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    proof_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    batch_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    expected_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    received_quantity: Mapped[int] = mapped_column(Integer, nullable=False)

    @property
    def shortfall(self) -> int:
        return max(self.expected_quantity - self.received_quantity, 0)
