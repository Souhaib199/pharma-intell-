"""Use cases for institutional workspaces."""

import secrets
from datetime import timedelta
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.mixins import utc_now
from app.domains.customer_segments.models import CustomerWorkspace, WorkspaceMembership
from app.domains.equipment.models import EquipmentAsset
from app.domains.institutional.authorization import InstitutionalContext, require_patient_scope
from app.domains.institutional.models import (
    CareEpisode,
    EpisodeStatus,
    InstitutionalReferral,
    InstitutionDepartment,
    InstitutionDepartmentMembership,
    InstitutionInventoryBalance,
    InstitutionInventoryBatch,
    InstitutionInventoryItem,
    InstitutionInventoryLocation,
    InstitutionInventoryMovement,
    InstitutionProcurementApproval,
    InstitutionProcurementLine,
    InstitutionProcurementRequest,
    PatientCareAssignment,
    ProcurementStatus,
)
from app.domains.institutional.schemas import (
    CareAssignmentCreate,
    DepartmentCreate,
    DepartmentMemberCreate,
    EpisodeCreate,
    InventoryItemCreate,
    InventoryLocationCreate,
    InventoryOutputCreate,
    InventoryReceiptCreate,
    InventoryTransferCreate,
    ProcurementRequestCreate,
    ReferralCreate,
)
from app.domains.portal.models import PortalSession, PortalUser, PortalUserStatus
from app.domains.professional.models import Patient
from app.domains.users.schemas import normalize_email
from app.services.authentication import hash_session_token
from app.services.passwords import PasswordHasherService


class InstitutionalNotFound(Exception):
    pass


class InstitutionalConflict(Exception):
    pass


