from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.domains.professional.models import PrescriptionStatus, ProfessionalRole


class ProfessionalLoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)


class ProfessionalActivationRequest(BaseModel):
    token: str = Field(min_length=20, max_length=512)
    password: str = Field(min_length=12, max_length=1024)


class ProfessionalWorkspaceRead(BaseModel):
    id: UUID
    workspace_type: str
    display_name: str
    legal_name: str | None
    role: ProfessionalRole
    status: str


class ProfessionalProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    full_name: str
    professional_title: str | None
    specialty: str | None
    registration_identifier: str | None
    workplace: str | None
    professional_phone: str | None
    professional_email: str | None
    address: str | None
    biography: str | None
    active: bool


class ProfessionalMeRead(BaseModel):
    portal_user_id: UUID
    email: str
    workspace: ProfessionalWorkspaceRead
    profile: ProfessionalProfileRead | None


class MedicalPracticeCreate(BaseModel):
    display_name: str = Field(min_length=2, max_length=255)
    legal_name: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=500)
    phone: str | None = Field(default=None, max_length=32)
    specialty_category: str | None = Field(default=None, max_length=160)


class MedicalPracticeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    workspace_id: UUID
    display_name: str
    legal_name: str | None
    address: str | None
    phone: str | None
    specialty_category: str | None
    status: str


class ProfessionalInvitationCreate(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    full_name: str = Field(min_length=2, max_length=255)
    role: ProfessionalRole = ProfessionalRole.DOCTOR
    specialty: str | None = Field(default=None, max_length=160)
    professional_title: str | None = Field(default=None, max_length=160)
    registration_identifier: str | None = Field(default=None, max_length=120)


class ProfessionalInvitationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: str
    full_name: str
    role: ProfessionalRole
    specialty: str | None
    professional_title: str | None
    registration_identifier: str | None
    expires_at: datetime
    accepted_at: datetime | None
    revoked_at: datetime | None
    invitation_url: str | None = None


class PatientCreate(BaseModel):
    patient_reference: str = Field(min_length=1, max_length=80)
    first_name: str = Field(min_length=1, max_length=120)
    last_name: str = Field(min_length=1, max_length=120)
    date_of_birth: date | None = None
    sex: str | None = Field(default=None, max_length=32)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=320)
    address: str | None = Field(default=None, max_length=500)
    emergency_contact: str | None = Field(default=None, max_length=255)


class PatientUpdate(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=120)
    last_name: str | None = Field(default=None, min_length=1, max_length=120)
    date_of_birth: date | None = None
    sex: str | None = Field(default=None, max_length=32)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=320)
    address: str | None = Field(default=None, max_length=500)
    emergency_contact: str | None = Field(default=None, max_length=255)
    status: str | None = Field(default=None, pattern="^(active|inactive|archived)$")


class PatientRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    patient_reference: str
    first_name: str
    last_name: str
    date_of_birth: date | None
    sex: str | None
    phone: str | None
    email: str | None
    address: str | None
    emergency_contact: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class PatientPage(BaseModel):
    items: list[PatientRead]
    page: int
    page_size: int
    total: int


class EncounterCreate(BaseModel):
    encounter_at: datetime
    reason_for_visit: str | None = Field(default=None, max_length=500)
    clinical_notes: str | None = Field(default=None, max_length=20_000)
    assessment: str | None = Field(default=None, max_length=20_000)
    plan: str | None = Field(default=None, max_length=20_000)
    follow_up: str | None = Field(default=None, max_length=20_000)


class EncounterRead(EncounterCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    patient_id: UUID
    doctor_profile_id: UUID
    created_at: datetime
    updated_at: datetime


class ConditionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    status: str = Field(default="active", pattern="^(active|resolved)$")
    onset_date: date | None = None
    resolved_date: date | None = None
    notes: str | None = Field(default=None, max_length=10_000)


class ConditionRead(ConditionCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    updated_at: datetime


class AllergyCreate(BaseModel):
    substance: str = Field(min_length=1, max_length=255)
    reaction: str | None = Field(default=None, max_length=500)
    severity: str | None = Field(default=None, max_length=32)
    status: str = Field(default="active", pattern="^(active|inactive)$")
    notes: str | None = Field(default=None, max_length=10_000)


class AllergyRead(AllergyCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    updated_at: datetime


class MedicationHistoryCreate(BaseModel):
    medication_name: str = Field(min_length=1, max_length=255)
    product_reference: str | None = Field(default=None, max_length=120)
    strength: str | None = Field(default=None, max_length=120)
    form: str | None = Field(default=None, max_length=80)
    instructions: str | None = Field(default=None, max_length=500)
    start_date: date | None = None
    end_date: date | None = None
    status: str = Field(default="current", pattern="^(current|past|stopped)$")
    notes: str | None = Field(default=None, max_length=10_000)


class MedicationHistoryRead(MedicationHistoryCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    updated_at: datetime


class PrescriptionLineCreate(BaseModel):
    product_reference: str | None = Field(default=None, max_length=120)
    medicine_name_snapshot: str = Field(min_length=1, max_length=255)
    strength: str | None = Field(default=None, max_length=120)
    form: str | None = Field(default=None, max_length=80)
    quantity: int = Field(gt=0, le=100_000)
    dosage_instructions: str = Field(min_length=1, max_length=500)
    duration: str | None = Field(default=None, max_length=120)


class PrescriptionCreate(BaseModel):
    encounter_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=10_000)
    lines: list[PrescriptionLineCreate] = Field(min_length=1, max_length=50)


class PrescriptionLineRead(PrescriptionLineCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID


class PrescriptionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    patient_id: UUID
    prescriber_profile_id: UUID
    encounter_id: UUID | None
    prescription_number: str
    issued_at: datetime | None
    status: PrescriptionStatus
    notes: str | None
    created_at: datetime
    updated_at: datetime
    lines: list[PrescriptionLineRead]


class TimelineEventRead(BaseModel):
    event_type: str
    occurred_at: datetime
    reference_id: UUID


class PatientSummaryRead(BaseModel):
    patient: PatientRead
    allergies: list[AllergyRead]
    conditions: list[ConditionRead]
    medications: list[MedicationHistoryRead]
    recent_encounter: EncounterRead | None
    recent_prescriptions: list[PrescriptionRead]
    timeline: list[TimelineEventRead]
