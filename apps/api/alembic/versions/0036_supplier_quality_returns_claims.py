"""add bounded supplier quality returns, shipments, and claims"""

# Long SQL check expressions remain readable as database constraints.
# ruff: noqa: E501

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0036_supplier_quality_returns_claims"
down_revision: str | None = "0035_medicine_recall_traceability"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _uuid(name: str, nullable: bool = False) -> sa.Column:
    return sa.Column(name, postgresql.UUID(as_uuid=True), nullable=nullable)


def _timestamps() -> tuple[sa.Column, sa.Column]:
    return (
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )


def upgrade() -> None:
    op.drop_constraint("ck_stock_movements_type", "stock_movements", type_="check")
    op.create_check_constraint(
        "ck_stock_movements_type",
        "stock_movements",
        "movement_type in ('receipt','adjustment_in','adjustment_out','transfer_in','transfer_out','order_fulfillment','return_receipt','return_restock_out','return_restock_in','supplier_quality_return')",
    )
    op.drop_constraint("ck_stock_movements_location_direction", "stock_movements", type_="check")
    op.create_check_constraint(
        "ck_stock_movements_location_direction",
        "stock_movements",
        "((movement_type in ('receipt','adjustment_in','transfer_in','return_receipt','return_restock_in') and source_location_id is null and destination_location_id is not null) or (movement_type in ('adjustment_out','transfer_out','order_fulfillment','return_restock_out','supplier_quality_return') and source_location_id is not null and destination_location_id is null))",
    )

    op.create_table(
        "supplier_quality_dispositions",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("receipt_line_id"),
        _uuid("inspection_id", True),
        _uuid("product_id"),
        _uuid("batch_id"),
        _uuid("warehouse_id"),
        _uuid("location_id"),
        sa.Column("received_quantity", sa.Integer(), nullable=False),
        sa.Column("accepted_quantity", sa.Integer(), nullable=False),
        sa.Column("rejected_quantity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("rejection_reason", sa.String(32), nullable=True),
        sa.Column("rejection_notes", sa.Text(), nullable=True),
        sa.Column("evidence_reference", sa.String(500), nullable=True),
        sa.Column("original_acquisition_unit_cost", sa.Numeric(18, 2), nullable=True),
        sa.Column("currency_code", sa.String(3), nullable=True),
        _uuid("created_by"),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "receipt_line_id"],
            ["purchase_receipt_lines.tenant_id", "purchase_receipt_lines.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "inspection_id"],
            ["quality_inspections.tenant_id", "quality_inspections.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"], ["products.tenant_id", "products.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "batch_id"], ["batches.tenant_id", "batches.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "warehouse_id"],
            ["warehouses.tenant_id", "warehouses.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "location_id"],
            ["stock_locations.tenant_id", "stock_locations.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by"], ["users.tenant_id", "users.id"], ondelete="RESTRICT"
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_supplier_quality_dispositions_tenant_id"),
        sa.UniqueConstraint(
            "tenant_id", "receipt_line_id", name="uq_supplier_quality_dispositions_receipt_line"
        ),
        sa.CheckConstraint(
            "received_quantity > 0", name="ck_supplier_quality_dispositions_received"
        ),
        sa.CheckConstraint(
            "accepted_quantity >= 0 and rejected_quantity >= 0 and accepted_quantity + rejected_quantity = received_quantity",
            name="ck_supplier_quality_dispositions_reconcile",
        ),
        sa.CheckConstraint(
            "rejected_quantity = 0 or (rejection_reason is not null and (rejection_reason <> 'other' or rejection_notes is not null))",
            name="ck_supplier_quality_dispositions_rejection_reason",
        ),
    )
    op.create_index(
        "ix_supplier_quality_dispositions_tenant_status",
        "supplier_quality_dispositions",
        ["tenant_id", "status"],
    )
    op.create_index(
        "ix_supplier_quality_dispositions_tenant_batch",
        "supplier_quality_dispositions",
        ["tenant_id", "batch_id"],
    )

    op.create_table(
        "supplier_quality_returns",
        _uuid("id"),
        _uuid("tenant_id"),
        sa.Column("reference", sa.String(40), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="draft"),
        _uuid("supplier_id"),
        _uuid("purchase_order_id"),
        _uuid("receipt_id"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("creation_idempotency_key", sa.String(128), nullable=False),
        sa.Column("approval_idempotency_key", sa.String(128), nullable=True),
        sa.Column("supplier_received_idempotency_key", sa.String(128), nullable=True),
        sa.Column("close_idempotency_key", sa.String(128), nullable=True),
        _uuid("created_by"),
        _uuid("approved_by", True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("supplier_received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "supplier_id"],
            ["suppliers.tenant_id", "suppliers.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "purchase_order_id"],
            ["purchase_orders.tenant_id", "purchase_orders.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "receipt_id"],
            ["purchase_receipts.tenant_id", "purchase_receipts.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by"], ["users.tenant_id", "users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "approved_by"], ["users.tenant_id", "users.id"], ondelete="RESTRICT"
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_supplier_quality_returns_tenant_id"),
        sa.UniqueConstraint("tenant_id", "reference", name="uq_supplier_quality_returns_reference"),
        sa.UniqueConstraint(
            "tenant_id",
            "creation_idempotency_key",
            name="uq_supplier_quality_returns_creation_idempotency",
        ),
        sa.CheckConstraint(
            "status in ('draft','under_review','approved','ready_to_return','dispatched','supplier_received','reconciling','closed','cancelled')",
            name="ck_supplier_quality_returns_status",
        ),
    )
    op.create_index(
        "ix_supplier_quality_returns_tenant_status",
        "supplier_quality_returns",
        ["tenant_id", "status"],
    )
    op.create_index(
        "ix_supplier_quality_returns_tenant_supplier",
        "supplier_quality_returns",
        ["tenant_id", "supplier_id"],
    )

    op.create_table(
        "supplier_quality_return_lines",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("return_id"),
        _uuid("disposition_id"),
        _uuid("receipt_line_id"),
        _uuid("product_id"),
        _uuid("batch_id"),
        _uuid("warehouse_id"),
        _uuid("location_id"),
        sa.Column("rejected_quantity", sa.Integer(), nullable=False),
        sa.Column("returned_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rejection_reason", sa.String(32), nullable=False),
        _uuid("inspection_id", True),
        sa.Column("original_acquisition_unit_cost", sa.Numeric(18, 2), nullable=True),
        sa.Column("currency_code", sa.String(3), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "return_id"],
            ["supplier_quality_returns.tenant_id", "supplier_quality_returns.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "disposition_id"],
            ["supplier_quality_dispositions.tenant_id", "supplier_quality_dispositions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "receipt_line_id"],
            ["purchase_receipt_lines.tenant_id", "purchase_receipt_lines.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"], ["products.tenant_id", "products.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "batch_id"], ["batches.tenant_id", "batches.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "warehouse_id"],
            ["warehouses.tenant_id", "warehouses.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "location_id"],
            ["stock_locations.tenant_id", "stock_locations.id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_supplier_quality_return_lines_tenant_id"),
        sa.UniqueConstraint(
            "tenant_id",
            "return_id",
            "disposition_id",
            name="uq_supplier_quality_return_lines_disposition",
        ),
        sa.CheckConstraint(
            "rejected_quantity > 0", name="ck_supplier_quality_return_lines_rejected"
        ),
        sa.CheckConstraint(
            "returned_quantity >= 0 and returned_quantity <= rejected_quantity",
            name="ck_supplier_quality_return_lines_returned",
        ),
    )
    op.create_index(
        "ix_supplier_quality_return_lines_tenant_batch",
        "supplier_quality_return_lines",
        ["tenant_id", "batch_id"],
    )

    op.create_table(
        "supplier_quality_return_shipments",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("return_id"),
        sa.Column("shipment_reference", sa.String(80), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="dispatched"),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        _uuid("created_by"),
        _uuid("received_by", True),
        sa.Column(
            "dispatched_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("supplier_received_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "return_id"],
            ["supplier_quality_returns.tenant_id", "supplier_quality_returns.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by"], ["users.tenant_id", "users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "received_by"], ["users.tenant_id", "users.id"], ondelete="RESTRICT"
        ),
        sa.UniqueConstraint(
            "tenant_id", "id", name="uq_supplier_quality_return_shipments_tenant_id"
        ),
        sa.UniqueConstraint(
            "tenant_id", "idempotency_key", name="uq_supplier_quality_return_shipments_idempotency"
        ),
        sa.CheckConstraint(
            "status in ('dispatched','supplier_received')",
            name="ck_supplier_quality_return_shipments_status",
        ),
    )
    op.create_table(
        "supplier_quality_return_shipment_lines",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("shipment_id"),
        _uuid("return_line_id"),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "shipment_id"],
            ["supplier_quality_return_shipments.tenant_id", "supplier_quality_return_shipments.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "return_line_id"],
            ["supplier_quality_return_lines.tenant_id", "supplier_quality_return_lines.id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "shipment_id",
            "return_line_id",
            name="uq_supplier_quality_return_shipment_lines_line",
        ),
        sa.CheckConstraint(
            "quantity > 0", name="ck_supplier_quality_return_shipment_lines_quantity"
        ),
    )

    op.create_table(
        "supplier_claims",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("return_id"),
        sa.Column("reference", sa.String(40), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="open"),
        sa.Column("claimed_quantity", sa.Integer(), nullable=False),
        sa.Column("claim_value", sa.Numeric(18, 2), nullable=True),
        sa.Column("currency_code", sa.String(3), nullable=True),
        sa.Column("resolution_type", sa.String(24), nullable=True),
        sa.Column("resolution_reference", sa.String(160), nullable=True),
        sa.Column("resolution_notes", sa.Text(), nullable=True),
        sa.Column(
            "replacement_expected_quantity", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column(
            "replacement_received_quantity", sa.Integer(), nullable=False, server_default="0"
        ),
        _uuid("replacement_receipt_id", True),
        _uuid("created_by"),
        _uuid("submitted_by", True),
        _uuid("resolved_by", True),
        sa.Column("submit_idempotency_key", sa.String(128), nullable=True),
        sa.Column("resolution_idempotency_key", sa.String(128), nullable=True),
        sa.Column("replacement_idempotency_key", sa.String(128), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "return_id"],
            ["supplier_quality_returns.tenant_id", "supplier_quality_returns.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by"], ["users.tenant_id", "users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "submitted_by"], ["users.tenant_id", "users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "resolved_by"], ["users.tenant_id", "users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "replacement_receipt_id"],
            ["purchase_receipts.tenant_id", "purchase_receipts.id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "return_id", name="uq_supplier_claims_return"),
        sa.UniqueConstraint("tenant_id", "reference", name="uq_supplier_claims_reference"),
        sa.CheckConstraint(
            "status in ('open','submitted','supplier_acknowledged','under_review','resolution_agreed','resolved','rejected','cancelled')",
            name="ck_supplier_claims_status",
        ),
        sa.CheckConstraint(
            "resolution_type is null or resolution_type in ('credit_note','replacement','refund_external','partial_credit','partial_replacement','other')",
            name="ck_supplier_claims_resolution",
        ),
        sa.CheckConstraint("claimed_quantity > 0", name="ck_supplier_claims_quantity"),
        sa.CheckConstraint(
            "replacement_expected_quantity >= 0 and replacement_received_quantity >= 0 and replacement_received_quantity <= replacement_expected_quantity",
            name="ck_supplier_claims_replacement_quantities",
        ),
    )
    op.create_index("ix_supplier_claims_tenant_status", "supplier_claims", ["tenant_id", "status"])


def downgrade() -> None:
    op.drop_index("ix_supplier_claims_tenant_status", table_name="supplier_claims")
    op.drop_table("supplier_claims")
    op.drop_table("supplier_quality_return_shipment_lines")
    op.drop_table("supplier_quality_return_shipments")
    op.drop_index(
        "ix_supplier_quality_return_lines_tenant_batch", table_name="supplier_quality_return_lines"
    )
    op.drop_table("supplier_quality_return_lines")
    op.drop_index(
        "ix_supplier_quality_returns_tenant_supplier", table_name="supplier_quality_returns"
    )
    op.drop_index(
        "ix_supplier_quality_returns_tenant_status", table_name="supplier_quality_returns"
    )
    op.drop_table("supplier_quality_returns")
    op.drop_index(
        "ix_supplier_quality_dispositions_tenant_batch", table_name="supplier_quality_dispositions"
    )
    op.drop_index(
        "ix_supplier_quality_dispositions_tenant_status", table_name="supplier_quality_dispositions"
    )
    op.drop_table("supplier_quality_dispositions")
    op.drop_constraint("ck_stock_movements_type", "stock_movements", type_="check")
    op.create_check_constraint(
        "ck_stock_movements_type",
        "stock_movements",
        "movement_type in ('receipt','adjustment_in','adjustment_out','transfer_in','transfer_out','order_fulfillment','return_receipt','return_restock_out','return_restock_in')",
    )
    op.drop_constraint("ck_stock_movements_location_direction", "stock_movements", type_="check")
    op.create_check_constraint(
        "ck_stock_movements_location_direction",
        "stock_movements",
        "((movement_type in ('receipt','adjustment_in','transfer_in','return_receipt','return_restock_in') and source_location_id is null and destination_location_id is not null) or (movement_type in ('adjustment_out','transfer_out','order_fulfillment','return_restock_out') and source_location_id is not null and destination_location_id is null))",
    )
