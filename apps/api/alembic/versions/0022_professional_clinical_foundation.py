"""add professional clinical workspace foundation

Revision ID: 0022_professional_clinical_foundation
Revises: 0021_pharmacy_inventory_management
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0022_professional_clinical_foundation"
down_revision: str | None = "0021_pharmacy_inventory_management"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _uuid(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(
        name,
        postgresql.UUID(as_uuid=True),
        nullable=nullable,
        server_default=sa.text("gen_random_uuid()") if not nullable else None,
    )


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    ]


def _workspace_fk(
    local: list[str], remote: list[str], name: str, ondelete: str = "CASCADE"
) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(local, remote, name=name, ondelete=ondelete)


def upgrade() -> None:
    op.add_column(
        "pharmacy_inventory_settings",
        sa.Column("market_visibility", sa.String(32), nullable=False, server_default="private"),
    )
    op.create_check_constraint(
        "ck_pharmacy_settings_market_visibility",
        "pharmacy_inventory_settings",
        "market_visibility in ('private', 'market_availability_only')",
    )

    op.create_table(
        "medical_practices",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("display_name", sa.String(255), nullable=False),
        sa.Column("legal_name", sa.String(255)),
        sa.Column("address", sa.String(500)),
        sa.Column("phone", sa.String(32)),
        sa.Column("specialty_category", sa.String(160)),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        *_timestamps(),
        _workspace_fk(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            "fk_medical_practices_workspace",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "workspace_id", name="uq_medical_practices_workspace"),
        sa.CheckConstraint(
            "status in ('active', 'inactive', 'archived')", name="ck_medical_practices_status"
        ),
    )
    op.create_index(
        "ix_medical_practices_tenant_status", "medical_practices", ["tenant_id", "status"]
    )

    op.create_table(
        "professional_invitations",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("normalized_email", sa.String(320), nullable=False),
        sa.Column("role", sa.String(24), nullable=False),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("specialty", sa.String(160)),
        sa.Column("professional_title", sa.String(160)),
        sa.Column("registration_identifier", sa.String(120)),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        *_timestamps(),
        _workspace_fk(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            "fk_professional_invitations_workspace",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["users.tenant_id", "users.id"],
            name="fk_professional_invitations_creator",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_professional_invitations_token_hash"),
        sa.CheckConstraint(
            "role in ('practice_admin', 'doctor', 'assistant')",
            name="ck_professional_invitations_role",
        ),
    )
    op.create_index(
        "ix_professional_invitations_workspace",
        "professional_invitations",
        ["tenant_id", "workspace_id", "created_at"],
    )
    op.create_index(
        "ix_professional_invitations_email",
        "professional_invitations",
        ["normalized_email", "expires_at"],
    )

    op.create_table(
        "professional_profiles",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("portal_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("professional_title", sa.String(160)),
        sa.Column("specialty", sa.String(160)),
        sa.Column("registration_identifier", sa.String(120)),
        sa.Column("workplace", sa.String(255)),
        sa.Column("professional_phone", sa.String(32)),
        sa.Column("professional_email", sa.String(320)),
        sa.Column("address", sa.String(500)),
        sa.Column("biography", sa.Text),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        *_timestamps(),
        _workspace_fk(
            ["tenant_id", "workspace_id", "portal_user_id"],
            [
                "workspace_memberships.tenant_id",
                "workspace_memberships.workspace_id",
                "workspace_memberships.portal_user_id",
            ],
            "fk_professional_profiles_membership",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id", "workspace_id", "portal_user_id", name="uq_professional_profiles_member"
        ),
        sa.UniqueConstraint(
            "tenant_id", "workspace_id", "id", name="uq_professional_profiles_scope_id"
        ),
    )
    op.create_index(
        "ix_professional_profiles_workspace_active",
        "professional_profiles",
        ["tenant_id", "workspace_id", "active"],
    )

    op.create_table(
        "professional_patients",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("patient_reference", sa.String(80), nullable=False),
        sa.Column("first_name", sa.String(120), nullable=False),
        sa.Column("last_name", sa.String(120), nullable=False),
        sa.Column("date_of_birth", sa.Date),
        sa.Column("sex", sa.String(32)),
        sa.Column("phone", sa.String(32)),
        sa.Column("email", sa.String(320)),
        sa.Column("address", sa.String(500)),
        sa.Column("emergency_contact", sa.String(255)),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        *_timestamps(),
        _workspace_fk(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            "fk_professional_patients_workspace",
            "RESTRICT",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id", "workspace_id", "patient_reference", name="uq_patients_reference"
        ),
        sa.UniqueConstraint("tenant_id", "workspace_id", "id", name="uq_patients_scope_id"),
        sa.CheckConstraint(
            "status in ('active', 'inactive', 'archived')", name="ck_professional_patients_status"
        ),
    )
    op.create_index(
        "ix_patients_workspace_name",
        "professional_patients",
        ["tenant_id", "workspace_id", "last_name", "first_name"],
    )
    op.create_index(
        "ix_patients_workspace_phone",
        "professional_patients",
        ["tenant_id", "workspace_id", "phone"],
    )

    op.create_table(
        "professional_encounters",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("patient_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("doctor_profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("encounter_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason_for_visit", sa.String(500)),
        sa.Column("clinical_notes", sa.Text),
        sa.Column("assessment", sa.Text),
        sa.Column("plan", sa.Text),
        sa.Column("follow_up", sa.Text),
        *_timestamps(),
        _workspace_fk(
            ["tenant_id", "workspace_id", "patient_id"],
            [
                "professional_patients.tenant_id",
                "professional_patients.workspace_id",
                "professional_patients.id",
            ],
            "fk_professional_encounters_patient",
            "RESTRICT",
        ),
        _workspace_fk(
            ["tenant_id", "workspace_id", "doctor_profile_id"],
            [
                "professional_profiles.tenant_id",
                "professional_profiles.workspace_id",
                "professional_profiles.id",
            ],
            "fk_professional_encounters_doctor",
            "RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id", "workspace_id", "id", name="uq_professional_encounters_scope_id"
        ),
    )
    op.create_index(
        "ix_professional_encounters_patient_time",
        "professional_encounters",
        ["tenant_id", "workspace_id", "patient_id", "encounter_at"],
    )

    for table, _name, notes in [
        ("professional_patient_conditions", "patient_conditions", "notes"),
        ("professional_patient_allergies", "patient_allergies", "notes"),
        ("professional_medication_history", "medication_history", "notes"),
    ]:
        if table == "professional_patient_conditions":
            columns = [
                sa.Column("name", sa.String(255), nullable=False),
                sa.Column("status", sa.String(16), nullable=False, server_default="active"),
                sa.Column("onset_date", sa.Date),
                sa.Column("resolved_date", sa.Date),
                sa.Column(notes, sa.Text),
            ]
            check = sa.CheckConstraint(
                "status in ('active', 'resolved')", name="ck_patient_conditions_status"
            )
        elif table == "professional_patient_allergies":
            columns = [
                sa.Column("substance", sa.String(255), nullable=False),
                sa.Column("reaction", sa.String(500)),
                sa.Column("severity", sa.String(32)),
                sa.Column("status", sa.String(16), nullable=False, server_default="active"),
                sa.Column(notes, sa.Text),
            ]
            check = sa.CheckConstraint(
                "status in ('active', 'inactive')", name="ck_patient_allergies_status"
            )
        else:
            columns = [
                sa.Column("medication_name", sa.String(255), nullable=False),
                sa.Column("product_reference", sa.String(120)),
                sa.Column("strength", sa.String(120)),
                sa.Column("form", sa.String(80)),
                sa.Column("instructions", sa.String(500)),
                sa.Column("start_date", sa.Date),
                sa.Column("end_date", sa.Date),
                sa.Column("status", sa.String(16), nullable=False, server_default="current"),
                sa.Column(notes, sa.Text),
            ]
            check = sa.CheckConstraint(
                "status in ('current', 'past', 'stopped')", name="ck_medication_history_status"
            )
        op.create_table(
            table,
            _uuid("id"),
            sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("patient_id", postgresql.UUID(as_uuid=True), nullable=False),
            *columns,
            *_timestamps(),
            _workspace_fk(
                ["tenant_id", "workspace_id", "patient_id"],
                [
                    "professional_patients.tenant_id",
                    "professional_patients.workspace_id",
                    "professional_patients.id",
                ],
                f"fk_{table}_patient",
            ),
            sa.PrimaryKeyConstraint("id"),
            check,
        )

    op.create_table(
        "professional_prescriptions",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("patient_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("prescriber_profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("encounter_id", postgresql.UUID(as_uuid=True)),
        sa.Column("prescription_number", sa.String(80), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("notes", sa.Text),
        *_timestamps(),
        _workspace_fk(
            ["tenant_id", "workspace_id", "patient_id"],
            [
                "professional_patients.tenant_id",
                "professional_patients.workspace_id",
                "professional_patients.id",
            ],
            "fk_prescriptions_patient",
            "RESTRICT",
        ),
        _workspace_fk(
            ["tenant_id", "workspace_id", "prescriber_profile_id"],
            [
                "professional_profiles.tenant_id",
                "professional_profiles.workspace_id",
                "professional_profiles.id",
            ],
            "fk_prescriptions_prescriber",
            "RESTRICT",
        ),
        _workspace_fk(
            ["tenant_id", "workspace_id", "encounter_id"],
            [
                "professional_encounters.tenant_id",
                "professional_encounters.workspace_id",
                "professional_encounters.id",
            ],
            "fk_prescriptions_encounter",
            "RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id", "workspace_id", "prescription_number", name="uq_prescription_number"
        ),
        sa.UniqueConstraint("tenant_id", "workspace_id", "id", name="uq_prescriptions_scope_id"),
        sa.CheckConstraint(
            "status in ('draft', 'issued', 'cancelled')",
            name="ck_professional_prescriptions_status",
        ),
    )
    op.create_table(
        "professional_prescription_lines",
        _uuid("id"),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("prescription_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_reference", sa.String(120)),
        sa.Column("medicine_name_snapshot", sa.String(255), nullable=False),
        sa.Column("strength", sa.String(120)),
        sa.Column("form", sa.String(80)),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("dosage_instructions", sa.String(500), nullable=False),
        sa.Column("duration", sa.String(120)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        _workspace_fk(
            ["tenant_id", "workspace_id", "prescription_id"],
            [
                "professional_prescriptions.tenant_id",
                "professional_prescriptions.workspace_id",
                "professional_prescriptions.id",
            ],
            "fk_prescription_lines_prescription",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("quantity > 0", name="ck_prescription_lines_quantity"),
    )

    op.execute(
        sa.text(
            "INSERT INTO permissions (id, code, description) SELECT gen_random_uuid(), "
            "'professional.workspaces.manage', 'Create and manage professional workspaces and "
            "invitations' WHERE NOT EXISTS (SELECT 1 FROM permissions WHERE code = "
            "'professional.workspaces.manage')"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO permissions (id, code, description) SELECT gen_random_uuid(), "
            "'equipment.manage', 'Manage the customer-safe medical equipment catalog and service "
            "workflow' WHERE NOT EXISTS (SELECT 1 FROM permissions WHERE code = 'equipment.manage')"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) SELECT roles.id, permissions.id "
            "FROM roles CROSS JOIN permissions WHERE roles.key = 'tenant_admin' AND "
            "permissions.code = "
            "'professional.workspaces.manage' AND NOT EXISTS (SELECT 1 FROM role_permissions rp "
            "WHERE rp.role_id = roles.id AND rp.permission_id = permissions.id)"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) SELECT roles.id, permissions.id "
            "FROM roles CROSS JOIN permissions WHERE roles.key = 'tenant_admin' AND "
            "permissions.code = 'equipment.manage' AND NOT EXISTS (SELECT 1 FROM "
            "role_permissions rp "
            "WHERE rp.role_id = roles.id AND rp.permission_id = permissions.id)"
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN (SELECT id FROM permissions "
            "WHERE code in ('professional.workspaces.manage', 'equipment.manage'))"
        )
    )
    op.execute(
        sa.text(
            "DELETE FROM permissions WHERE code in "
            "('professional.workspaces.manage', 'equipment.manage')"
        )
    )
    for table in [
        "professional_prescription_lines",
        "professional_prescriptions",
        "professional_medication_history",
        "professional_patient_allergies",
        "professional_patient_conditions",
        "professional_encounters",
        "professional_patients",
        "professional_profiles",
        "professional_invitations",
        "medical_practices",
    ]:
        op.drop_table(table)
    op.drop_constraint(
        "ck_pharmacy_settings_market_visibility", "pharmacy_inventory_settings", type_="check"
    )
    op.drop_column("pharmacy_inventory_settings", "market_visibility")
