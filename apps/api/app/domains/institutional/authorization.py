"""Institutional RBAC and explicit care-scope rules."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import and_, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApplicationError
from app.domains.customer_segments.models import CustomerWorkspace, WorkspaceMembership
from app.domains.institutional.models import (
    CareEpisode,
    InstitutionDepartmentMembership,
    PatientCareAssignment,
)

INSTITUTIONAL_CAPABILITIES = {
    "facility_admin": frozenset(
        {
            "institution.workspace.manage",
            "institution.departments.manage",
            "institution.members.manage",
            "institution.inventory.read",
            "institution.inventory.manage",
            "institution.procurement.read",
            "institution.commercial.catalog.read",
            "institution.commercial.orders.read",
            "institution.commercial.orders.submit",
            "institution.commercial.orders.confirm",
            "institution.commercial.orders.fulfill",
            "institution.commercial.account.manage",
            "institution.commercial.pricing.manage",
            "institution.assets.read",
            "institution.assets.manage",
        }
    ),
    "medical_director": frozenset(
        {
            "institution.clinical.oversight",
            "institution.patient.read",
            "institution.patient.manage",
            "institution.episode.manage",
            "institution.referral.manage",
            "institution.members.manage",
            "institution.procurement.read",
            "institution.procurement.approve",
            "institution.commercial.catalog.read",
            "institution.commercial.orders.read",
            "institution.commercial.orders.submit",
            "institution.commercial.orders.confirm",
            "institution.commercial.orders.fulfill",
            "institution.commercial.finance.read",
            "institution.inventory.read",
            "institution.assets.read",
            "institution.assets.manage",
        }
    ),
    "doctor": frozenset(
        {
            "institution.patient.read",
            "institution.patient.manage",
            "institution.episode.manage",
            "institution.referral.manage",
            "institution.prescription.issue",
            "institution.inventory.read",
        }
    ),
    "nurse": frozenset(
        {
            "institution.patient.read",
            "institution.episode.manage",
            "institution.referral.manage",
            "institution.inventory.read",
        }
    ),
    "pharmacist": frozenset(
        {
            "institution.patient.read",
            "institution.prescription.read",
            "institution.inventory.read",
            "institution.inventory.manage",
            "institution.inventory.transfer",
            "institution.procurement.read",
            "institution.commercial.catalog.read",
            "institution.commercial.orders.read",
        }
    ),
    "procurement_officer": frozenset(
        {
            "institution.procurement.read",
            "institution.procurement.manage",
            "institution.procurement.approve",
            "institution.commercial.catalog.read",
            "institution.commercial.orders.read",
            "institution.commercial.orders.submit",
            "institution.commercial.orders.confirm",
            "institution.commercial.orders.fulfill",
            "institution.commercial.pricing.manage",
            "institution.inventory.read",
        }
    ),
    "inventory_manager": frozenset(
        {
            "institution.inventory.read",
            "institution.inventory.manage",
            "institution.inventory.transfer",
            "institution.procurement.read",
            "institution.commercial.catalog.read",
            "institution.commercial.orders.read",
        }
    ),
    "finance_viewer": frozenset(
        {"institution.commercial.orders.read", "institution.commercial.finance.read"}
    ),
    "finance_manager": frozenset(
        {
            "institution.commercial.orders.read",
            "institution.commercial.finance.read",
            "institution.commercial.finance.manage",
        }
    ),
    "biomedical_engineer": frozenset(
        {"institution.assets.read", "institution.assets.manage", "institution.maintenance.manage"}
    ),
    "assistant": frozenset(
        {"institution.patient.read", "institution.episode.read", "institution.inventory.read"}
    ),
}


@dataclass(frozen=True, slots=True)
class InstitutionalContext:
    user_id: UUID
    tenant_id: UUID
    email: str
    workspace: CustomerWorkspace
    membership: WorkspaceMembership

    @property
    def capabilities(self) -> frozenset[str]:
        return INSTITUTIONAL_CAPABILITIES.get(self.membership.role, frozenset())

    def require(self, capability: str) -> None:
        if capability not in self.capabilities:
            raise ApplicationError(code="forbidden", message="Access denied", status_code=403)


async def require_patient_scope(
    session: AsyncSession, context: InstitutionalContext, patient_id: UUID
) -> None:
    context.require("institution.patient.read")
    if "institution.clinical.oversight" in context.capabilities:
        return
    assigned = await session.scalar(
        select(
            exists().where(
                and_(
                    PatientCareAssignment.tenant_id == context.tenant_id,
                    PatientCareAssignment.workspace_id == context.workspace.id,
                    PatientCareAssignment.patient_id == patient_id,
                    PatientCareAssignment.portal_user_id == context.user_id,
                    PatientCareAssignment.active.is_(True),
                )
            )
        )
    )
    departmental = await session.scalar(
        select(
            exists().where(
                and_(
                    CareEpisode.tenant_id == context.tenant_id,
                    CareEpisode.workspace_id == context.workspace.id,
                    CareEpisode.patient_id == patient_id,
                    CareEpisode.status == "open",
                    CareEpisode.department_id == InstitutionDepartmentMembership.department_id,
                    InstitutionDepartmentMembership.tenant_id == context.tenant_id,
                    InstitutionDepartmentMembership.workspace_id == context.workspace.id,
                    InstitutionDepartmentMembership.portal_user_id == context.user_id,
                    InstitutionDepartmentMembership.active.is_(True),
                )
            )
        )
    )
    if not assigned and not departmental:
        raise ApplicationError(
            code="forbidden",
            message="Patient access is limited to the assigned care team",
            status_code=403,
        )
