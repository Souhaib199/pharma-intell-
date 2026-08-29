"""Application services for the professional workspace.

Clinical queries always carry tenant and workspace predicates. The service deliberately
does not expose raw SQLAlchemy rows to HTTP handlers and never writes clinical content
to audit metadata or application logs.
"""

import hashlib
import html
import secrets
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.catalog.models import Manufacturer, Product, ProductStatus
from app.domains.communications.service import CommunicationService
from app.domains.customer_segments.models import (
    CustomerWorkspace,
    WorkspaceMembership,
    WorkspaceType,
)
from app.domains.pharmacies.models import Pharmacy, PharmacyStatus
from app.domains.pharmacy_inventory.models import (
    PharmacyInventoryBalance,
    PharmacyInventoryBatch,
    PharmacyInventorySettings,
    PharmacyProduct,
)
from app.domains.portal.models import PortalSession, PortalUser, PortalUserStatus
from app.domains.professional.models import (
    Encounter,
    MedicalPractice,
    MedicationHistory,
    Patient,
    PatientAllergy,
    PatientCondition,
    Prescription,
    PrescriptionLine,
    PrescriptionStatus,
    ProfessionalInvitation,
    ProfessionalMembershipStatus,
    ProfessionalProfile,
    ProfessionalRole,
)
from app.domains.professional.schemas import (
    AllergyCreate,
    ConditionCreate,
    EncounterCreate,
    MedicationHistoryCreate,
    PatientCreate,
    PatientUpdate,
    PrescriptionCreate,
)
from app.domains.users.schemas import normalize_email
from app.services.audit import AuditService
from app.services.authentication import hash_session_token
from app.services.email import get_email_provider
from app.services.passwords import PasswordHasherService

PROFESSIONAL_CAPABILITIES = {
    ProfessionalRole.PRACTICE_ADMIN.value: frozenset(
        {
            "patients.read",
            "patients.write",
            "encounters.write",
            "prescriptions.write",
            "equipment.read",
            "equipment.request",
            "support.write",
        }
    ),
    ProfessionalRole.DOCTOR.value: frozenset(
        {
            "patients.read",
            "patients.write",
            "encounters.write",
            "prescriptions.write",
            "equipment.read",
            "equipment.request",
            "support.write",
        }
    ),
    ProfessionalRole.ASSISTANT.value: frozenset(
        {"patients.read", "patients.write", "equipment.read", "equipment.request", "support.write"}
    ),
}


class ProfessionalNotFound(Exception):
    """A professional resource is absent or outside the active workspace."""


class ProfessionalConflict(Exception):
    """A professional action conflicts with its immutable or lifecycle state."""


class ProfessionalValidation(Exception):
    """A professional request is outside the supported contract."""


