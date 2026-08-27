"""add owner hard-delete permissions

Revision ID: 0014_add_owner_delete_permissions
Revises: 0013_expand_audit_action_code_format
Create Date: 2026-08-28

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014_add_owner_delete_permissions"
down_revision: str | None = "0013_expand_audit_action_code_format"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PERMISSIONS = {
    "pharmacies.delete": "Permanently delete unreferenced pharmacies in the current tenant.",
    "products.delete": (
        "Permanently delete unreferenced products and manufacturers in the current tenant."
    ),
    "suppliers.delete": "Permanently delete unreferenced suppliers in the current tenant.",
    "warehouses.delete": (
        "Permanently delete unreferenced warehouses and locations in the current tenant."
    ),
    "pricing.delete": "Permanently delete unreferenced pricing records.",
    "orders.delete": "Permanently delete draft orders without downstream history.",
    "vehicles.delete": "Permanently delete unreferenced fleet vehicles.",
    "purchasing.delete": "Permanently delete draft purchase orders without receiving history.",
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
        op.execute(
            sa.text(
                "INSERT INTO role_permissions (role_id, permission_id) "
                "SELECT roles.id, permissions.id FROM roles CROSS JOIN permissions "
                "WHERE roles.key = 'tenant_admin' AND permissions.code = :code "
                "ON CONFLICT (role_id, permission_id) DO NOTHING"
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
