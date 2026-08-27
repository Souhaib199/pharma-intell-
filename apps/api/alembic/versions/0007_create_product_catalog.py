"""create tenant-owned pharmaceutical product catalog

Revision ID: 0007_create_product_catalog
Revises: 0006_create_pharmacies
Create Date: 2026-08-27

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0007_create_product_catalog"
down_revision: str | None = "0006_create_pharmacies"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> tuple[sa.Column, sa.Column]:
    return (
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )


def upgrade() -> None:
    op.create_table(
        "manufacturers",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("country_code", sa.String(length=2), server_default="DZ", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        *_timestamps(),
        sa.CheckConstraint("status in ('active', 'inactive')", name="ck_manufacturers_status"),
        sa.CheckConstraint(
            "country_code = upper(country_code) and length(country_code) = 2",
            name="ck_manufacturers_country_code_format",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_manufacturers_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_manufacturers_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "name", name="uq_manufacturers_tenant_id_name"),
    )
    op.create_index("ix_manufacturers_tenant_id", "manufacturers", ["tenant_id"], unique=False)
    op.create_index(
        "ix_manufacturers_tenant_id_status", "manufacturers", ["tenant_id", "status"], unique=False
    )
    op.create_index(
        "ix_manufacturers_tenant_id_name", "manufacturers", ["tenant_id", "name"], unique=False
    )

    op.create_table(
        "suppliers",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("supplier_code", sa.String(length=32), nullable=False),
        sa.Column("legal_name", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=True),
        sa.Column("country_code", sa.String(length=2), server_default="DZ", nullable=False),
        sa.Column("business_phone", sa.String(length=32), nullable=True),
        sa.Column("business_email", sa.String(length=320), nullable=True),
        sa.Column("address", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        *_timestamps(),
        sa.CheckConstraint("status in ('active', 'inactive')", name="ck_suppliers_status"),
        sa.CheckConstraint(
            "country_code = upper(country_code) and length(country_code) = 2",
            name="ck_suppliers_country_code_format",
        ),
        sa.CheckConstraint(
            "supplier_code = upper(supplier_code) and supplier_code ~ '^[A-Z0-9][A-Z0-9-]{2,31}$'",
            name="ck_suppliers_code_format",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_suppliers_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_suppliers_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "supplier_code", name="uq_suppliers_tenant_id_code"),
    )
    op.create_index("ix_suppliers_tenant_id", "suppliers", ["tenant_id"], unique=False)
    op.create_index(
        "ix_suppliers_tenant_id_status", "suppliers", ["tenant_id", "status"], unique=False
    )
    op.create_index(
        "ix_suppliers_tenant_id_name", "suppliers", ["tenant_id", "legal_name"], unique=False
    )

    op.create_table(
        "products",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("manufacturer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("product_code", sa.String(length=64), nullable=False),
        sa.Column("commercial_name", sa.String(length=255), nullable=False),
        sa.Column("generic_name", sa.String(length=255), nullable=True),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("strength", sa.String(length=120), nullable=True),
        sa.Column("dosage_form", sa.String(length=32), nullable=True),
        sa.Column("presentation", sa.String(length=255), nullable=True),
        sa.Column("country_of_manufacture", sa.String(length=2), nullable=True),
        sa.Column("barcode_gtin", sa.String(length=14), nullable=True),
        sa.Column("registration_reference", sa.String(length=120), nullable=True),
        sa.Column("storage_class", sa.String(length=24), server_default="ambient", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "status in ('active', 'inactive', 'discontinued')", name="ck_products_status"
        ),
        sa.CheckConstraint(
            "category in ('medicine', 'medical_device', 'consumable', 'para_pharmaceutical')",
            name="ck_products_category",
        ),
        sa.CheckConstraint(
            "dosage_form in ("
            "'tablet', 'capsule', 'syrup', 'solution', 'injection', 'cream', "
            "'ointment', 'drops', 'inhalation', 'powder')",
            name="ck_products_dosage_form",
        ),
        sa.CheckConstraint(
            "storage_class in ('ambient', 'refrigerated', 'frozen', 'controlled')",
            name="ck_products_storage_class",
        ),
        sa.CheckConstraint(
            "country_of_manufacture is null or ("
            "country_of_manufacture = upper(country_of_manufacture) and "
            "length(country_of_manufacture) = 2)",
            name="ck_products_country_of_manufacture_format",
        ),
        sa.CheckConstraint(
            "barcode_gtin is null or barcode_gtin ~ '^[0-9]{8,14}$'",
            name="ck_products_barcode_format",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_products_tenant_id_tenants", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "manufacturer_id"],
            ["manufacturers.tenant_id", "manufacturers.id"],
            name="fk_products_tenant_manufacturer",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_products_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "product_code", name="uq_products_tenant_id_code"),
    )
    op.create_index("ix_products_tenant_id", "products", ["tenant_id"], unique=False)
    op.create_index(
        "ix_products_tenant_id_status", "products", ["tenant_id", "status"], unique=False
    )
    op.create_index(
        "ix_products_tenant_id_category", "products", ["tenant_id", "category"], unique=False
    )
    op.create_index(
        "ix_products_tenant_id_manufacturer",
        "products",
        ["tenant_id", "manufacturer_id"],
        unique=False,
    )
    op.create_index(
        "ix_products_tenant_id_barcode", "products", ["tenant_id", "barcode_gtin"], unique=False
    )

    op.create_table(
        "product_suppliers",
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("supplier_product_code", sa.String(length=100), nullable=True),
        sa.Column("is_preferred", sa.Boolean(), server_default=sa.false(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_product_suppliers_tenant_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "supplier_id"],
            ["suppliers.tenant_id", "suppliers.id"],
            name="fk_product_suppliers_tenant_supplier",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "product_id", "supplier_id"),
    )
    op.create_index(
        "ix_product_suppliers_tenant_product",
        "product_suppliers",
        ["tenant_id", "product_id"],
        unique=False,
    )
    op.create_index(
        "ix_product_suppliers_tenant_supplier",
        "product_suppliers",
        ["tenant_id", "supplier_id"],
        unique=False,
    )

    op.execute(
        sa.text(
            """
            INSERT INTO permissions (id, code, description)
            VALUES
                ('00000000-0000-0000-0000-000000000701', 'products.read',
                 'Read products and manufacturers in the current tenant.'),
                ('00000000-0000-0000-0000-000000000702', 'products.manage',
                 'Create and manage products and manufacturers in the current tenant.'),
                ('00000000-0000-0000-0000-000000000703', 'suppliers.read',
                 'Read suppliers in the current tenant.'),
                ('00000000-0000-0000-0000-000000000704', 'suppliers.manage',
                 'Create and manage suppliers in the current tenant.')
            ON CONFLICT (code) DO NOTHING
            """
        )
    )
    op.execute(
        sa.text(
            """
            INSERT INTO role_permissions (role_id, permission_id)
            SELECT roles.id, permissions.id
            FROM roles
            CROSS JOIN permissions
            WHERE roles.key = 'tenant_admin'
              AND permissions.code IN (
                'products.read', 'products.manage',
                'suppliers.read', 'suppliers.manage'
              )
            ON CONFLICT (role_id, permission_id) DO NOTHING
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            DELETE FROM role_permissions
            WHERE permission_id IN (
                SELECT id FROM permissions
                WHERE code IN (
                    'products.read', 'products.manage',
                    'suppliers.read', 'suppliers.manage'
                )
            )
            """
        )
    )
    op.execute(
        sa.text(
            "DELETE FROM permissions WHERE code IN ("
            "'products.read', 'products.manage', 'suppliers.read', 'suppliers.manage')"
        )
    )
    op.drop_index("ix_product_suppliers_tenant_supplier", table_name="product_suppliers")
    op.drop_index("ix_product_suppliers_tenant_product", table_name="product_suppliers")
    op.drop_table("product_suppliers")
    op.drop_index("ix_products_tenant_id_barcode", table_name="products")
    op.drop_index("ix_products_tenant_id_manufacturer", table_name="products")
    op.drop_index("ix_products_tenant_id_category", table_name="products")
    op.drop_index("ix_products_tenant_id_status", table_name="products")
    op.drop_index("ix_products_tenant_id", table_name="products")
    op.drop_table("products")
    op.drop_index("ix_suppliers_tenant_id_name", table_name="suppliers")
    op.drop_index("ix_suppliers_tenant_id_status", table_name="suppliers")
    op.drop_index("ix_suppliers_tenant_id", table_name="suppliers")
    op.drop_table("suppliers")
    op.drop_index("ix_manufacturers_tenant_id_name", table_name="manufacturers")
    op.drop_index("ix_manufacturers_tenant_id_status", table_name="manufacturers")
    op.drop_index("ix_manufacturers_tenant_id", table_name="manufacturers")
    op.drop_table("manufacturers")