@dataclass(frozen=True, slots=True)
class ProfessionalContext:
    user: PortalUser
    membership: WorkspaceMembership
    workspace: CustomerWorkspace
    practice: MedicalPractice
    profile: ProfessionalProfile | None
    session: PortalSession

    @property
    def capabilities(self) -> frozenset[str]:
        return PROFESSIONAL_CAPABILITIES.get(self.membership.role, frozenset())

    def can(self, capability: str) -> bool:
        return capability in self.capabilities


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class ProfessionalAuthService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.passwords = PasswordHasherService(
            time_cost=settings.password_hash_time_cost,
            memory_cost=settings.password_hash_memory_cost,
            parallelism=settings.password_hash_parallelism,
            hash_len=settings.password_hash_hash_len,
            salt_len=settings.password_hash_salt_len,
        )

    async def authenticate(
        self, email: str, password: str
    ) -> tuple[ProfessionalContext, str] | None:
        rows = await self._workspace_rows(normalized_email=normalize_email(email))
        for row in rows:
            if self.passwords.verify_password(password, row[0].password_hash):
                return await self._create_context(row)
        return None

    async def accept_invitation(self, token: str, password: str) -> tuple[ProfessionalContext, str]:
        invitation = await self.session.scalar(
            select(ProfessionalInvitation)
            .where(ProfessionalInvitation.token_hash == _token_hash(token))
            .with_for_update()
        )
        now = utc_now()
        if (
            invitation is None
            or invitation.accepted_at
            or invitation.revoked_at
            or invitation.expires_at <= now
        ):
            raise ProfessionalNotFound
        workspace, practice = await self._workspace_practice(
            invitation.tenant_id, invitation.workspace_id
        )
        if workspace.status != "active":
            raise ProfessionalConflict("This workspace is not accepting access.")
        user = await self.session.scalar(
            select(PortalUser)
            .where(PortalUser.normalized_email == invitation.normalized_email)
            .with_for_update()
        )
        if user is not None and user.tenant_id != invitation.tenant_id:
            raise ProfessionalConflict("This invitation cannot be activated.")
        if user is None:
            user = PortalUser(
                tenant_id=invitation.tenant_id,
                email=invitation.email,
                normalized_email=invitation.normalized_email,
                password_hash=self.passwords.hash_password(password),
            )
            self.session.add(user)
            await self.session.flush()
        else:
            user.password_hash = self.passwords.hash_password(password)
            user.status = PortalUserStatus.ACTIVE.value
        existing = await self.session.scalar(
            select(WorkspaceMembership).where(
                WorkspaceMembership.tenant_id == invitation.tenant_id,
                WorkspaceMembership.workspace_id == invitation.workspace_id,
                WorkspaceMembership.portal_user_id == user.id,
            )
        )
        if existing is not None:
            raise ProfessionalConflict("This professional account has already been activated.")
        membership = WorkspaceMembership(
            tenant_id=invitation.tenant_id,
            workspace_id=invitation.workspace_id,
            portal_user_id=user.id,
            role=invitation.role,
            status=ProfessionalMembershipStatus.ACTIVE.value,
        )
        profile = ProfessionalProfile(
            tenant_id=invitation.tenant_id,
            workspace_id=invitation.workspace_id,
            portal_user_id=user.id,
            full_name=invitation.full_name,
            specialty=invitation.specialty,
            professional_title=invitation.professional_title,
            registration_identifier=invitation.registration_identifier,
            professional_email=invitation.email,
        )
        self.session.add_all([membership, profile])
        invitation.accepted_at = now
        await self.session.flush()
        await self._audit(
            invitation.tenant_id,
            user.id,
            AuditActionCode.PROFESSIONAL_WORKSPACE_ACCESS,
            invitation.workspace_id,
        )
        session, raw = await self.create_session(user.id)
        return ProfessionalContext(user, membership, workspace, practice, profile, session), raw

    async def create_session(self, user_id: UUID) -> tuple[PortalSession, str]:
        user = await self.session.get(PortalUser, user_id)
        if user is None:
            raise ProfessionalNotFound
        raw = secrets.token_urlsafe(32)
        session = PortalSession(
            tenant_id=user.tenant_id,
            portal_user_id=user.id,
            token_hash=hash_session_token(raw),
            expires_at=utc_now() + timedelta(seconds=self.settings.portal_session_ttl_seconds),
        )
        self.session.add(session)
        await self.session.flush()
        return session, raw

    async def resolve_session(
        self, raw_token: str | None, workspace_id: UUID | None = None
    ) -> ProfessionalContext | None:
        if not raw_token or len(raw_token) > 512:
            return None
        rows = await self._workspace_rows(
            token_hash=hash_session_token(raw_token), workspace_id=workspace_id
        )
        if not rows:
            return None
        return ProfessionalContext(*rows[0])

    async def _workspace_rows(
        self,
        *,
        normalized_email: str | None = None,
        token_hash: str | None = None,
        workspace_id: UUID | None = None,
    ):
        statement = (
            select(
                PortalUser,
                WorkspaceMembership,
                CustomerWorkspace,
                MedicalPractice,
                ProfessionalProfile,
                PortalSession,
            )
            .join(
                WorkspaceMembership,
                and_(
                    WorkspaceMembership.portal_user_id == PortalUser.id,
                    WorkspaceMembership.tenant_id == PortalUser.tenant_id,
                ),
            )
            .join(
                CustomerWorkspace,
                and_(
                    CustomerWorkspace.id == WorkspaceMembership.workspace_id,
                    CustomerWorkspace.tenant_id == WorkspaceMembership.tenant_id,
                ),
            )
            .join(
                MedicalPractice,
                and_(
                    MedicalPractice.workspace_id == CustomerWorkspace.id,
                    MedicalPractice.tenant_id == CustomerWorkspace.tenant_id,
                ),
            )
            .outerjoin(
                ProfessionalProfile,
                and_(
                    ProfessionalProfile.workspace_id == WorkspaceMembership.workspace_id,
                    ProfessionalProfile.tenant_id == WorkspaceMembership.tenant_id,
                    ProfessionalProfile.portal_user_id == PortalUser.id,
                ),
            )
            .join(
                PortalSession,
                and_(
                    PortalSession.portal_user_id == PortalUser.id,
                    PortalSession.tenant_id == PortalUser.tenant_id,
                ),
                isouter=token_hash is None,
            )
            .where(
                CustomerWorkspace.workspace_type == WorkspaceType.MEDICAL_PRACTICE.value,
                CustomerWorkspace.status == "active",
                WorkspaceMembership.status == ProfessionalMembershipStatus.ACTIVE.value,
                PortalUser.status == PortalUserStatus.ACTIVE.value,
            )
        )
        if normalized_email is not None:
            statement = statement.where(PortalUser.normalized_email == normalized_email)
        if token_hash is not None:
            statement = statement.where(
                PortalSession.token_hash == token_hash,
                PortalSession.revoked_at.is_(None),
                PortalSession.expires_at > utc_now(),
            )
        if workspace_id is not None:
            statement = statement.where(CustomerWorkspace.id == workspace_id)
        result = await self.session.execute(statement)
        return [tuple(row) for row in result.all()]

    async def _workspace_practice(
        self, tenant_id: UUID, workspace_id: UUID
    ) -> tuple[CustomerWorkspace, MedicalPractice]:
        row = await self.session.execute(
            select(CustomerWorkspace, MedicalPractice)
            .join(
                MedicalPractice,
                and_(
                    MedicalPractice.workspace_id == CustomerWorkspace.id,
                    MedicalPractice.tenant_id == CustomerWorkspace.tenant_id,
                ),
            )
            .where(CustomerWorkspace.tenant_id == tenant_id, CustomerWorkspace.id == workspace_id)
        )
        value = row.first()
        if value is None:
            raise ProfessionalNotFound
        return value[0], value[1]

    async def _create_context(self, row: tuple) -> tuple[ProfessionalContext, str]:
        session, raw = await self.create_session(row[0].id)
        return ProfessionalContext(row[0], row[1], row[2], row[3], row[4], session), raw

    async def _audit(
        self, tenant_id: UUID, actor_id: UUID, action: AuditActionCode, target_id: UUID
    ) -> None:
        await AuditService(self.session).record_event(
            tenant_id=tenant_id,
            actor_user_id=actor_id,
            action_code=action,
            target_type="professional_workspace",
            target_id=target_id,
            request_id="professional-auth",
        )


