from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_intelligence_service, require_permission
from app.api.v1.admin._helpers import current_tenant_id
from app.core.errors import ApplicationError
from app.domains.intelligence.schemas import (
    DateRangeKey,
    FinanceIntelligenceRead,
    InventoryIntelligenceRead,
    OverviewRead,
    PharmacyPerformanceRead,
    ProductPerformanceRead,
    QualityIntelligenceRead,
)
from app.domains.intelligence.service import IntelligenceService, resolve_date_range
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor

router = APIRouter(prefix="/intelligence", tags=["Management intelligence"])


def _range(key: DateRangeKey, date_from: date | None, date_to: date | None):
    try:
        return resolve_date_range(key, date_from, date_to)
    except ValueError as exc:
        raise ApplicationError(code="validation_error", message=str(exc), status_code=422) from exc


@router.get("/overview", response_model=OverviewRead)
async def overview(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INTELLIGENCE_READ))],
    service: Annotated[IntelligenceService, Depends(get_intelligence_service)],
    range: DateRangeKey = DateRangeKey.LAST_30_DAYS,
    date_from: date | None = None,
    date_to: date | None = None,
) -> OverviewRead:
    return OverviewRead.model_validate(
        await service.overview(current_tenant_id(actor), _range(range, date_from, date_to))
    )


@router.get("/inventory", response_model=InventoryIntelligenceRead)
async def inventory(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INTELLIGENCE_READ))],
    service: Annotated[IntelligenceService, Depends(get_intelligence_service)],
    range: DateRangeKey = DateRangeKey.LAST_30_DAYS,
    date_from: date | None = None,
    date_to: date | None = None,
) -> InventoryIntelligenceRead:
    return InventoryIntelligenceRead.model_validate(
        await service.inventory(current_tenant_id(actor), _range(range, date_from, date_to))
    )


@router.get("/products", response_model=list[ProductPerformanceRead])
async def products(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INTELLIGENCE_READ))],
    service: Annotated[IntelligenceService, Depends(get_intelligence_service)],
    sort: str = Query("value", pattern="^(quantity|value|customers)$"),
    range: DateRangeKey = DateRangeKey.LAST_30_DAYS,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[ProductPerformanceRead]:
    return [
        ProductPerformanceRead.model_validate(item)
        for item in await service.products(
            current_tenant_id(actor), _range(range, date_from, date_to), sort
        )
    ]


@router.get("/pharmacies", response_model=list[PharmacyPerformanceRead])
async def pharmacies(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INTELLIGENCE_READ))],
    service: Annotated[IntelligenceService, Depends(get_intelligence_service)],
    range: DateRangeKey = DateRangeKey.LAST_30_DAYS,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[PharmacyPerformanceRead]:
    return [
        PharmacyPerformanceRead.model_validate(item)
        for item in await service.pharmacies(
            current_tenant_id(actor), _range(range, date_from, date_to)
        )
    ]


@router.get("/finance", response_model=FinanceIntelligenceRead)
async def finance(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INTELLIGENCE_READ))],
    service: Annotated[IntelligenceService, Depends(get_intelligence_service)],
    range: DateRangeKey = DateRangeKey.LAST_30_DAYS,
    date_from: date | None = None,
    date_to: date | None = None,
) -> FinanceIntelligenceRead:
    return FinanceIntelligenceRead.model_validate(
        await service.finance(current_tenant_id(actor), _range(range, date_from, date_to))
    )


@router.get("/quality", response_model=QualityIntelligenceRead)
async def quality(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INTELLIGENCE_READ))],
    service: Annotated[IntelligenceService, Depends(get_intelligence_service)],
    range: DateRangeKey = DateRangeKey.LAST_30_DAYS,
    date_from: date | None = None,
    date_to: date | None = None,
) -> QualityIntelligenceRead:
    return QualityIntelligenceRead.model_validate(
        await service.quality(current_tenant_id(actor), _range(range, date_from, date_to))
    )
