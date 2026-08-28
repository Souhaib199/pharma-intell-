from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import HTMLResponse

from app.api.dependencies import (
    get_current_professional_context,
    get_login_throttle,
    get_professional_auth_service,
    get_professional_service,
    require_portal_csrf_token,
)
from app.api.v1.admin._helpers import commit_or_raise
from app.core.config import Settings, get_settings
from app.core.errors import ApplicationError
from app.domains.professional.schemas import (
    AllergyCreate,
    AllergyRead,
    ConditionCreate,
    ConditionRead,
    EncounterCreate,
    EncounterRead,
    MedicationHistoryCreate,
    MedicationHistoryRead,
    PatientCreate,
    PatientPage,
    PatientRead,
    PatientSummaryRead,
    PatientUpdate,
    PrescriptionCreate,
    PrescriptionRead,
    ProfessionalActivationRequest,
    ProfessionalLoginRequest,
    ProfessionalMeRead,
    ProfessionalProfileRead,
    ProfessionalWorkspaceRead,
)
from app.domains.professional.service import (
    ProfessionalAuthService,
    ProfessionalConflict,
    ProfessionalContext,
    ProfessionalNotFound,
    ProfessionalService,
)
from app.services.authentication import generate_csrf_token
from app.services.throttling import LoginThrottleService

router = APIRouter(prefix="/professional", tags=["Professional workspace"])


def _raise(exc: Exception) -> None:
    if isinstance(exc, ProfessionalNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=404
        ) from exc
    if isinstance(exc, ProfessionalConflict):
        message = "Access denied" if str(exc) == "Access denied" else str(exc)
        raise ApplicationError(
            code="forbidden" if message == "Access denied" else "conflict",
            message=message,
            status_code=403 if message == "Access denied" else 409,
        ) from exc
    raise exc


def _cookies(response: Response, settings: Settings, token: str) -> None:
    options = {
        "secure": settings.session_cookie_secure,
        "samesite": settings.session_cookie_samesite,
        "path": "/",
        "max_age": settings.portal_session_ttl_seconds,
    }
    response.set_cookie(settings.portal_session_cookie_name, token, httponly=True, **options)
    response.set_cookie(
        settings.portal_csrf_cookie_name, generate_csrf_token(), httponly=False, **options
    )


def _me(context: ProfessionalContext) -> ProfessionalMeRead:
    workspace = ProfessionalWorkspaceRead(
        id=context.workspace.id,
        workspace_type=context.workspace.workspace_type,
        display_name=context.workspace.display_name,
        legal_name=context.workspace.legal_name,
        role=context.membership.role,
        status=context.workspace.status,
    )
    return ProfessionalMeRead(
        portal_user_id=context.user.id,
        email=context.user.email,
        workspace=workspace,
        profile=ProfessionalProfileRead.model_validate(context.profile)
        if context.profile
        else None,
    )


async def _request(app_request: Request, service: ProfessionalService, action):
    try:
        result = await action()
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise(exc)


