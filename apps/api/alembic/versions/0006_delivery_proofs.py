"""delivery proofs

deliver_delivery took nothing but an actor and a timestamp. A delivery
marked delivered with nothing behind it is the dispute that cannot be won:
the pharmacy says eleven boxes were missing, the driver says they were
not, and the system's answer is a boolean.

A proof records who signed, in what capacity, what they signed with, and
how many of each lot they counted. Expected quantities are copied in
rather than joined at read time, because they are what two people agreed
on at the door and a later change to the fulfilment must not rewrite that.

One proof per delivery: a second attempt is a new delivery, not a quietly
overwritten receipt.

Revision ID: 0006_proofs
Revises: 0005_storage
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006_proofs"
down_revision: str | Sequence[str] | None = "0005_storage"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "delivery_proofs",
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("delivery_id", sa.UUID(), nullable=False),
        sa.Column("source", sa.String(length=24), nullable=False),
        sa.Column("received_by_name", sa.String(length=160), nullable=False),
        sa.Column("received_by_capacity", sa.String(length=24), nullable=False),
        sa.Column("signature_document_id", sa.UUID(), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "received_by_capacity in ('pharmacist', 'pharmacy_employee', 'owner', 'other')",
            name="ck_delivery_proofs_capacity",
        ),
        sa.CheckConstraint(
            "source in ('driver_device', 'pharmacy_portal', 'order_desk')",
            name="ck_delivery_proofs_source",
        ),
        sa.CheckConstraint(
            "length(trim(received_by_name)) > 0", name="ck_delivery_proofs_name_present"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "delivery_id"],
            ["deliveries.tenant_id", "deliveries.id"],
            name="fk_delivery_proofs_tenant_delivery",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "delivery_id", name="uq_delivery_proofs_delivery"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_delivery_proofs_tenant_id"),
    )
    op.create_index(
        "ix_delivery_proofs_tenant_received",
        "delivery_proofs",
        ["tenant_id", "received_at"],
        unique=False,
    )
    op.create_table(
        "delivery_proof_lines",
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("proof_id", sa.UUID(), nullable=False),
        sa.Column("product_id", sa.UUID(), nullable=False),
        sa.Column("batch_id", sa.UUID(), nullable=False),
        sa.Column("expected_quantity", sa.Integer(), nullable=False),
        sa.Column("received_quantity", sa.Integer(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("expected_quantity > 0", name="ck_delivery_proof_lines_expected"),
        sa.CheckConstraint(
            "received_quantity <= expected_quantity",
            name="ck_delivery_proof_lines_not_over_received",
        ),
        sa.CheckConstraint("received_quantity >= 0", name="ck_delivery_proof_lines_received"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_delivery_proof_lines_tenant_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "proof_id"],
            ["delivery_proofs.tenant_id", "delivery_proofs.id"],
            name="fk_delivery_proof_lines_tenant_proof",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id", "proof_id", "batch_id", name="uq_delivery_proof_lines_batch"
        ),
    )
    op.create_index(
        "ix_delivery_proof_lines_proof",
        "delivery_proof_lines",
        ["tenant_id", "proof_id"],
        unique=False,
    )

    for table in ("delivery_proofs", "delivery_proof_lines"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY tenant_isolation ON {table}
            USING (
                tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
                OR current_setting('app.platform_scope', true) = 'on'
            )
            WITH CHECK (
                tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid
                OR current_setting('app.platform_scope', true) = 'on'
            )
            """
        )


def downgrade() -> None:
    op.drop_index("ix_delivery_proof_lines_proof", table_name="delivery_proof_lines")
    op.drop_table("delivery_proof_lines")
    op.drop_index("ix_delivery_proofs_tenant_received", table_name="delivery_proofs")
    op.drop_table("delivery_proofs")
