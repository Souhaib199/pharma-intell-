"""add bounded customer credit control and payment term snapshots"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0039_credit_control_receivables"
down_revision: str | None = "0038_supplier_quality_permissions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PERMISSIONS = {
    "finance.receivables.read": "Read finance receivables and aging.",
    "finance.credit_control.read": "Read customer credit-control state.",
    "finance.credit_control.contact": "Record customer payment contacts.",
    "finance.credit_control.grace": "Grant customer payment grace periods.",
    "finance.credit_control.grace_extend": "Extend an existing payment grace period.",
    "finance.credit_control.hold": "Place manual customer credit holds.",
    "finance.credit_control.release": "Release manual customer credit holds.",
    "finance.credit_control.override": "Authorize an order override during a credit hold.",
    "finance.credit_control.terms": "Manage customer and tenant payment terms.",
}


def _uuid(name: str, nullable: bool = False) -> sa.Column:
    return sa.Column(name, postgresql.UUID(as_uuid=True), nullable=nullable)


def _created_at() -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )


def upgrade() -> None:
    for table, column, value in (
        ("tenants", "default_payment_term_days", 45),
        ("tenants", "default_grace_period_days", 10),
    ):
        op.add_column(
            table,
            sa.Column(column, sa.Integer(), nullable=False, server_default=str(value)),
        )
    op.add_column(
        "tenants",
        sa.Column("payment_terms_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    for column in ("payment_term_days", "grace_period_days", "payment_terms_enabled"):
        op.add_column(
            "pharmacies",
            sa.Column(
                column, sa.Boolean() if column.endswith("enabled") else sa.Integer(), nullable=True
            ),
        )
    op.add_column("invoices", sa.Column("payment_term_days_snapshot", sa.Integer(), nullable=True))
    op.execute(
        "UPDATE invoices SET payment_term_days_snapshot = "
        "GREATEST(due_date - issue_date, 0) WHERE issue_date IS NOT NULL"
    )
    op.create_check_constraint(
        "ck_tenants_payment_term_nonnegative", "tenants", "default_payment_term_days >= 0"
    )
    op.create_check_constraint(
        "ck_tenants_grace_period_nonnegative", "tenants", "default_grace_period_days >= 0"
    )
    op.create_check_constraint(
        "ck_pharmacies_payment_term_nonnegative",
        "pharmacies",
        "payment_term_days IS NULL OR payment_term_days >= 0",
    )
    op.create_check_constraint(
        "ck_pharmacies_grace_period_nonnegative",
        "pharmacies",
        "grace_period_days IS NULL OR grace_period_days >= 0",
    )

    op.create_table(
        "receivable_contact_attempts",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("pharmacy_id"),
        _uuid("invoice_id", True),
        _uuid("actor_user_id"),
        sa.Column("channel", sa.String(16), nullable=False),
        sa.Column("outcome", sa.String(120), nullable=False),
        sa.Column("notes", sa.String(1000)),
        sa.Column("promised_payment_date", sa.Date()),
        _created_at(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_contact_attempts_tenant_id_id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "invoice_id"], ["invoices.tenant_id", "invoices.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "actor_user_id"], ["users.tenant_id", "users.id"], ondelete="RESTRICT"
        ),
        sa.CheckConstraint(
            "channel in ('phone', 'email', 'in_person', 'other')", name="ck_contact_attempt_channel"
        ),
    )
    op.create_index(
        "ix_contact_attempts_tenant_pharmacy",
        "receivable_contact_attempts",
        ["tenant_id", "pharmacy_id", "created_at"],
    )
    op.create_index(
        "ix_contact_attempts_tenant_invoice",
        "receivable_contact_attempts",
        ["tenant_id", "invoice_id", "created_at"],
    )
    op.create_table(
        "receivable_grace_periods",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("pharmacy_id"),
        _uuid("invoice_id"),
        _uuid("contact_attempt_id"),
        _uuid("granted_by"),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("grace_days_snapshot", sa.Integer(), nullable=False),
        sa.Column("grace_until", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("is_extension", sa.Boolean(), nullable=False, server_default=sa.false()),
        _created_at(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "invoice_id"], ["invoices.tenant_id", "invoices.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "contact_attempt_id"],
            ["receivable_contact_attempts.tenant_id", "receivable_contact_attempts.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "granted_by"], ["users.tenant_id", "users.id"], ondelete="RESTRICT"
        ),
        sa.CheckConstraint("grace_days_snapshot >= 0", name="ck_grace_days_nonnegative"),
    )
    op.create_index(
        "ix_grace_periods_tenant_invoice",
        "receivable_grace_periods",
        ["tenant_id", "invoice_id", "grace_until"],
    )
    op.create_table(
        "customer_credit_holds",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("pharmacy_id"),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column("reason", sa.String(32), nullable=False),
        sa.Column("notes", sa.String(1000)),
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        _uuid("placed_by"),
        sa.Column("released_at", sa.DateTime(timezone=True)),
        _uuid("released_by", True),
        sa.Column("release_reason", sa.String(500)),
        _created_at(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "placed_by"], ["users.tenant_id", "users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "released_by"], ["users.tenant_id", "users.id"], ondelete="RESTRICT"
        ),
        sa.CheckConstraint(
            "status in ('active', 'released')", name="ck_customer_credit_hold_status"
        ),
        sa.CheckConstraint(
            "reason in ('overdue_payment', 'manual_finance_review', 'credit_limit_review', "
            "'commercial_review', 'other')",
            name="ck_customer_credit_hold_reason",
        ),
    )
    op.create_index(
        "ix_credit_holds_tenant_pharmacy", "customer_credit_holds", ["tenant_id", "pharmacy_id"]
    )
    op.create_index(
        "uq_credit_holds_active",
        "customer_credit_holds",
        ["tenant_id", "pharmacy_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "credit_order_overrides",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("order_id"),
        _uuid("pharmacy_id"),
        _uuid("actor_user_id"),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        _created_at(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["sales_orders.tenant_id", "sales_orders.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "actor_user_id"], ["users.tenant_id", "users.id"], ondelete="RESTRICT"
        ),
        sa.UniqueConstraint("tenant_id", "order_id", name="uq_credit_order_override_order"),
        sa.UniqueConstraint(
            "tenant_id", "idempotency_key", name="uq_credit_order_override_idempotency"
        ),
    )

    for code, description in PERMISSIONS.items():
        op.execute(
            sa.text(
                "INSERT INTO permissions (id, code, description) VALUES "
                "(gen_random_uuid(), :code, :description) ON CONFLICT (code) "
                "DO UPDATE SET description = EXCLUDED.description"
            ).bindparams(code=code, description=description)
        )
        op.execute(
            sa.text(
                "INSERT INTO role_permissions (role_id, permission_id) "
                "SELECT roles.id, permissions.id FROM roles CROSS JOIN permissions "
                "WHERE roles.key = 'tenant_admin' AND permissions.code = :code "
                "ON CONFLICT DO NOTHING"
            ).bindparams(code=code)
        )


def downgrade() -> None:
    for code in PERMISSIONS:
        op.execute(
            sa.text(
                "DELETE FROM role_permissions WHERE permission_id IN "
                "(SELECT id FROM permissions WHERE code = :code)"
            ).bindparams(code=code)
        )
        op.execute(sa.text("DELETE FROM permissions WHERE code = :code").bindparams(code=code))
    op.drop_table("credit_order_overrides")
    op.drop_index("uq_credit_holds_active", table_name="customer_credit_holds")
    op.drop_table("customer_credit_holds")
    op.drop_index("ix_grace_periods_tenant_invoice", table_name="receivable_grace_periods")
    op.drop_table("receivable_grace_periods")
    op.drop_index("ix_contact_attempts_tenant_invoice", table_name="receivable_contact_attempts")
    op.drop_index("ix_contact_attempts_tenant_pharmacy", table_name="receivable_contact_attempts")
    op.drop_table("receivable_contact_attempts")
    op.drop_column("invoices", "payment_term_days_snapshot")
    op.drop_column("pharmacies", "payment_terms_enabled")
    op.drop_column("pharmacies", "grace_period_days")
    op.drop_column("pharmacies", "payment_term_days")
    op.drop_column("tenants", "payment_terms_enabled")
    op.drop_column("tenants", "default_grace_period_days")
    op.drop_column("tenants", "default_payment_term_days")
