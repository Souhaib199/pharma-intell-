"""extend returns for institutional ownership and add immutable credit notes"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0027_institutional_returns_credit_notes"
down_revision: str | None = "0026_institutional_receipt_idempotency"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _uuid(name: str, nullable: bool = False) -> sa.Column:
    return sa.Column(name, postgresql.UUID(as_uuid=True), nullable=nullable)


def upgrade() -> None:
    op.add_column("customer_returns", _uuid("customer_workspace_id", nullable=True))
    op.add_column("customer_returns", sa.Column("idempotency_key", sa.String(120), nullable=True))
    op.alter_column("customer_returns", "pharmacy_id", nullable=True)
    op.create_foreign_key(
        "fk_customer_returns_tenant_workspace",
        "customer_returns",
        "customer_workspaces",
        ["tenant_id", "customer_workspace_id"],
        ["tenant_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_customer_returns_single_customer_owner",
        "customer_returns",
        "(pharmacy_id is not null and customer_workspace_id is null) or "
        "(pharmacy_id is null and customer_workspace_id is not null)",
    )
    op.create_unique_constraint(
        "uq_customer_returns_workspace_idempotency",
        "customer_returns",
        ["tenant_id", "customer_workspace_id", "idempotency_key"],
    )
    op.create_index(
        "ix_customer_returns_tenant_workspace_status",
        "customer_returns",
        ["tenant_id", "customer_workspace_id", "status"],
    )

    op.add_column("return_lines", _uuid("source_inventory_location_id", nullable=True))
    op.add_column("return_lines", _uuid("source_inventory_batch_id", nullable=True))

    op.add_column("return_receipts", _uuid("institution_workspace_id", nullable=True))
    op.add_column("return_receipts", _uuid("institution_inventory_location_id", nullable=True))
    op.add_column("return_receipts", _uuid("institution_inventory_batch_id", nullable=True))
    op.add_column("return_receipts", sa.Column("idempotency_key", sa.String(120), nullable=True))
    op.create_foreign_key(
        "fk_return_receipts_institution_location",
        "return_receipts",
        "institution_inventory_locations",
        ["tenant_id", "institution_workspace_id", "institution_inventory_location_id"],
        ["tenant_id", "workspace_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_return_receipts_institution_batch",
        "return_receipts",
        "institution_inventory_batches",
        ["tenant_id", "institution_workspace_id", "institution_inventory_batch_id"],
        ["tenant_id", "workspace_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_return_receipts_institution_source",
        "return_receipts",
        "(institution_workspace_id is null and institution_inventory_location_id is null "
        "and institution_inventory_batch_id is null) or "
        "(institution_workspace_id is not null and institution_inventory_location_id is not null "
        "and institution_inventory_batch_id is not null)",
    )
    op.create_unique_constraint(
        "uq_return_receipts_idempotency",
        "return_receipts",
        ["tenant_id", "return_id", "idempotency_key"],
    )

    op.create_table(
        "credit_notes",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("workspace_id"),
        _uuid("invoice_id"),
        _uuid("return_id"),
        sa.Column("credit_note_number", sa.String(32), nullable=False),
        sa.Column("issue_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("currency_code", sa.String(3), nullable=False),
        sa.Column("subtotal", sa.Numeric(18, 2), nullable=False),
        sa.Column("total", sa.Numeric(18, 2), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        _uuid("created_by"),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_credit_notes_workspace",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "invoice_id"],
            ["invoices.tenant_id", "invoices.id"],
            name="fk_credit_notes_invoice",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "return_id"],
            ["customer_returns.tenant_id", "customer_returns.id"],
            name="fk_credit_notes_return",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("status in ('draft', 'issued', 'void')", name="ck_credit_notes_status"),
        sa.CheckConstraint(
            "subtotal >= 0 and total >= 0 and total = subtotal",
            name="ck_credit_notes_totals_nonnegative",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_credit_notes_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "credit_note_number", name="uq_credit_notes_number"),
        sa.UniqueConstraint("tenant_id", "return_id", name="uq_credit_notes_return"),
    )
    op.create_index(
        "ix_credit_notes_tenant_workspace_status",
        "credit_notes",
        ["tenant_id", "workspace_id", "status"],
    )
    op.create_index("ix_credit_notes_tenant_invoice", "credit_notes", ["tenant_id", "invoice_id"])

    op.create_table(
        "credit_note_lines",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("credit_note_id"),
        _uuid("invoice_line_id"),
        _uuid("return_line_id"),
        _uuid("product_id"),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(18, 2), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "credit_note_id"],
            ["credit_notes.tenant_id", "credit_notes.id"],
            name="fk_credit_note_lines_note",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "invoice_line_id"],
            ["invoice_lines.tenant_id", "invoice_lines.id"],
            name="fk_credit_note_lines_invoice_line",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "return_line_id"],
            ["return_lines.tenant_id", "return_lines.id"],
            name="fk_credit_note_lines_return_line",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("quantity > 0", name="ck_credit_note_lines_quantity_positive"),
        sa.CheckConstraint(
            "unit_price >= 0 and amount >= 0 and amount = quantity * unit_price",
            name="ck_credit_note_lines_amounts",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_credit_note_lines_tenant_id_id"),
    )
    op.create_index(
        "ix_credit_note_lines_tenant_note", "credit_note_lines", ["tenant_id", "credit_note_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_credit_note_lines_tenant_note", table_name="credit_note_lines")
    op.drop_table("credit_note_lines")
    op.drop_index("ix_credit_notes_tenant_invoice", table_name="credit_notes")
    op.drop_index("ix_credit_notes_tenant_workspace_status", table_name="credit_notes")
    op.drop_table("credit_notes")
    op.drop_constraint("uq_return_receipts_idempotency", "return_receipts", type_="unique")
    op.drop_constraint("ck_return_receipts_institution_source", "return_receipts", type_="check")
    op.drop_constraint(
        "fk_return_receipts_institution_batch", "return_receipts", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_return_receipts_institution_location", "return_receipts", type_="foreignkey"
    )
    op.drop_column("return_receipts", "idempotency_key")
    op.drop_column("return_receipts", "institution_inventory_batch_id")
    op.drop_column("return_receipts", "institution_inventory_location_id")
    op.drop_column("return_receipts", "institution_workspace_id")
    op.drop_column("return_lines", "source_inventory_batch_id")
    op.drop_column("return_lines", "source_inventory_location_id")
    op.drop_index("ix_customer_returns_tenant_workspace_status", table_name="customer_returns")
    op.drop_constraint(
        "uq_customer_returns_workspace_idempotency", "customer_returns", type_="unique"
    )
    op.drop_constraint(
        "ck_customer_returns_single_customer_owner", "customer_returns", type_="check"
    )
    op.drop_constraint(
        "fk_customer_returns_tenant_workspace", "customer_returns", type_="foreignkey"
    )
    op.alter_column("customer_returns", "pharmacy_id", nullable=False)
    op.drop_column("customer_returns", "idempotency_key")
    op.drop_column("customer_returns", "customer_workspace_id")
