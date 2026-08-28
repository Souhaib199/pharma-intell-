"""add institutional commercial ordering and shared customer ownership"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0024_institutional_commercial_completion"
down_revision: str | None = "13f7d7c0244b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CUSTOMER_OWNER_CHECK = (
    "(pharmacy_id is not null and customer_workspace_id is null) or "
    "(pharmacy_id is null and customer_workspace_id is not null)"
)
ORDER_STATUS_CHECK = (
    "status in ('draft', 'submitted', 'confirmed', 'preparing', 'partially_fulfilled', "
    "'ready', 'dispatched', 'delivered', 'cancelled')"
)


def _uuid(name: str, nullable: bool = False) -> sa.Column:
    return sa.Column(name, postgresql.UUID(as_uuid=True), nullable=nullable)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    ]


def _scope_fk(name: str, target: str, *, ondelete: str = "CASCADE") -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["tenant_id", name],
        ["customer_workspaces.tenant_id", "customer_workspaces.id"],
        name=f"fk_{target}_workspace",
        ondelete=ondelete,
    )


def upgrade() -> None:
    for table in ("sales_orders", "deliveries", "invoices", "payments"):
        op.add_column(table, _uuid("customer_workspace_id", nullable=True))
        op.create_foreign_key(
            f"fk_{table}_tenant_workspace",
            table,
            "customer_workspaces",
            ["tenant_id", "customer_workspace_id"],
            ["tenant_id", "id"],
            ondelete="RESTRICT",
        )
        op.alter_column(table, "pharmacy_id", nullable=True)

    op.drop_constraint("ck_sales_orders_status", "sales_orders", type_="check")
    op.create_check_constraint(
        "ck_sales_orders_status",
        "sales_orders",
        ORDER_STATUS_CHECK,
    )
    op.create_check_constraint(
        "ck_sales_orders_single_customer_owner",
        "sales_orders",
        CUSTOMER_OWNER_CHECK,
    )
    for table in ("deliveries", "invoices", "payments"):
        op.create_check_constraint(
            f"ck_{table}_single_customer_owner",
            table,
            CUSTOMER_OWNER_CHECK,
        )
    op.add_column("deliveries", _uuid("delivery_destination_id", nullable=True))
    op.drop_constraint("uq_fulfillments_tenant_order", "fulfillments", type_="unique")

    op.create_table(
        "institutional_commercial_accounts",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("workspace_id"),
        sa.Column("account_code", sa.String(40), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column("payment_terms_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("credit_limit", sa.Numeric(18, 2)),
        sa.Column("credit_hold", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("delivery_instructions", sa.String(500)),
        sa.Column("notes", sa.String(500)),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        _scope_fk("workspace_id", "institutional_commercial_accounts"),
        sa.UniqueConstraint(
            "tenant_id", "workspace_id", name="uq_institution_commercial_account_workspace"
        ),
        sa.UniqueConstraint(
            "tenant_id", "account_code", name="uq_institution_commercial_account_code"
        ),
        sa.CheckConstraint(
            "status in ('active', 'suspended')", name="ck_institution_commercial_status"
        ),
        sa.CheckConstraint(
            "payment_terms_days >= 0", name="ck_institution_payment_terms_nonnegative"
        ),
        sa.CheckConstraint(
            "credit_limit is null or credit_limit >= 0", name="ck_institution_credit_nonnegative"
        ),
    )
    op.create_index(
        "ix_institution_commercial_accounts_scope_status",
        "institutional_commercial_accounts",
        ["tenant_id", "workspace_id", "status"],
    )

    op.create_table(
        "institutional_price_lists",
        _uuid("id"),
        _uuid("tenant_id"),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("currency_code", sa.String(3), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("tenant_id", "name", name="uq_institution_price_list_name"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_institution_price_lists_tenant_id"),
        sa.CheckConstraint(
            "currency_code = upper(currency_code) and length(currency_code) = 3",
            name="ck_institution_price_list_currency",
        ),
    )
    op.create_index(
        "ix_institution_price_lists_tenant_active",
        "institutional_price_lists",
        ["tenant_id", "active"],
    )

    op.create_table(
        "institutional_price_list_assignments",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("workspace_id"),
        _uuid("price_list_id"),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_until", sa.Date()),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        _scope_fk("workspace_id", "institutional_price_list_assignments"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "price_list_id"],
            ["institutional_price_lists.tenant_id", "institutional_price_lists.id"],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "valid_until is null or valid_until >= valid_from",
            name="ck_institution_assignment_dates",
        ),
    )
    op.create_index(
        "ix_institution_price_assignments_scope_dates",
        "institutional_price_list_assignments",
        ["tenant_id", "workspace_id", "valid_from", "valid_until"],
    )

    op.create_table(
        "institutional_price_list_items",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("price_list_id"),
        _uuid("product_id"),
        sa.Column("unit_price", sa.Numeric(18, 2), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_until", sa.Date()),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "price_list_id"],
            ["institutional_price_lists.tenant_id", "institutional_price_lists.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"], ["products.tenant_id", "products.id"], ondelete="RESTRICT"
        ),
        sa.CheckConstraint("unit_price >= 0", name="ck_institution_price_list_item_nonnegative"),
        sa.CheckConstraint(
            "valid_until is null or valid_until >= valid_from",
            name="ck_institution_price_item_dates",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "price_list_id",
            "product_id",
            "valid_from",
            name="uq_institution_price_list_item_effective",
        ),
    )
    op.create_index(
        "ix_institution_price_list_items_product_dates",
        "institutional_price_list_items",
        ["tenant_id", "product_id", "valid_from", "valid_until"],
    )

    op.create_table(
        "institutional_customer_prices",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("workspace_id"),
        _uuid("product_id"),
        sa.Column("unit_price", sa.Numeric(18, 2), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_until", sa.Date()),
        sa.Column("contract_reference", sa.String(120)),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        _scope_fk("workspace_id", "institutional_customer_prices"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"], ["products.tenant_id", "products.id"], ondelete="RESTRICT"
        ),
        sa.CheckConstraint("unit_price >= 0", name="ck_institution_customer_price_nonnegative"),
        sa.CheckConstraint(
            "valid_until is null or valid_until >= valid_from",
            name="ck_institution_customer_price_dates",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "workspace_id",
            "product_id",
            "valid_from",
            name="uq_institution_customer_price_effective",
        ),
    )
    op.create_index(
        "ix_institution_customer_prices_scope_product_dates",
        "institutional_customer_prices",
        ["tenant_id", "workspace_id", "product_id", "valid_from", "valid_until"],
    )

    op.create_table(
        "institutional_delivery_destinations",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("workspace_id"),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("address", sa.String(500)),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        _scope_fk("workspace_id", "institutional_delivery_destinations"),
        sa.UniqueConstraint(
            "tenant_id", "workspace_id", "code", name="uq_institution_delivery_destination_code"
        ),
        sa.UniqueConstraint(
            "tenant_id", "id", name="uq_institution_delivery_destination_tenant_id"
        ),
    )
    op.create_index(
        "ix_institution_delivery_destinations_scope_active",
        "institutional_delivery_destinations",
        ["tenant_id", "workspace_id", "active"],
    )
    op.create_foreign_key(
        "fk_deliveries_tenant_institution_destination",
        "deliveries",
        "institutional_delivery_destinations",
        ["tenant_id", "delivery_destination_id"],
        ["tenant_id", "id"],
        ondelete="RESTRICT",
    )

    op.create_table(
        "institutional_order_links",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("workspace_id"),
        _uuid("procurement_request_id"),
        _uuid("order_id"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("id"),
        _scope_fk("workspace_id", "institutional_order_links"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "procurement_request_id"],
            [
                "institution_procurement_requests.tenant_id",
                "institution_procurement_requests.workspace_id",
                "institution_procurement_requests.id",
            ],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["sales_orders.tenant_id", "sales_orders.id"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "tenant_id", "procurement_request_id", name="uq_institutional_order_link_request"
        ),
        sa.UniqueConstraint("tenant_id", "order_id", name="uq_institutional_order_link_order"),
    )
    op.create_index(
        "ix_institutional_order_links_scope",
        "institutional_order_links",
        ["tenant_id", "workspace_id", "created_at"],
    )

    op.create_table(
        "institutional_receipts",
        _uuid("id"),
        _uuid("tenant_id"),
        _uuid("workspace_id"),
        _uuid("fulfillment_line_id"),
        _uuid("inventory_location_id"),
        sa.Column("expected_quantity", sa.Numeric(18, 3), nullable=False),
        sa.Column("received_quantity", sa.Numeric(18, 3), nullable=False),
        sa.Column("damaged_quantity", sa.Numeric(18, 3), nullable=False, server_default="0"),
        sa.Column("status", sa.String(16), nullable=False, server_default="received"),
        sa.Column("note", sa.Text()),
        _uuid("received_by"),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        _scope_fk("workspace_id", "institutional_receipts"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "fulfillment_line_id"],
            ["fulfillment_lines.tenant_id", "fulfillment_lines.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "inventory_location_id"],
            [
                "institution_inventory_locations.tenant_id",
                "institution_inventory_locations.workspace_id",
                "institution_inventory_locations.id",
            ],
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "expected_quantity > 0 and received_quantity > 0",
            name="ck_institution_receipt_quantities",
        ),
        sa.CheckConstraint(
            "damaged_quantity >= 0 and damaged_quantity <= received_quantity",
            name="ck_institution_receipt_damage",
        ),
        sa.UniqueConstraint(
            "tenant_id", "fulfillment_line_id", name="uq_institution_receipt_fulfillment_line"
        ),
    )
    op.create_index(
        "ix_institution_receipts_scope_created",
        "institutional_receipts",
        ["tenant_id", "workspace_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_institution_receipts_scope_created", table_name="institutional_receipts")
    op.drop_table("institutional_receipts")
    op.drop_index("ix_institutional_order_links_scope", table_name="institutional_order_links")
    op.drop_table("institutional_order_links")
    op.drop_index(
        "ix_institution_delivery_destinations_scope_active",
        table_name="institutional_delivery_destinations",
    )
    op.drop_table("institutional_delivery_destinations")
    op.drop_index(
        "ix_institution_customer_prices_scope_product_dates",
        table_name="institutional_customer_prices",
    )
    op.drop_table("institutional_customer_prices")
    op.drop_index(
        "ix_institution_price_list_items_product_dates", table_name="institutional_price_list_items"
    )
    op.drop_table("institutional_price_list_items")
    op.drop_index(
        "ix_institution_price_assignments_scope_dates",
        table_name="institutional_price_list_assignments",
    )
    op.drop_table("institutional_price_list_assignments")
    op.drop_index(
        "ix_institution_price_lists_tenant_active", table_name="institutional_price_lists"
    )
    op.drop_table("institutional_price_lists")
    op.drop_index(
        "ix_institution_commercial_accounts_scope_status",
        table_name="institutional_commercial_accounts",
    )
    op.drop_table("institutional_commercial_accounts")
    op.create_unique_constraint(
        "uq_fulfillments_tenant_order", "fulfillments", ["tenant_id", "order_id"]
    )
    op.drop_constraint(
        "fk_deliveries_tenant_institution_destination", "deliveries", type_="foreignkey"
    )
    op.drop_column("deliveries", "delivery_destination_id")
    for table in ("deliveries", "invoices", "payments", "sales_orders"):
        op.drop_constraint(f"ck_{table}_single_customer_owner", table, type_="check")
    op.drop_constraint("ck_sales_orders_status", "sales_orders", type_="check")
    op.create_check_constraint(
        "ck_sales_orders_status",
        "sales_orders",
        "status in ('draft', 'submitted', 'confirmed', 'cancelled')",
    )
    for table in ("payments", "invoices", "deliveries", "sales_orders"):
        op.drop_constraint(f"fk_{table}_tenant_workspace", table, type_="foreignkey")
        op.drop_column(table, "customer_workspace_id")
        op.alter_column(table, "pharmacy_id", nullable=False)