@router.post("/login", response_model=ProfessionalMeRead)
async def login(
    data: ProfessionalLoginRequest,
    request: Request,
    response: Response,
    service: Annotated[ProfessionalAuthService, Depends(get_professional_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    throttle: Annotated[LoginThrottleService, Depends(get_login_throttle)],
) -> ProfessionalMeRead:
    source = request.client.host if request.client else "unknown"
    decision = await throttle.record_attempt(data.email, source)
    if not decision.allowed:
        raise ApplicationError(
            code="too_many_attempts",
            message="Too many login attempts. Try again later.",
            status_code=HTTPStatus.TOO_MANY_REQUESTS,
        )
    result = await service.authenticate(data.email, data.password)
    if result is None:
        raise ApplicationError(
            code="invalid_credentials", message="Invalid email or password", status_code=401
        )
    context, token = result
    await throttle.record_success(data.email, source)
    await service.session.commit()
    _cookies(response, settings, token)
    return _me(context)


@router.post("/activate", response_model=ProfessionalMeRead)
async def activate(
    data: ProfessionalActivationRequest,
    response: Response,
    service: Annotated[ProfessionalAuthService, Depends(get_professional_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProfessionalMeRead:
    try:
        context, token = await service.accept_invitation(data.token, data.password)
        await service.session.commit()
    except Exception as exc:
        _raise(exc)
    _cookies(response, settings, token)
    return _me(context)


@router.get("/me", response_model=ProfessionalMeRead)
async def me(
    context: Annotated[ProfessionalContext, Depends(get_current_professional_context)],
) -> ProfessionalMeRead:
    return _me(context)


@router.get("/workspaces", response_model=list[ProfessionalWorkspaceRead])
async def workspaces(
    service: Annotated[ProfessionalService, Depends(get_professional_service)],
) -> list[ProfessionalWorkspaceRead]:
    return [
        ProfessionalWorkspaceRead.model_validate(item) for item in await service.list_workspaces()
    ]


@router.post("/workspaces/{workspace_id}/select", response_model=ProfessionalWorkspaceRead)
async def select_workspace(
    workspace_id: UUID,
    service: Annotated[ProfessionalService, Depends(get_professional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> ProfessionalWorkspaceRead:
    try:
        result = await service.select_workspace(workspace_id)
        await commit_or_raise(service.session)
        return ProfessionalWorkspaceRead.model_validate(result)
    except Exception as exc:
        _raise(exc)


@router.get("/patients", response_model=PatientPage)
async def patients(
    service: Annotated[ProfessionalService, Depends(get_professional_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    search: str | None = Query(None, max_length=120),
) -> PatientPage:
    try:
        items, total = await service.list_patients(search, page, page_size)
        return PatientPage(
            items=[PatientRead.model_validate(item) for item in items],
            page=page,
            page_size=page_size,
            total=total,
        )
    except Exception as exc:
        _raise(exc)


@router.post("/patients", response_model=PatientRead, status_code=201)
async def create_patient(
    data: PatientCreate,
    service: Annotated[ProfessionalService, Depends(get_professional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> PatientRead:
    try:
        result = await service.create_patient(data)
        await commit_or_raise(service.session)
        return PatientRead.model_validate(result)
    except Exception as exc:
        _raise(exc)


@router.get("/patients/{patient_id}", response_model=PatientRead)
async def patient(
    patient_id: UUID, service: Annotated[ProfessionalService, Depends(get_professional_service)]
) -> PatientRead:
    try:
        return PatientRead.model_validate(await service.get_patient(patient_id))
    except Exception as exc:
        _raise(exc)


@router.patch("/patients/{patient_id}", response_model=PatientRead)
async def update_patient(
    patient_id: UUID,
    data: PatientUpdate,
    service: Annotated[ProfessionalService, Depends(get_professional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> PatientRead:
    try:
        result = await service.update_patient(patient_id, data)
        await commit_or_raise(service.session)
        return PatientRead.model_validate(result)
    except Exception as exc:
        _raise(exc)


@router.get("/patients/{patient_id}/summary", response_model=PatientSummaryRead)
async def patient_summary(
    patient_id: UUID, service: Annotated[ProfessionalService, Depends(get_professional_service)]
) -> PatientSummaryRead:
    try:
        return PatientSummaryRead.model_validate(await service.summary(patient_id))
    except Exception as exc:
        _raise(exc)


@router.post("/patients/{patient_id}/encounters", response_model=EncounterRead, status_code=201)
async def create_encounter(
    patient_id: UUID,
    data: EncounterCreate,
    service: Annotated[ProfessionalService, Depends(get_professional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> EncounterRead:
    try:
        result = await service.create_encounter(patient_id, data)
        await commit_or_raise(service.session)
        return EncounterRead.model_validate(result)
    except Exception as exc:
        _raise(exc)


@router.post("/patients/{patient_id}/conditions", response_model=ConditionRead, status_code=201)
async def create_condition(
    patient_id: UUID,
    data: ConditionCreate,
    service: Annotated[ProfessionalService, Depends(get_professional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> ConditionRead:
    try:
        result = await service.create_condition(patient_id, data)
        await commit_or_raise(service.session)
        return ConditionRead.model_validate(result)
    except Exception as exc:
        _raise(exc)


@router.post("/patients/{patient_id}/allergies", response_model=AllergyRead, status_code=201)
async def create_allergy(
    patient_id: UUID,
    data: AllergyCreate,
    service: Annotated[ProfessionalService, Depends(get_professional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> AllergyRead:
    try:
        result = await service.create_allergy(patient_id, data)
        await commit_or_raise(service.session)
        return AllergyRead.model_validate(result)
    except Exception as exc:
        _raise(exc)


@router.post(
    "/patients/{patient_id}/medications", response_model=MedicationHistoryRead, status_code=201
)
async def create_medication(
    patient_id: UUID,
    data: MedicationHistoryCreate,
    service: Annotated[ProfessionalService, Depends(get_professional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> MedicationHistoryRead:
    try:
        result = await service.create_medication(patient_id, data)
        await commit_or_raise(service.session)
        return MedicationHistoryRead.model_validate(result)
    except Exception as exc:
        _raise(exc)


@router.get("/prescriptions", response_model=list[PrescriptionRead])
async def prescriptions(
    service: Annotated[ProfessionalService, Depends(get_professional_service)],
) -> list[PrescriptionRead]:
    try:
        return [
            PrescriptionRead.model_validate(await service.prescription_detail(item.id))
            for item in await service.list_prescriptions()
        ]
    except Exception as exc:
        _raise(exc)


@router.post(
    "/patients/{patient_id}/prescriptions", response_model=PrescriptionRead, status_code=201
)
async def create_prescription(
    patient_id: UUID,
    data: PrescriptionCreate,
    service: Annotated[ProfessionalService, Depends(get_professional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> PrescriptionRead:
    try:
        item = await service.create_prescription(patient_id, data)
        await commit_or_raise(service.session)
        return PrescriptionRead.model_validate(await service.prescription_detail(item.id))
    except Exception as exc:
        _raise(exc)


@router.get("/prescriptions/{prescription_id}", response_model=PrescriptionRead)
async def prescription(
    prescription_id: UUID,
    service: Annotated[ProfessionalService, Depends(get_professional_service)],
) -> PrescriptionRead:
    try:
        return PrescriptionRead.model_validate(await service.prescription_detail(prescription_id))
    except Exception as exc:
        _raise(exc)


@router.post("/prescriptions/{prescription_id}/issue", response_model=PrescriptionRead)
async def issue_prescription(
    prescription_id: UUID,
    service: Annotated[ProfessionalService, Depends(get_professional_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)],
) -> PrescriptionRead:
    try:
        await service.issue_prescription(prescription_id)
        await commit_or_raise(service.session)
        return PrescriptionRead.model_validate(await service.prescription_detail(prescription_id))
    except Exception as exc:
        _raise(exc)


@router.get("/prescriptions/{prescription_id}/print", response_class=HTMLResponse)
async def print_prescription(
    prescription_id: UUID,
    service: Annotated[ProfessionalService, Depends(get_professional_service)],
) -> HTMLResponse:
    try:
        return HTMLResponse(await service.prescription_print(prescription_id))
    except Exception as exc:
        _raise(exc)


@router.get("/medicines/search")
async def medicine_search(
    context: Annotated[ProfessionalContext, Depends(get_current_professional_context)],
    service: Annotated[ProfessionalService, Depends(get_professional_service)],
    search: str | None = Query(None, max_length=120),
) -> list[dict]:
    try:
        return await service.search_medicines(search)
    except Exception as exc:
        _raise(exc)


@router.get("/medicines/{product_id}/availability")
async def medicine_availability(
    product_id: UUID, service: Annotated[ProfessionalService, Depends(get_professional_service)]
) -> list[dict]:
    try:
        return await service.medicine_availability(product_id)
    except Exception as exc:
        _raise(exc)
