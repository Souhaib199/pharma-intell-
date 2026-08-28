from uuid import uuid4

import pytest

from app.core.errors import ApplicationError
from app.domains.customer_segments.models import CustomerWorkspace, WorkspaceMembership
from app.domains.institutional.authorization import INSTITUTIONAL_CAPABILITIES, InstitutionalContext
from app.main import create_app


def test_institutional_roles_keep_facility_admin_out_of_clinical_records() -> None:
    assert "institution.patient.read" not in INSTITUTIONAL_CAPABILITIES["facility_admin"]
    assert "institution.patient.read" in INSTITUTIONAL_CAPABILITIES["doctor"]
    assert "institution.prescription.issue" not in INSTITUTIONAL_CAPABILITIES["nurse"]


def test_institutional_context_exposes_workspace_capabilities() -> None:
    workspace = CustomerWorkspace(
        tenant_id=uuid4(), workspace_type="hospital", display_name="Test Hospital"
    )
    membership = WorkspaceMembership(
        tenant_id=workspace.tenant_id,
        workspace_id=workspace.id,
        portal_user_id=uuid4(),
        role="facility_admin",
    )
    context = InstitutionalContext(
        membership.portal_user_id,
        workspace.tenant_id,
        "admin@example.invalid",
        workspace,
        membership,
    )
    assert "institution.departments.manage" in context.capabilities
    assert "institution.patient.read" not in context.capabilities
    with pytest.raises(ApplicationError):
        context.require("institution.patient.read")


def test_institutional_api_surface_is_registered() -> None:
    paths = set(create_app().openapi()["paths"])
    assert "/api/v1/institution/login" in paths
    assert "/api/v1/institution/inventory/receive" in paths
    assert "/api/v1/institution/procurement/{request_id}/decision" in paths