class ProfessionalService:
    def __init__(
        self, session: AsyncSession, context: ProfessionalContext, request_id: str = ""
    ) -> None:
        self.session = session
        self.context = context
        self.request_id = request_id
        self.audit = AuditService(session)

    async def list_workspaces(self) -> list[dict]:
        result = await self.session.execute(
            select(CustomerWorkspace, WorkspaceMembership)
            .join(
                WorkspaceMembership,
                and_(
                    WorkspaceMembership.workspace_id == CustomerWorkspace.id,
                    WorkspaceMembership.tenant_id == CustomerWorkspace.tenant_id,
                ),
            )
            .where(
                WorkspaceMembership.tenant_id == self.context.user.tenant_id,
                WorkspaceMembership.portal_user_id == self.context.user.id,
                WorkspaceMembership.status == ProfessionalMembershipStatus.ACTIVE.value,
                CustomerWorkspace.workspace_type == WorkspaceType.MEDICAL_PRACTICE.value,
            )
            .order_by(CustomerWorkspace.display_name)
        )
        return [
            {
                "id": row[0].id,
                "workspace_type": row[0].workspace_type,
                "display_name": row[0].display_name,
                "legal_name": row[0].legal_name,
                "role": row[1].role,
                "status": row[0].status,
            }
            for row in result.all()
        ]

    async def select_workspace(self, workspace_id: UUID) -> dict:
        for item in await self.list_workspaces():
            if item["id"] == workspace_id:
                return item
        raise ProfessionalNotFound

    def require(self, capability: str) -> None:
        if not self.context.can(capability):
            raise ProfessionalConflict("Access denied")

    async def create_patient(self, data: PatientCreate) -> Patient:
        self.require("patients.write")
        patient = Patient(
            tenant_id=self._tenant(), workspace_id=self._workspace(), **data.model_dump()
        )
        self.session.add(patient)
        await self.session.flush()
        await self._record(AuditActionCode.PATIENT_CREATED, patient.id)
        return patient

    async def list_patients(
        self, search: str | None, page: int, page_size: int
    ) -> tuple[list[Patient], int]:
        self.require("patients.read")
        query = select(Patient).where(
            Patient.tenant_id == self._tenant(), Patient.workspace_id == self._workspace()
        )
        if search:
            term = f"%{search.strip()}%"
            query = query.where(
                or_(
                    Patient.patient_reference.ilike(term),
                    Patient.first_name.ilike(term),
                    Patient.last_name.ilike(term),
                    Patient.phone.ilike(term),
                )
            )
        total = int(
            await self.session.scalar(select(func.count()).select_from(query.subquery())) or 0
        )
        rows = await self.session.scalars(
            query.order_by(Patient.last_name, Patient.first_name)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(rows.all()), total

    async def get_patient(self, patient_id: UUID) -> Patient:
        self.require("patients.read")
        patient = await self.session.scalar(
            select(Patient).where(
                Patient.id == patient_id,
                Patient.tenant_id == self._tenant(),
                Patient.workspace_id == self._workspace(),
            )
        )
        if patient is None:
            raise ProfessionalNotFound
        return patient

    async def update_patient(self, patient_id: UUID, data: PatientUpdate) -> Patient:
        self.require("patients.write")
        patient = await self.get_patient(patient_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(patient, field, value)
        await self.session.flush()
        await self._record(AuditActionCode.PATIENT_UPDATED, patient.id)
        return patient

    async def summary(self, patient_id: UUID) -> dict:
        patient = await self.get_patient(patient_id)
        conditions = list(
            (
                await self.session.scalars(
                    select(PatientCondition)
                    .where(
                        PatientCondition.tenant_id == self._tenant(),
                        PatientCondition.workspace_id == self._workspace(),
                        PatientCondition.patient_id == patient.id,
                    )
                    .order_by(PatientCondition.created_at.desc())
                )
            ).all()
        )
        allergies = list(
            (
                await self.session.scalars(
                    select(PatientAllergy)
                    .where(
                        PatientAllergy.tenant_id == self._tenant(),
                        PatientAllergy.workspace_id == self._workspace(),
                        PatientAllergy.patient_id == patient.id,
                        PatientAllergy.status == "active",
                    )
                    .order_by(PatientAllergy.created_at.desc())
                )
            ).all()
        )
        medications = list(
            (
                await self.session.scalars(
                    select(MedicationHistory)
                    .where(
                        MedicationHistory.tenant_id == self._tenant(),
                        MedicationHistory.workspace_id == self._workspace(),
                        MedicationHistory.patient_id == patient.id,
                    )
                    .order_by(MedicationHistory.created_at.desc())
                )
            ).all()
        )
        encounters = list(
            (
                await self.session.scalars(
                    select(Encounter)
                    .where(
                        Encounter.tenant_id == self._tenant(),
                        Encounter.workspace_id == self._workspace(),
                        Encounter.patient_id == patient.id,
                    )
                    .order_by(Encounter.encounter_at.desc())
                )
            ).all()
        )
        prescriptions = await self._prescriptions(patient.id)
        prescription_details = [
            await self.prescription_detail(item.id) for item in prescriptions[:5]
        ]
        timeline = [
            {
                "event_type": "patient.created",
                "occurred_at": patient.created_at,
                "reference_id": patient.id,
            }
        ]
        timeline += [
            {
                "event_type": "encounter.created",
                "occurred_at": row.created_at,
                "reference_id": row.id,
            }
            for row in encounters
        ]
        timeline += [
            {
                "event_type": "condition.changed",
                "occurred_at": row.updated_at,
                "reference_id": row.id,
            }
            for row in conditions
        ]
        timeline += [
            {"event_type": "allergy.changed", "occurred_at": row.updated_at, "reference_id": row.id}
            for row in allergies
        ]
        timeline += [
            {
                "event_type": "medication_history.changed",
                "occurred_at": row.updated_at,
                "reference_id": row.id,
            }
            for row in medications
        ]
        timeline += [
            {
                "event_type": "prescription.created",
                "occurred_at": row.created_at,
                "reference_id": row.id,
            }
            for row in prescriptions
        ]
        timeline.sort(key=lambda item: item["occurred_at"], reverse=True)
        return {
            "patient": patient,
            "allergies": allergies,
            "conditions": conditions,
            "medications": medications,
            "recent_encounter": encounters[0] if encounters else None,
            "recent_prescriptions": prescription_details,
            "timeline": timeline,
        }

    async def create_encounter(self, patient_id: UUID, data: EncounterCreate) -> Encounter:
        self.require("encounters.write")
        patient = await self.get_patient(patient_id)
        profile = await self._profile()
        encounter = Encounter(
            tenant_id=self._tenant(),
            workspace_id=self._workspace(),
            patient_id=patient.id,
            doctor_profile_id=profile.id,
            **data.model_dump(),
        )
        self.session.add(encounter)
        await self.session.flush()
        await self._record(AuditActionCode.ENCOUNTER_CREATED, encounter.id)
        return encounter

    async def create_condition(self, patient_id: UUID, data: ConditionCreate) -> PatientCondition:
        self.require("encounters.write")
        await self.get_patient(patient_id)
        record = PatientCondition(
            tenant_id=self._tenant(),
            workspace_id=self._workspace(),
            patient_id=patient_id,
            **data.model_dump(),
        )
        self.session.add(record)
        await self.session.flush()
        await self._record(AuditActionCode.CONDITION_CREATED, record.id)
        return record

    async def create_allergy(self, patient_id: UUID, data: AllergyCreate) -> PatientAllergy:
        self.require("encounters.write")
        await self.get_patient(patient_id)
        record = PatientAllergy(
            tenant_id=self._tenant(),
            workspace_id=self._workspace(),
            patient_id=patient_id,
            **data.model_dump(),
        )
        self.session.add(record)
        await self.session.flush()
        await self._record(AuditActionCode.ALLERGY_CREATED, record.id)
        return record

    async def create_medication(
        self, patient_id: UUID, data: MedicationHistoryCreate
    ) -> MedicationHistory:
        self.require("encounters.write")
        await self.get_patient(patient_id)
        record = MedicationHistory(
            tenant_id=self._tenant(),
            workspace_id=self._workspace(),
            patient_id=patient_id,
            **data.model_dump(),
        )
        self.session.add(record)
        await self.session.flush()
        await self._record(AuditActionCode.MEDICATION_HISTORY_CHANGED, record.id)
        return record

    async def create_prescription(self, patient_id: UUID, data: PrescriptionCreate) -> Prescription:
        self.require("prescriptions.write")
        patient = await self.get_patient(patient_id)
        profile = await self._profile()
        if data.encounter_id is not None:
            encounter = await self.session.scalar(
                select(Encounter).where(
                    Encounter.id == data.encounter_id,
                    Encounter.patient_id == patient.id,
                    Encounter.tenant_id == self._tenant(),
                    Encounter.workspace_id == self._workspace(),
                )
            )
            if encounter is None:
                raise ProfessionalNotFound
        prescription = Prescription(
            tenant_id=self._tenant(),
            workspace_id=self._workspace(),
            patient_id=patient.id,
            prescriber_profile_id=profile.id,
            prescription_number=f"RX-{utc_now():%Y%m%d}-{secrets.token_hex(4).upper()}",
            encounter_id=data.encounter_id,
            notes=data.notes,
        )
        self.session.add(prescription)
        await self.session.flush()
        self.session.add_all(
            [
                PrescriptionLine(
                    tenant_id=self._tenant(),
                    workspace_id=self._workspace(),
                    prescription_id=prescription.id,
                    **line.model_dump(),
                )
                for line in data.lines
            ]
        )
        await self.session.flush()
        await self._record(AuditActionCode.PRESCRIPTION_CREATED, prescription.id)
        return prescription

    async def issue_prescription(self, prescription_id: UUID) -> Prescription:
        self.require("prescriptions.write")
        prescription = await self._prescription(prescription_id)
        if prescription.status == PrescriptionStatus.ISSUED.value:
            return prescription
        if prescription.status != PrescriptionStatus.DRAFT.value:
            raise ProfessionalConflict("Only draft prescriptions can be issued.")
        if self.context.membership.role == ProfessionalRole.ASSISTANT.value:
            raise ProfessionalConflict("Access denied")
        prescription.status = PrescriptionStatus.ISSUED.value
        prescription.issued_at = utc_now()
        await self.session.flush()
        await self._record(AuditActionCode.PRESCRIPTION_ISSUED, prescription.id)
        return prescription

    async def get_prescription(self, prescription_id: UUID) -> Prescription:
        self.require("prescriptions.write")
        return await self._prescription(prescription_id)

    async def list_prescriptions(self) -> list[Prescription]:
        self.require("prescriptions.write")
        return list(
            (
                await self.session.scalars(
                    select(Prescription)
                    .where(
                        Prescription.tenant_id == self._tenant(),
                        Prescription.workspace_id == self._workspace(),
                    )
                    .order_by(Prescription.created_at.desc())
                )
            ).all()
        )

    async def prescription_detail(self, prescription_id: UUID) -> dict:
        prescription = await self._prescription(prescription_id)
        lines = list(
            (
                await self.session.scalars(
                    select(PrescriptionLine)
                    .where(
                        PrescriptionLine.tenant_id == self._tenant(),
                        PrescriptionLine.workspace_id == self._workspace(),
                        PrescriptionLine.prescription_id == prescription.id,
                    )
                    .order_by(PrescriptionLine.created_at)
                )
            ).all()
        )
        return {
            "id": prescription.id,
            "patient_id": prescription.patient_id,
            "prescriber_profile_id": prescription.prescriber_profile_id,
            "encounter_id": prescription.encounter_id,
            "prescription_number": prescription.prescription_number,
            "issued_at": prescription.issued_at,
            "status": prescription.status,
            "notes": prescription.notes,
            "created_at": prescription.created_at,
            "updated_at": prescription.updated_at,
            "lines": lines,
        }

    async def prescription_print(self, prescription_id: UUID) -> str:
        prescription = await self._prescription(prescription_id)
        if prescription.status != PrescriptionStatus.ISSUED.value:
            raise ProfessionalConflict("Only issued prescriptions can be printed.")
        lines = list(
            (
                await self.session.scalars(
                    select(PrescriptionLine).where(
                        PrescriptionLine.tenant_id == self._tenant(),
                        PrescriptionLine.workspace_id == self._workspace(),
                        PrescriptionLine.prescription_id == prescription.id,
                    )
                )
            ).all()
        )
        patient = await self.get_patient(prescription.patient_id)
        header = (
            "<!doctype html><html><head><meta charset='utf-8'><title>Prescription</title>"
            "<style>body{font:16px system-ui;max-width:760px;margin:40px auto;color:#18212b}"
            "h1{font-size:24px}.line{padding:12px 0;border-bottom:1px solid #ddd}"
            ".signature{margin-top:80px}"
            "</style></head><body><h1>Medical prescription</h1><p><strong>Practice:</strong> "
        )
        body = (
            html.escape(self.context.practice.display_name)
            + "</p><p><strong>Doctor:</strong>"
            + html.escape(
                self.context.profile.full_name if self.context.profile else "Authorized clinician"
            )
            + "</p><p><strong>Patient:</strong>"
            + html.escape(f"{patient.first_name} {patient.last_name}")
            + "</p><p><strong>Prescription number:</strong>"
            + html.escape(prescription.prescription_number)
            + "</p><p><strong>Issued:</strong>"
            + html.escape(str(prescription.issued_at or prescription.created_at))
            + "</p>"
        )
        rendered_lines = "".join(
            f"<div class='line'><strong>{html.escape(line.medicine_name_snapshot)}</strong>"
            f"<br>{html.escape(line.strength or '')} {html.escape(line.form or '')}"
            f"<br>Quantity: {line.quantity}<br>{html.escape(line.dosage_instructions)} "
            f"{html.escape(line.duration or '')}</div>"
            for line in lines
        )
        footer = (
            f"<p>{html.escape(prescription.notes or '')}</p>"
            "<div class='signature'>Signature: __________________________</div></body></html>"
        )
        return header + body + rendered_lines + footer

    async def search_medicines(self, search: str | None) -> list[dict]:
        statement = (
            select(Product, Manufacturer)
            .outerjoin(
                Manufacturer,
                and_(
                    Manufacturer.id == Product.manufacturer_id,
                    Manufacturer.tenant_id == Product.tenant_id,
                ),
            )
            .where(
                Product.tenant_id == self._tenant(),
                Product.category == "medicine",
                Product.status == ProductStatus.ACTIVE.value,
            )
        )
        if search:
            term = f"%{search.strip()}%"
            statement = statement.where(
                or_(
                    Product.commercial_name.ilike(term),
                    Product.generic_name.ilike(term),
                    Product.strength.ilike(term),
                    Product.dosage_form.ilike(term),
                    Manufacturer.name.ilike(term),
                )
            )
        result = await self.session.execute(statement.order_by(Product.commercial_name).limit(50))
        return [
            {
                "id": product.id,
                "product_code": product.product_code,
                "name": product.commercial_name,
                "generic_name": product.generic_name,
                "manufacturer": manufacturer.name if manufacturer else None,
                "strength": product.strength,
                "form": product.dosage_form,
            }
            for product, manufacturer in result.all()
        ]

    async def medicine_availability(self, product_id: UUID) -> list[dict]:
        statement = (
            select(
                Pharmacy,
                PharmacyProduct,
                PharmacyInventoryBalance,
                PharmacyInventoryBatch,
                PharmacyInventorySettings,
            )
            .join(
                PharmacyProduct,
                and_(
                    PharmacyProduct.pharmacy_id == Pharmacy.id,
                    PharmacyProduct.tenant_id == Pharmacy.tenant_id,
                ),
            )
            .join(
                PharmacyInventoryBalance,
                and_(
                    PharmacyInventoryBalance.pharmacy_product_id == PharmacyProduct.id,
                    PharmacyInventoryBalance.pharmacy_id == Pharmacy.id,
                    PharmacyInventoryBalance.tenant_id == Pharmacy.tenant_id,
                ),
            )
            .join(
                PharmacyInventoryBatch,
                and_(
                    PharmacyInventoryBatch.id == PharmacyInventoryBalance.batch_id,
                    PharmacyInventoryBatch.pharmacy_product_id == PharmacyProduct.id,
                    PharmacyInventoryBatch.pharmacy_id == Pharmacy.id,
                    PharmacyInventoryBatch.tenant_id == Pharmacy.tenant_id,
                ),
            )
            .join(
                PharmacyInventorySettings,
                and_(
                    PharmacyInventorySettings.pharmacy_id == Pharmacy.id,
                    PharmacyInventorySettings.tenant_id == Pharmacy.tenant_id,
                ),
            )
            .where(
                Pharmacy.tenant_id == self._tenant(),
                Pharmacy.status == PharmacyStatus.ACTIVE.value,
                PharmacyProduct.active.is_(True),
                PharmacyProduct.catalog_product_id == product_id,
                PharmacyInventorySettings.market_visibility == "market_availability_only",
                PharmacyInventoryBalance.quantity > 0,
                PharmacyInventoryBatch.expiry_date >= func.current_date(),
                PharmacyInventoryBatch.disposed_at.is_(None),
            )
        )
        result = await self.session.execute(statement)
        unique: dict[UUID, dict] = {}
        for pharmacy, *_ in result.all():
            unique[pharmacy.id] = {
                "pharmacy_id": pharmacy.id,
                "pharmacy_name": pharmacy.trade_name or pharmacy.legal_name,
                "area": pharmacy.locality or pharmacy.region_name,
                "address": pharmacy.postal_address,
                "phone": pharmacy.business_phone,
                "availability": "Available",
            }
        return list(unique.values())

    async def _profile(self) -> ProfessionalProfile:
        profile = await self.session.scalar(
            select(ProfessionalProfile).where(
                ProfessionalProfile.tenant_id == self._tenant(),
                ProfessionalProfile.workspace_id == self._workspace(),
                ProfessionalProfile.portal_user_id == self.context.user.id,
                ProfessionalProfile.active.is_(True),
            )
        )
        if profile is None:
            raise ProfessionalConflict("Professional profile is not active.")
        return profile

    async def _prescription(self, prescription_id: UUID) -> Prescription:
        item = await self.session.scalar(
            select(Prescription).where(
                Prescription.id == prescription_id,
                Prescription.tenant_id == self._tenant(),
                Prescription.workspace_id == self._workspace(),
            )
        )
        if item is None:
            raise ProfessionalNotFound
        return item

    async def _prescriptions(self, patient_id: UUID) -> list[Prescription]:
        return list(
            (
                await self.session.scalars(
                    select(Prescription)
                    .where(
                        Prescription.tenant_id == self._tenant(),
                        Prescription.workspace_id == self._workspace(),
                        Prescription.patient_id == patient_id,
                    )
                    .order_by(Prescription.created_at.desc())
                )
            ).all()
        )

    async def _record(self, action: AuditActionCode, target_id: UUID) -> None:
        await self.audit.record_event(
            tenant_id=self._tenant(),
            actor_user_id=self.context.user.id,
            action_code=action,
            target_type="clinical_record",
            target_id=target_id,
            request_id=self.request_id,
        )

    def _tenant(self) -> UUID:
        return self.context.user.tenant_id

    def _workspace(self) -> UUID:
        return self.context.workspace.id


class ProfessionalAdminService:
    """Internal owner workflow for provisioning professional workspaces only."""

    def __init__(
        self, session: AsyncSession, settings: Settings, actor_user_id: UUID, request_id: str
    ) -> None:
        self.session = session
        self.settings = settings
        self.actor_user_id = actor_user_id
        self.request_id = request_id
        self.email_provider = get_email_provider(settings)

    async def create_practice(self, tenant_id: UUID, data) -> MedicalPractice:
        workspace = CustomerWorkspace(
            tenant_id=tenant_id,
            workspace_type=WorkspaceType.MEDICAL_PRACTICE.value,
            display_name=data.display_name,
            legal_name=data.legal_name,
            status="active",
        )
        self.session.add(workspace)
        await self.session.flush()
        practice = MedicalPractice(
            tenant_id=tenant_id,
            workspace_id=workspace.id,
            display_name=data.display_name,
            legal_name=data.legal_name,
            address=data.address,
            phone=data.phone,
            specialty_category=data.specialty_category,
        )
        self.session.add(practice)
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.PROFESSIONAL_WORKSPACE_CREATED, workspace.id)
        return practice

    async def list_practices(self, tenant_id: UUID) -> list[MedicalPractice]:
        result = await self.session.scalars(
            select(MedicalPractice)
            .where(MedicalPractice.tenant_id == tenant_id)
            .order_by(MedicalPractice.display_name)
        )
        return list(result.all())

    async def create_invitation(
        self, tenant_id: UUID, workspace_id: UUID, data
    ) -> tuple[ProfessionalInvitation, str]:
        workspace, _ = await ProfessionalAuthService(
            self.session, self.settings
        )._workspace_practice(tenant_id, workspace_id)
        if workspace.workspace_type != WorkspaceType.MEDICAL_PRACTICE.value:
            raise ProfessionalNotFound
        raw_token = secrets.token_urlsafe(32)
        invitation = ProfessionalInvitation(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            email=data.email,
            normalized_email=normalize_email(data.email),
            role=data.role.value,
            full_name=data.full_name,
            specialty=data.specialty,
            professional_title=data.professional_title,
            registration_identifier=data.registration_identifier,
            token_hash=_token_hash(raw_token),
            created_by=self.actor_user_id,
            expires_at=utc_now() + timedelta(seconds=self.settings.portal_invitation_ttl_seconds),
        )
        self.session.add(invitation)
        await self.session.flush()
        await CommunicationService(self.session, self.settings).enqueue_email(
            tenant_id=tenant_id,
            recipient_type="professional_invitation",
            recipient_id=invitation.id,
            template_key="professional_invitation",
            provider=self.email_provider.name,
            deduplication_key=f"professional:invitation:{invitation.id}",
            payload={"recipient": invitation.email, "token": raw_token},
        )
        await self._record(
            tenant_id, AuditActionCode.PROFESSIONAL_INVITATION_CREATED, invitation.id
        )
        return invitation, raw_token

    async def _record(self, tenant_id: UUID, action: AuditActionCode, target_id: UUID) -> None:
        await AuditService(self.session).record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=action,
            target_type="professional_workspace",
            target_id=target_id,
            request_id=self.request_id,
        )
