"""a credit limit per customer

The Action Center has had a trigger for a customer going over their credit
limit since it was built, and no customer has ever had a limit to go over.
This adds the figure, per pharmacy, nullable. Null means nobody has set
one; it is deliberately not zero and there is no default, because what a
pharmacy may owe is the comptable's decision for that customer.

Revision ID: 0009_customer_credit_limit
Revises: 0008_notif_pharmacy_only
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009_customer_credit_limit"
down_revision: str | Sequence[str] | None = "0008_notif_pharmacy_only"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("pharmacies", sa.Column("credit_limit", sa.Numeric(18, 2), nullable=True))
    op.create_check_constraint(
        "ck_pharmacies_credit_limit_nonnegative",
        "pharmacies",
        "credit_limit is null or credit_limit >= 0",
    )


def downgrade() -> None:
    op.drop_constraint("ck_pharmacies_credit_limit_nonnegative", "pharmacies", type_="check")
    op.drop_column("pharmacies", "credit_limit")