class InstitutionalService:
    def __init__(self, session: AsyncSession, context: InstitutionalContext) -> None:
        self.session = session
        self.context = context

    async def list_workspaces(self) -> list[dict]:
        result = await self.session.execute(
            select(CustomerWorkspace, WorkspaceMembership)
            .join(
                WorkspaceMembership,
                and_(
                    WorkspaceMembership.tenant_id == CustomerWorkspace.tenant_id,
                    WorkspaceMembership.workspace_id == CustomerWorkspace.id,
                ),
            )
            .where(
                WorkspaceMembership.tenant_id == self.context.tenant_id,
                WorkspaceMembership.portal_user_id == self.context.user_id,
                WorkspaceMembership.status == "active",
                CustomerWorkspace.workspace_type.in_(("clinic", "hospital")),
                CustomerWorkspace.status == "active",
            )
            .order_by(CustomerWorkspace.display_name)
        )
        return [
            {
                "id": workspace.id,
                "workspace_type": workspace.workspace_type,
                "display_name": workspace.display_name,
                "role": membership.role,
                "capabilities": sorted(
                    __import__(
                        "app.domains.institutional.authorization",
                        fromlist=["INSTITUTIONAL_CAPABILITIES"],
                    ).INSTITUTIONAL_CAPABILITIES.get(membership.role, frozenset())
                ),
            }
            for workspace, membership in result.all()
        ]

    async def departments(self) -> list[InstitutionDepartment]:
        return list(
            (
                await self.session.scalars(
                    select(InstitutionDepartment)
                    .where(
                        InstitutionDepartment.tenant_id == self.context.tenant_id,
                        InstitutionDepartment.workspace_id == self.context.workspace.id,
                    )
                    .order_by(InstitutionDepartment.name)
                )
            ).all()
        )

    async def create_department(self, data: DepartmentCreate) -> InstitutionDepartment:
        self.context.require("institution.departments.manage")
        department = InstitutionDepartment(
            tenant_id=self.context.tenant_id,
            workspace_id=self.context.workspace.id,
            **data.model_dump(),
        )
        self.session.add(department)
        await self.session.flush()
        return department

    async def add_department_member(
        self, department_id: UUID, data: DepartmentMemberCreate
    ) -> InstitutionDepartmentMembership:
        self.context.require("institution.members.manage")
        await self._department(department_id)
        membership = await self.session.scalar(
            select(WorkspaceMembership).where(
                WorkspaceMembership.tenant_id == self.context.tenant_id,
                WorkspaceMembership.workspace_id == self.context.workspace.id,
                WorkspaceMembership.portal_user_id == data.portal_user_id,
                WorkspaceMembership.status == "active",
            )
        )
        if membership is None:
            raise InstitutionalNotFound
        row = InstitutionDepartmentMembership(
            tenant_id=self.context.tenant_id,
            workspace_id=self.context.workspace.id,
            department_id=department_id,
            portal_user_id=data.portal_user_id,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def assign_patient(self, data: CareAssignmentCreate) -> PatientCareAssignment:
        self.context.require("institution.members.manage")
        await self._patient(data.patient_id)
        await self._department(data.department_id)
        member = await self.session.scalar(
            select(WorkspaceMembership).where(
                WorkspaceMembership.tenant_id == self.context.tenant_id,
                WorkspaceMembership.workspace_id == self.context.workspace.id,
                WorkspaceMembership.portal_user_id == data.portal_user_id,
                WorkspaceMembership.status == "active",
            )
        )
        if member is None:
            raise InstitutionalNotFound
        row = PatientCareAssignment(
            tenant_id=self.context.tenant_id,
            workspace_id=self.context.workspace.id,
            assigned_at=utc_now(),
            **data.model_dump(),
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def patients(self) -> list[Patient]:
        self.context.require("institution.patient.read")
        query = select(Patient).where(
            Patient.tenant_id == self.context.tenant_id,
            Patient.workspace_id == self.context.workspace.id,
        )
        if "institution.clinical.oversight" not in self.context.capabilities:
            query = query.where(
                (
                    Patient.id.in_(
                        select(PatientCareAssignment.patient_id).where(
                            PatientCareAssignment.tenant_id == self.context.tenant_id,
                            PatientCareAssignment.workspace_id == self.context.workspace.id,
                            PatientCareAssignment.portal_user_id == self.context.user_id,
                            PatientCareAssignment.active.is_(True),
                        )
                    )
                )
                | (
                    Patient.id.in_(
                        select(CareEpisode.patient_id)
                        .join(
                            InstitutionDepartmentMembership,
                            and_(
                                InstitutionDepartmentMembership.department_id
                                == CareEpisode.department_id,
                                InstitutionDepartmentMembership.tenant_id == CareEpisode.tenant_id,
                                InstitutionDepartmentMembership.workspace_id
                                == CareEpisode.workspace_id,
                            ),
                        )
                        .where(
                            CareEpisode.tenant_id == self.context.tenant_id,
                            CareEpisode.workspace_id == self.context.workspace.id,
                            CareEpisode.status == "open",
                            InstitutionDepartmentMembership.portal_user_id == self.context.user_id,
                            InstitutionDepartmentMembership.active.is_(True),
                        )
                    )
                )
            )
        return list(
            (
                await self.session.scalars(query.order_by(Patient.last_name, Patient.first_name))
            ).all()
        )

    async def create_episode(self, data: EpisodeCreate) -> CareEpisode:
        self.context.require("institution.episode.manage")
        await require_patient_scope(self.session, self.context, data.patient_id)
        await self._department(data.department_id)
        episode = CareEpisode(
            tenant_id=self.context.tenant_id,
            workspace_id=self.context.workspace.id,
            **data.model_dump(),
        )
        self.session.add(episode)
        await self.session.flush()
        return episode

    async def close_episode(self, episode_id: UUID) -> CareEpisode:
        self.context.require("institution.episode.manage")
        episode = await self._episode(episode_id)
        await require_patient_scope(self.session, self.context, episode.patient_id)
        if episode.status != EpisodeStatus.OPEN.value:
            raise InstitutionalConflict("Only open episodes can be closed.")
        episode.status = EpisodeStatus.CLOSED.value
        episode.ended_at = utc_now()
        return episode

    async def referrals(self) -> list[InstitutionalReferral]:
        self.context.require("institution.referral.manage")
        return list(
            (
                await self.session.scalars(
                    select(InstitutionalReferral)
                    .where(
                        InstitutionalReferral.tenant_id == self.context.tenant_id,
                        InstitutionalReferral.source_workspace_id == self.context.workspace.id,
                    )
                    .order_by(InstitutionalReferral.created_at.desc())
                )
            ).all()
        )

    async def create_referral(self, data: ReferralCreate) -> InstitutionalReferral:
        self.context.require("institution.referral.manage")
        await require_patient_scope(self.session, self.context, data.patient_id)
        await self._department(data.source_department_id)
        if data.target_workspace_id is None and data.target_department_id is not None:
            raise InstitutionalConflict("A target department requires a target workspace.")
        if data.target_workspace_id is not None:
            target_workspace = await self.session.scalar(
                select(CustomerWorkspace).where(
                    CustomerWorkspace.tenant_id == self.context.tenant_id,
                    CustomerWorkspace.id == data.target_workspace_id,
                    CustomerWorkspace.workspace_type.in_(("clinic", "hospital")),
                    CustomerWorkspace.status == "active",
                )
            )
            if target_workspace is None:
                raise InstitutionalNotFound
            if (
                data.target_department_id is not None
                and data.target_workspace_id == self.context.workspace.id
            ):
                await self._department(data.target_department_id)
        row = InstitutionalReferral(
            tenant_id=self.context.tenant_id,
            source_workspace_id=self.context.workspace.id,
            referring_portal_user_id=self.context.user_id,
            **data.model_dump(),
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def inventory_items(self) -> list[InstitutionInventoryItem]:
        self.context.require("institution.inventory.read")
        return list(
            (
                await self.session.scalars(
                    select(InstitutionInventoryItem)
                    .where(
                        InstitutionInventoryItem.tenant_id == self.context.tenant_id,
                        InstitutionInventoryItem.workspace_id == self.context.workspace.id,
                    )
                    .order_by(InstitutionInventoryItem.name)
                )
            ).all()
        )

    async def create_inventory_item(self, data: InventoryItemCreate) -> InstitutionInventoryItem:
        self.context.require("institution.inventory.manage")
        row = InstitutionInventoryItem(
            tenant_id=self.context.tenant_id,
            workspace_id=self.context.workspace.id,
            **data.model_dump(),
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def inventory_locations(self) -> list[InstitutionInventoryLocation]:
        self.context.require("institution.inventory.read")
        return list(
            (
                await self.session.scalars(
                    select(InstitutionInventoryLocation)
                    .where(
                        InstitutionInventoryLocation.tenant_id == self.context.tenant_id,
                        InstitutionInventoryLocation.workspace_id == self.context.workspace.id,
                    )
                    .order_by(InstitutionInventoryLocation.name)
                )
            ).all()
        )

    async def create_inventory_location(
        self, data: InventoryLocationCreate
    ) -> InstitutionInventoryLocation:
        self.context.require("institution.inventory.manage")
        if data.department_id is not None:
            await self._department(data.department_id)
        row = InstitutionInventoryLocation(
            tenant_id=self.context.tenant_id,
            workspace_id=self.context.workspace.id,
            **data.model_dump(),
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def receive_inventory(self, data: InventoryReceiptCreate) -> InstitutionInventoryMovement:
        self.context.require("institution.inventory.manage")
        await self._item(data.item_id)
        await self._location(data.location_id)
        batch = await self.session.scalar(
            select(InstitutionInventoryBatch).where(
                InstitutionInventoryBatch.tenant_id == self.context.tenant_id,
                InstitutionInventoryBatch.workspace_id == self.context.workspace.id,
                InstitutionInventoryBatch.item_id == data.item_id,
                InstitutionInventoryBatch.lot_number == data.lot_number,
            )
        )
        if batch is None:
            batch = InstitutionInventoryBatch(
                tenant_id=self.context.tenant_id,
                workspace_id=self.context.workspace.id,
                item_id=data.item_id,
                lot_number=data.lot_number,
                expiry_date=data.expiry_date,
                received_date=data.received_date,
                source_reference=data.source_reference,
            )
            self.session.add(batch)
            await self.session.flush()
        balance = await self._balance(data.location_id, batch.id, create=True)
        balance.quantity += data.quantity
        movement = InstitutionInventoryMovement(
            tenant_id=self.context.tenant_id,
            workspace_id=self.context.workspace.id,
            item_id=data.item_id,
            batch_id=batch.id,
            to_location_id=data.location_id,
            actor_portal_user_id=self.context.user_id,
            movement_type="receipt",
            quantity=data.quantity,
            reference=data.source_reference,
        )
        self.session.add(movement)
        await self.session.flush()
        return movement

    async def transfer_inventory(
        self, data: InventoryTransferCreate
    ) -> InstitutionInventoryMovement:
        self.context.require("institution.inventory.transfer")
        await self._item(data.item_id)
        await self._location(data.from_location_id)
        await self._location(data.to_location_id)
        batch = await self.session.scalar(
            select(InstitutionInventoryBatch).where(
                InstitutionInventoryBatch.tenant_id == self.context.tenant_id,
                InstitutionInventoryBatch.workspace_id == self.context.workspace.id,
                InstitutionInventoryBatch.id == data.batch_id,
                InstitutionInventoryBatch.item_id == data.item_id,
            )
        )
        if batch is None:
            raise InstitutionalNotFound
        source = await self._balance(data.from_location_id, data.batch_id)
        if source is None or source.quantity < data.quantity:
            raise InstitutionalConflict("Insufficient institutional stock.")
        source.quantity -= data.quantity
        destination = await self._balance(data.to_location_id, data.batch_id, create=True)
        destination.quantity += data.quantity
        movement = InstitutionInventoryMovement(
            tenant_id=self.context.tenant_id,
            workspace_id=self.context.workspace.id,
            item_id=data.item_id,
            batch_id=data.batch_id,
            from_location_id=data.from_location_id,
            to_location_id=data.to_location_id,
            actor_portal_user_id=self.context.user_id,
            movement_type="transfer_in",
            quantity=data.quantity,
            reference=data.reference,
        )
        self.session.add(movement)
        await self.session.flush()
        return movement

    async def consume_inventory(self, data: InventoryOutputCreate) -> InstitutionInventoryMovement:
        self.context.require("institution.inventory.manage")
        await self._item(data.item_id)
        await self._location(data.location_id)
        batch = await self.session.scalar(
            select(InstitutionInventoryBatch).where(
                InstitutionInventoryBatch.tenant_id == self.context.tenant_id,
                InstitutionInventoryBatch.workspace_id == self.context.workspace.id,
                InstitutionInventoryBatch.id == data.batch_id,
                InstitutionInventoryBatch.item_id == data.item_id,
                InstitutionInventoryBatch.status == "usable",
            )
        )
        if batch is None:
            raise InstitutionalNotFound
        source = await self._balance(data.location_id, data.batch_id)
        if source is None or source.quantity < data.quantity:
            raise InstitutionalConflict("Insufficient institutional stock.")
        source.quantity -= data.quantity
        movement = InstitutionInventoryMovement(
            tenant_id=self.context.tenant_id,
            workspace_id=self.context.workspace.id,
            item_id=data.item_id,
            batch_id=data.batch_id,
            from_location_id=data.location_id,
            actor_portal_user_id=self.context.user_id,
            movement_type="consumption",
            quantity=data.quantity,
            reference=data.reference,
        )
        self.session.add(movement)
        await self.session.flush()
        return movement

    async def movements(self) -> list[InstitutionInventoryMovement]:
        self.context.require("institution.inventory.read")
        return list(
            (
                await self.session.scalars(
                    select(InstitutionInventoryMovement)
                    .where(
                        InstitutionInventoryMovement.tenant_id == self.context.tenant_id,
                        InstitutionInventoryMovement.workspace_id == self.context.workspace.id,
                    )
                    .order_by(InstitutionInventoryMovement.created_at.desc())
                    .limit(100)
                )
            ).all()
        )

    async def procurement(self) -> list[InstitutionProcurementRequest]:
        self.context.require("institution.procurement.read")
        return list(
            (
                await self.session.scalars(
                    select(InstitutionProcurementRequest)
                    .where(
                        InstitutionProcurementRequest.tenant_id == self.context.tenant_id,
                        InstitutionProcurementRequest.workspace_id == self.context.workspace.id,
                    )
                    .order_by(InstitutionProcurementRequest.created_at.desc())
                )
            ).all()
        )

    async def create_procurement(
        self, data: ProcurementRequestCreate
    ) -> InstitutionProcurementRequest:
        self.context.require("institution.procurement.manage")
        await self._department(data.department_id)
        request = InstitutionProcurementRequest(
            tenant_id=self.context.tenant_id,
            workspace_id=self.context.workspace.id,
            requested_by_portal_user_id=self.context.user_id,
            department_id=data.department_id,
            priority=data.priority,
            needed_by=data.needed_by,
            notes=data.notes,
        )
        self.session.add(request)
        await self.session.flush()
        for line_data in data.lines:
            if line_data.item_id is not None:
                await self._item(line_data.item_id)
            self.session.add(
                InstitutionProcurementLine(
                    tenant_id=self.context.tenant_id,
                    workspace_id=self.context.workspace.id,
                    request_id=request.id,
                    **line_data.model_dump(),
                )
            )
        await self.session.flush()
        return request

    async def submit_procurement(self, request_id: UUID) -> InstitutionProcurementRequest:
        self.context.require("institution.procurement.manage")
        request = await self._procurement(request_id)
        if request.status != ProcurementStatus.DRAFT.value:
            raise InstitutionalConflict("Only draft requests can be submitted.")
        request.status = ProcurementStatus.SUBMITTED.value
        self.session.add(
            InstitutionProcurementApproval(
                tenant_id=self.context.tenant_id,
                workspace_id=self.context.workspace.id,
                request_id=request.id,
                stage="department",
            )
        )
        await self.session.flush()
        return request

    async def decide_procurement(
        self, request_id: UUID, status: str, notes: str | None
    ) -> InstitutionProcurementRequest:
        self.context.require("institution.procurement.approve")
        request = await self._procurement(request_id)
        if request.requested_by_portal_user_id == self.context.user_id:
            raise InstitutionalConflict("A requester cannot approve their own request.")
        if request.status not in (
            ProcurementStatus.SUBMITTED.value,
            ProcurementStatus.UNDER_REVIEW.value,
        ):
            raise InstitutionalConflict("This procurement request is not awaiting approval.")
        request.status = (
            ProcurementStatus.APPROVED.value
            if status == "approved"
            else ProcurementStatus.REJECTED.value
        )
        self.session.add(
            InstitutionProcurementApproval(
                tenant_id=self.context.tenant_id,
                workspace_id=self.context.workspace.id,
                request_id=request.id,
                stage="procurement",
                approver_portal_user_id=self.context.user_id,
                status=status,
                decided_at=utc_now(),
                notes=notes,
            )
        )
        await self.session.flush()
        return request

    async def dashboard(self) -> dict:
        self.context.require("institution.inventory.read")
        return {
            "workspace_id": self.context.workspace.id,
            "departments": await self.session.scalar(
                select(func.count())
                .select_from(InstitutionDepartment)
                .where(
                    InstitutionDepartment.tenant_id == self.context.tenant_id,
                    InstitutionDepartment.workspace_id == self.context.workspace.id,
                )
            ),
            "open_episodes": await self.session.scalar(
                select(func.count())
                .select_from(CareEpisode)
                .where(
                    CareEpisode.tenant_id == self.context.tenant_id,
                    CareEpisode.workspace_id == self.context.workspace.id,
                    CareEpisode.status == "open",
                )
            ),
            "pending_procurement": await self.session.scalar(
                select(func.count())
                .select_from(InstitutionProcurementRequest)
                .where(
                    InstitutionProcurementRequest.tenant_id == self.context.tenant_id,
                    InstitutionProcurementRequest.workspace_id == self.context.workspace.id,
                    InstitutionProcurementRequest.status.in_(("submitted", "under_review")),
                )
            ),
        }

    async def assets(self) -> list[EquipmentAsset]:
        self.context.require("institution.assets.read")
        return list(
            (
                await self.session.scalars(
                    select(EquipmentAsset)
                    .where(
                        EquipmentAsset.tenant_id == self.context.tenant_id,
                        EquipmentAsset.workspace_id == self.context.workspace.id,
                    )
                    .order_by(EquipmentAsset.created_at.desc())
                )
            ).all()
        )

    async def complete_maintenance(self, asset_id: UUID) -> EquipmentAsset:
        self.context.require("institution.maintenance.manage")
        asset = await self.session.scalar(
            select(EquipmentAsset).where(
                EquipmentAsset.tenant_id == self.context.tenant_id,
                EquipmentAsset.workspace_id == self.context.workspace.id,
                EquipmentAsset.id == asset_id,
            )
        )
        if asset is None:
            raise InstitutionalNotFound
        asset.maintenance_status = "current"
        asset.last_maintenance_completed = utc_now()
        return asset

    async def _department(self, department_id: UUID) -> InstitutionDepartment:
        row = await self.session.scalar(
            select(InstitutionDepartment).where(
                InstitutionDepartment.tenant_id == self.context.tenant_id,
                InstitutionDepartment.workspace_id == self.context.workspace.id,
                InstitutionDepartment.id == department_id,
            )
        )
        if row is None:
            raise InstitutionalNotFound
        return row

    async def _patient(self, patient_id: UUID) -> Patient:
        row = await self.session.scalar(
            select(Patient).where(
                Patient.tenant_id == self.context.tenant_id,
                Patient.workspace_id == self.context.workspace.id,
                Patient.id == patient_id,
            )
        )
        if row is None:
            raise InstitutionalNotFound
        return row

    async def _episode(self, episode_id: UUID) -> CareEpisode:
        row = await self.session.scalar(
            select(CareEpisode).where(
                CareEpisode.tenant_id == self.context.tenant_id,
                CareEpisode.workspace_id == self.context.workspace.id,
                CareEpisode.id == episode_id,
            )
        )
        if row is None:
            raise InstitutionalNotFound
        return row

    async def _item(self, item_id: UUID) -> InstitutionInventoryItem:
        row = await self.session.scalar(
            select(InstitutionInventoryItem).where(
                InstitutionInventoryItem.tenant_id == self.context.tenant_id,
                InstitutionInventoryItem.workspace_id == self.context.workspace.id,
                InstitutionInventoryItem.id == item_id,
            )
        )
        if row is None:
            raise InstitutionalNotFound
        return row

    async def _location(self, location_id: UUID) -> InstitutionInventoryLocation:
        row = await self.session.scalar(
            select(InstitutionInventoryLocation).where(
                InstitutionInventoryLocation.tenant_id == self.context.tenant_id,
                InstitutionInventoryLocation.workspace_id == self.context.workspace.id,
                InstitutionInventoryLocation.id == location_id,
            )
        )
        if row is None:
            raise InstitutionalNotFound
        return row

    async def _balance(
        self, location_id: UUID, batch_id: UUID, *, create: bool = False
    ) -> InstitutionInventoryBalance | None:
        row = await self.session.scalar(
            select(InstitutionInventoryBalance)
            .where(
                InstitutionInventoryBalance.tenant_id == self.context.tenant_id,
                InstitutionInventoryBalance.workspace_id == self.context.workspace.id,
                InstitutionInventoryBalance.location_id == location_id,
                InstitutionInventoryBalance.batch_id == batch_id,
            )
            .with_for_update()
        )
        if row is None and create:
            row = InstitutionInventoryBalance(
                tenant_id=self.context.tenant_id,
                workspace_id=self.context.workspace.id,
                location_id=location_id,
                batch_id=batch_id,
            )
            self.session.add(row)
            await self.session.flush()
        return row

    async def _procurement(self, request_id: UUID) -> InstitutionProcurementRequest:
        row = await self.session.scalar(
            select(InstitutionProcurementRequest)
            .where(
                InstitutionProcurementRequest.tenant_id == self.context.tenant_id,
                InstitutionProcurementRequest.workspace_id == self.context.workspace.id,
                InstitutionProcurementRequest.id == request_id,
            )
            .with_for_update()
        )
        if row is None:
            raise InstitutionalNotFound
        return row


class InstitutionalAuthService:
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
    ) -> tuple[InstitutionalContext, str] | None:
        result = await self.session.execute(
            select(PortalUser, WorkspaceMembership, CustomerWorkspace)
            .join(
                WorkspaceMembership,
                and_(
                    WorkspaceMembership.tenant_id == PortalUser.tenant_id,
                    WorkspaceMembership.portal_user_id == PortalUser.id,
                ),
            )
            .join(
                CustomerWorkspace,
                and_(
                    CustomerWorkspace.tenant_id == WorkspaceMembership.tenant_id,
                    CustomerWorkspace.id == WorkspaceMembership.workspace_id,
                ),
            )
            .where(
                PortalUser.normalized_email == normalize_email(email),
                PortalUser.status == PortalUserStatus.ACTIVE.value,
                WorkspaceMembership.status == "active",
                CustomerWorkspace.workspace_type.in_(("clinic", "hospital")),
                CustomerWorkspace.status == "active",
            )
        )
        for user, membership, workspace in result.all():
            if self.passwords.verify_password(password, user.password_hash):
                return await self._context(user, membership, workspace)
        return None

    async def resolve(
        self, raw_token: str | None, workspace_id: UUID | None = None
    ) -> InstitutionalContext | None:
        if not raw_token or len(raw_token) > 512:
            return None
        query = (
            select(PortalUser, WorkspaceMembership, CustomerWorkspace)
            .join(
                PortalSession,
                and_(
                    PortalSession.tenant_id == PortalUser.tenant_id,
                    PortalSession.portal_user_id == PortalUser.id,
                ),
            )
            .join(
                WorkspaceMembership,
                and_(
                    WorkspaceMembership.tenant_id == PortalUser.tenant_id,
                    WorkspaceMembership.portal_user_id == PortalUser.id,
                ),
            )
            .join(
                CustomerWorkspace,
                and_(
                    CustomerWorkspace.tenant_id == WorkspaceMembership.tenant_id,
                    CustomerWorkspace.id == WorkspaceMembership.workspace_id,
                ),
            )
            .where(
                PortalSession.token_hash == hash_session_token(raw_token),
                PortalSession.revoked_at.is_(None),
                PortalSession.expires_at > utc_now(),
                PortalUser.status == PortalUserStatus.ACTIVE.value,
                WorkspaceMembership.status == "active",
                CustomerWorkspace.workspace_type.in_(("clinic", "hospital")),
                CustomerWorkspace.status == "active",
            )
        )
        if workspace_id is not None:
            query = query.where(CustomerWorkspace.id == workspace_id)
        row = (await self.session.execute(query)).first()
        return (await self._context(*row))[0] if row else None

    async def _context(
        self, user: PortalUser, membership: WorkspaceMembership, workspace: CustomerWorkspace
    ) -> tuple[InstitutionalContext, str]:
        raw = secrets.token_urlsafe(32)
        self.session.add(
            PortalSession(
                tenant_id=user.tenant_id,
                portal_user_id=user.id,
                token_hash=hash_session_token(raw),
                expires_at=utc_now() + timedelta(seconds=self.settings.portal_session_ttl_seconds),
            )
        )
        await self.session.flush()
        return InstitutionalContext(user.id, user.tenant_id, user.email, workspace, membership), raw
