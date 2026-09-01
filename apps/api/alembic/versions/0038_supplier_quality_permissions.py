"""seed supplier quality return and claim permissions"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0038_supplier_quality_permissions"
down_revision: str | None = "0037_supplier_quality_partial_acceptance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PERMISSIONS = {
    "quality.supplier_return.read": "Read supplier quality returns.",
    "quality.supplier_return.create": "Create bounded supplier quality returns.",
    "quality.supplier_return.review": "Review supplier quality return evidence.",
    "quality.supplier_return.approve": "Approve supplier quality returns before dispatch.",
    "quality.supplier_return.dispatch": "Dispatch approved supplier quality returns.",
    "quality.supplier_claim.read": "Read supplier quality claims.",
    "quality.supplier_claim.create": "Open supplier quality claims.",
    "quality.supplier_claim.manage": "Manage supplier claim acknowledgement and evidence.",
    "quality.supplier_claim.resolve": "Resolve supplier claims and link replacements.",
}


def upgrade() -> None:
    for code, description in PERMISSIONS.items():
        op.execute(
            sa.text(
                "INSERT INTO permissions (id, code, description) "
                "VALUES (gen_random_uuid(), :code, :description) "
                "ON CONFLICT (code) DO UPDATE SET description = EXCLUDED.description"
            ).bindparams(code=code, description=description)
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
