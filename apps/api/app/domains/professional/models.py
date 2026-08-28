from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import CreatedAtMixin, IDMixin, TimestampMixin


class ProfessionalRole(StrEnum):
    PRACTICE_ADMIN = "practice_admin"
    DOCTOR = "doctor"
    ASSISTANT = "assistant"


class ProfessionalMembershipStatus(StrEnum):
    ACTIVE = "active"
    INVITED = "invited"
    DISABLED = "disabled"


class ClinicalRecordStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    ARCHIVED = "archived"


class PrescriptionStatus(StrEnum):
    DRAFT = "draft"
    ISSUED = "issued"
    CANCELLED = "cancelled"


class ProblemStatus(StrEnum):
    ACTIVE = "active"
    RESOLVED = "resolved"


class ProfessionalInvitation(IDMixin, TimestampMixin, Base):
    __tablename__ = "professional_invitations"
    __table_args__ = (
        CheckConstraint(
            "role in ('practice_admin', 'doctor', 'assistant')",
            name="ck_professional_invitations_role",
        ),
        UniqueConstraint("token_hash", name="uq_professional_invitations_token_hash"),
        Index("ix_professional_invitations_workspace", "tenant_id", "workspace_id", "created_at"),
        Index("ix_professional_invitations_email", "normalized_email", "expires_at"),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_professional_invitations_workspace",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["users.tenant_id", "users.id"],
            name="fk_professional_invitations_creator",
            ondelete="RESTRICT",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    normalized_email: Mapped[str] = mapped_column(String(320), nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    specialty: Mapped[str | None] = mapped_column(String(160), nullable=True)
    professional_title: Mapped[str | None] = mapped_column(String(160), nullable=True)
    registration_identifier: Mapped[str | None] = mapped_column(String(120), nullable=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MedicalPractice(IDMixin, TimestampMixin, Base):
    __tablename__ = "medical_practices"
    __table_args__ = (
        UniqueConstraint("tenant_id", "workspace_id", name="uq_medical_practices_workspace"),
        Index("ix_medical_practices_tenant_status", "tenant_id", "status"),
        CheckConstraint(
            "status in ('active', 'inactive', 'archived')", name="ck_medical_practices_status"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_medical_practices_workspace",
            ondelete="CASCADE",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    legal_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    specialty_category: Mapped[str | None] = mapped_column(String(160), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=ClinicalRecordStatus.ACTIVE.value,
        server_default="active",
    )


class ProfessionalProfile(IDMixin, TimestampMixin, Base):
    __tablename__ = "professional_profiles"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "workspace_id", "portal_user_id", name="uq_professional_profiles_member"
        ),
        UniqueConstraint(
            "tenant_id", "workspace_id", "id", name="uq_professional_profiles_scope_id"
        ),
        Index("ix_professional_profiles_workspace_active", "tenant_id", "workspace_id", "active"),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "portal_user_id"],
            [
                "workspace_memberships.tenant_id",
                "workspace_memberships.workspace_id",
                "workspace_memberships.portal_user_id",
            ],
            name="fk_professional_profiles_membership",
            ondelete="CASCADE",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    portal_user_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    professional_title: Mapped[str | None] = mapped_column(String(160), nullable=True)
    specialty: Mapped[str | None] = mapped_column(String(160), nullable=True)
    registration_identifier: Mapped[str | None] = mapped_column(String(120), nullable=True)
    workplace: Mapped[str | None] = mapped_column(String(255), nullable=True)
    professional_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    professional_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    biography: Mapped[str | None] = mapped_column(Text, nullable=True)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class Patient(IDMixin, TimestampMixin, Base):
    __tablename__ = "professional_patients"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "workspace_id", "patient_reference", name="uq_patients_reference"
        ),
        UniqueConstraint("tenant_id", "workspace_id", "id", name="uq_patients_scope_id"),
        Index("ix_patients_workspace_name", "tenant_id", "workspace_id", "last_name", "first_name"),
        Index("ix_patients_workspace_phone", "tenant_id", "workspace_id", "phone"),
        CheckConstraint(
            "status in ('active', 'inactive', 'archived')", name="ck_professional_patients_status"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_professional_patients_workspace",
            ondelete="RESTRICT",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    patient_reference: Mapped[str] = mapped_column(String(80), nullable=False)
    first_name: Mapped[str] = mapped_column(String(120), nullable=False)
    last_name: Mapped[str] = mapped_column(String(120), nullable=False)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    sex: Mapped[str | None] = mapped_column(String(32), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    emergency_contact: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=ClinicalRecordStatus.ACTIVE.value,
        server_default="active",
    )


class Encounter(IDMixin, TimestampMixin, Base):
    __tablename__ = "professional_encounters"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "patient_id"],
            [
                "professional_patients.tenant_id",
                "professional_patients.workspace_id",
                "professional_patients.id",
            ],
            name="fk_professional_encounters_patient",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id", "workspace_id", "id", name="uq_professional_encounters_scope_id"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "doctor_profile_id"],
            [
                "professional_profiles.tenant_id",
                "professional_profiles.workspace_id",
                "professional_profiles.id",
            ],
            name="fk_professional_encounters_doctor",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_professional_encounters_patient_time",
            "tenant_id",
            "workspace_id",
            "patient_id",
            "encounter_at",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    patient_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    doctor_profile_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    encounter_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason_for_visit: Mapped[str | None] = mapped_column(String(500), nullable=True)
    clinical_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    assessment: Mapped[str | None] = mapped_column(Text, nullable=True)
    plan: Mapped[str | None] = mapped_column(Text, nullable=True)
    follow_up: Mapped[str | None] = mapped_column(Text, nullable=True)


class PatientCondition(IDMixin, TimestampMixin, Base):
    __tablename__ = "professional_patient_conditions"
    __table_args__ = (
        CheckConstraint("status in ('active', 'resolved')", name="ck_patient_conditions_status"),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "patient_id"],
            [
                "professional_patients.tenant_id",
                "professional_patients.workspace_id",
                "professional_patients.id",
            ],
            name="fk_patient_conditions_patient",
            ondelete="CASCADE",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    patient_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
    )
    onset_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    resolved_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class PatientAllergy(IDMixin, TimestampMixin, Base):
    __tablename__ = "professional_patient_allergies"
    __table_args__ = (
        CheckConstraint("status in ('active', 'inactive')", name="ck_patient_allergies_status"),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "patient_id"],
            [
                "professional_patients.tenant_id",
                "professional_patients.workspace_id",
                "professional_patients.id",
            ],
            name="fk_patient_allergies_patient",
            ondelete="CASCADE",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    patient_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    substance: Mapped[str] = mapped_column(String(255), nullable=False)
    reaction: Mapped[str | None] = mapped_column(String(500), nullable=True)
    severity: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class MedicationHistory(IDMixin, TimestampMixin, Base):
    __tablename__ = "professional_medication_history"
    __table_args__ = (
        CheckConstraint(
            "status in ('current', 'past', 'stopped')", name="ck_medication_history_status"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "patient_id"],
            [
                "professional_patients.tenant_id",
                "professional_patients.workspace_id",
                "professional_patients.id",
            ],
            name="fk_medication_history_patient",
            ondelete="CASCADE",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    patient_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    medication_name: Mapped[str] = mapped_column(String(255), nullable=False)
    product_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    strength: Mapped[str | None] = mapped_column(String(120), nullable=True)
    form: Mapped[str | None] = mapped_column(String(80), nullable=True)
    instructions: Mapped[str | None] = mapped_column(String(500), nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="current", server_default="current"
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Prescription(IDMixin, TimestampMixin, Base):
    __tablename__ = "professional_prescriptions"
    __table_args__ = (
        CheckConstraint(
            "status in ('draft', 'issued', 'cancelled')",
            name="ck_professional_prescriptions_status",
        ),
        UniqueConstraint(
            "tenant_id", "workspace_id", "prescription_number", name="uq_prescription_number"
        ),
        UniqueConstraint("tenant_id", "workspace_id", "id", name="uq_prescriptions_scope_id"),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "patient_id"],
            [
                "professional_patients.tenant_id",
                "professional_patients.workspace_id",
                "professional_patients.id",
            ],
            name="fk_prescriptions_patient",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "prescriber_profile_id"],
            [
                "professional_profiles.tenant_id",
                "professional_profiles.workspace_id",
                "professional_profiles.id",
            ],
            name="fk_prescriptions_prescriber",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "encounter_id"],
            [
                "professional_encounters.tenant_id",
                "professional_encounters.workspace_id",
                "professional_encounters.id",
            ],
            name="fk_prescriptions_encounter",
            ondelete="RESTRICT",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    patient_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    prescriber_profile_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    encounter_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    prescription_number: Mapped[str] = mapped_column(String(80), nullable=False)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="draft", server_default="draft"
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class PrescriptionLine(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "professional_prescription_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_prescription_lines_quantity"),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "prescription_id"],
            [
                "professional_prescriptions.tenant_id",
                "professional_prescriptions.workspace_id",
                "professional_prescriptions.id",
            ],
            name="fk_prescription_lines_prescription",
            ondelete="CASCADE",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    prescription_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    product_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    medicine_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    strength: Mapped[str | None] = mapped_column(String(120), nullable=True)
    form: Mapped[str | None] = mapped_column(String(80), nullable=True)
    quantity: Mapped[int] = mapped_column(nullable=False)
    dosage_instructions: Mapped[str] = mapped_column(String(500), nullable=False)
    duration: Mapped[str | None] = mapped_column(String(120), nullable=True)
