"""the three figures the near-expiry check cannot run without

How long a pharmacy needs to sell a box before it expires, how far back
demand is measured, and how close to expiry a lot has to be before anyone
looks at it. None of them has a safe default: each is the pharmacist's or
the owner's call for this business, so they are nullable, and until all
three are set the check says it is not configured instead of guessing.

The shelf time can also be set per product, because a pharmacy moves a
fast-selling analgesic in days and a specialist injectable in months.

Revision ID: 0010_near_expiry_settings
Revises: 0009_customer_credit_limit
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010_near_expiry_settings"
down_revision: str | Sequence[str] | None = "0009_customer_credit_limit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_COLUMNS = (
    ("near_expiry_review_days", "ck_tenants_near_expiry_review_positive", "> 0"),
    ("pharmacy_shelf_days", "ck_tenants_pharmacy_shelf_nonnegative", ">= 0"),
    ("demand_lookback_days", "ck_tenants_demand_lookback_positive", "> 0"),
)


def upgrade() -> None:
    for column, constraint, rule in TENANT_COLUMNS:
        op.add_column("tenants", sa.Column(column, sa.Integer(), nullable=True))
        op.create_check_constraint(constraint, "tenants", f"{column} is null or {column} {rule}")
    op.add_column("products", sa.Column("pharmacy_shelf_days", sa.Integer(), nullable=True))
    op.create_check_constraint(
        "ck_products_pharmacy_shelf_nonnegative",
        "products",
        "pharmacy_shelf_days is null or pharmacy_shelf_days >= 0",
    )


def downgrade() -> None:
    op.drop_constraint("ck_products_pharmacy_shelf_nonnegative", "products", type_="check")
    op.drop_column("products", "pharmacy_shelf_days")
    for column, constraint, _ in reversed(TENANT_COLUMNS):
        op.drop_constraint(constraint, "tenants", type_="check")
        op.drop_column("tenants", column)
