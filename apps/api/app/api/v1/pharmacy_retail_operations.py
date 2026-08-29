"""Private pharmacy retail intelligence, returns, and stock counts."""

from datetime import date, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    get_pharmacy_intelligence_service,
    get_retail_return_service,
    get_stock_count_service,
    require_portal_capability,
    require_portal_csrf_token,
)
from app.api.v1.admin._helpers import commit_or_raise
from app.core.errors import ApplicationError
from app.domains.pharmacy_intelligence.schemas import (
    IntelligenceRead,
    OverviewRead,
    ReorderSuggestionRead,
    SalesAnalyticsRead,
    StockAnalyticsRead,
)
from app.domains.pharmacy_intelligence.service import (
    PharmacyIntelligenceService,
    PharmacyIntelligenceValidation,
)
from app.domains.pharmacy_inventory.counts import (
    StockCountConflict,
    StockCountNotFound,
    StockCountService,
    StockCountValidation,
)
from app.domains.pharmacy_inventory.schemas import (
    StockCountComplete,
    StockCountCreate,
    StockCountPage,
    StockCountRead,
)
from app.domains.pharmacy_pos.returns import (
    RetailReturnConflict,
    RetailReturnNotFound,
    RetailReturnService,
    RetailReturnValidation,
)
from app.domains.pharmacy_pos.schemas import (
    RetailReturnCreate,
    RetailReturnPage,
    RetailReturnRead,
    RetailReturnRestockCreate,
)
from app.domains.portal.service import PortalContext

router = APIRouter(prefix="/portal/manage", tags=["Pharmacy retail operations"])


def _operation_error(exc: Exception) -> None:
    if isinstance(exc, (RetailReturnNotFound, StockCountNotFound)):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=404
        ) from exc
    if isinstance(exc, (RetailReturnConflict, StockCountConflict)):
        raise ApplicationError(code="conflict", message=str(exc), status_code=409) from exc
    if isinstance(
        exc,
        (RetailReturnValidation, StockCountValidation, PharmacyIntelligenceValidation, ValueError),
    ):
        raise ApplicationError(code="validation_error", message=str(exc), status_code=422) from exc
    raise exc


def _dates(from_date: date | None, to_date: date | None) -> tuple[date, date]:
    end = to_date or date.today()
    return from_date or end - timedelta(days=29), end


@router.get("/intelligence", response_model=IntelligenceRead)
async def intelligence(
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.analytics.read"))],
    service: Annotated[PharmacyIntelligenceService, Depends(get_pharmacy_intelligence_service)],
    from_date: date | None = None,
    to_date: date | None = None,
) -> IntelligenceRead:
    start, end = _dates(from_date, to_date)
    try:
        return await service.intelligence(
            context.membership.tenant_id, context.membership.pharmacy_id, start, end
        )
    except Exception as exc:
        _operation_error(exc)


@router.get("/intelligence/overview", response_model=OverviewRead)
async def overview(
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.analytics.read"))],
    service: Annotated[PharmacyIntelligenceService, Depends(get_pharmacy_intelligence_service)],
) -> OverviewRead:
    return await service.overview(context.membership.tenant_id, context.membership.pharmacy_id)


@router.get("/intelligence/sales", response_model=SalesAnalyticsRead)
async def sales(
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.analytics.read"))],
    service: Annotated[PharmacyIntelligenceService, Depends(get_pharmacy_intelligence_service)],
    from_date: date | None = None,
    to_date: date | None = None,
    source: Literal["all", "walk_in", "marketplace"] = Query("all"),
) -> SalesAnalyticsRead:
    start, end = _dates(from_date, to_date)
    try:
        return await service.sales(
            context.membership.tenant_id, context.membership.pharmacy_id, start, end, source
        )
    except Exception as exc:
        _operation_error(exc)


@router.get("/intelligence/margin", response_model=SalesAnalyticsRead)
async def margin(
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.margin.read"))],
    service: Annotated[PharmacyIntelligenceService, Depends(get_pharmacy_intelligence_service)],
    from_date: date | None = None,
    to_date: date | None = None,
    source: Literal["all", "walk_in", "marketplace"] = Query("all"),
) -> SalesAnalyticsRead:
    start, end = _dates(from_date, to_date)
    try:
        return await service.sales(
            context.membership.tenant_id, context.membership.pharmacy_id, start, end, source
        )
    except Exception as exc:
        _operation_error(exc)


@router.get("/intelligence/stock", response_model=StockAnalyticsRead)
async def stock(
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.analytics.read"))],
    service: Annotated[PharmacyIntelligenceService, Depends(get_pharmacy_intelligence_service)],
) -> StockAnalyticsRead:
    return await service.stock(context.membership.tenant_id, context.membership.pharmacy_id)


@router.get("/intelligence/reorder", response_model=list[ReorderSuggestionRead])
async def reorder(
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.analytics.read"))],
    service: Annotated[PharmacyIntelligenceService, Depends(get_pharmacy_intelligence_service)],
) -> list[ReorderSuggestionRead]:
    return await service.reorder(context.membership.tenant_id, context.membership.pharmacy_id)


@router.post("/returns", response_model=RetailReturnRead, status_code=201)
async def create_return(
    data: RetailReturnCreate,
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.returns.manage"))],
    service: Annotated[RetailReturnService, Depends(get_retail_return_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)] = None,
) -> RetailReturnRead:
    try:
        result = await service.create_return(
            context.membership.tenant_id,
            context.membership.pharmacy_id,
            data.sale_id,
            [line.model_dump() for line in data.lines],
            data.reason,
            data.idempotency_key,
            data.refund_method,
        )
        await commit_or_raise(service.session)
        return RetailReturnRead.model_validate(await service.read(result))
    except Exception as exc:
        _operation_error(exc)


@router.get("/returns", response_model=RetailReturnPage)
async def list_returns(
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.returns.read"))],
    service: Annotated[RetailReturnService, Depends(get_retail_return_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> RetailReturnPage:
    items, total = await service.list_returns(
        context.membership.tenant_id, context.membership.pharmacy_id, page, page_size
    )
    return RetailReturnPage(
        items=[RetailReturnRead.model_validate(await service.read(item)) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/returns/{return_id}", response_model=RetailReturnRead)
async def get_return(
    return_id: UUID,
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.returns.read"))],
    service: Annotated[RetailReturnService, Depends(get_retail_return_service)],
) -> RetailReturnRead:
    try:
        return RetailReturnRead.model_validate(
            await service.read(
                await service.get_return(
                    context.membership.tenant_id, context.membership.pharmacy_id, return_id
                )
            )
        )
    except Exception as exc:
        _operation_error(exc)


@router.post("/returns/{return_id}/disposal", response_model=RetailReturnRead)
async def disposal(
    return_id: UUID,
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.returns.manage"))],
    service: Annotated[RetailReturnService, Depends(get_retail_return_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)] = None,
) -> RetailReturnRead:
    try:
        result = await service.mark_disposal_required(
            context.membership.tenant_id, context.membership.pharmacy_id, return_id
        )
        await commit_or_raise(service.session)
        return RetailReturnRead.model_validate(await service.read(result))
    except Exception as exc:
        _operation_error(exc)


@router.post("/returns/{return_id}/restock", response_model=RetailReturnRead)
async def restock(
    return_id: UUID,
    data: RetailReturnRestockCreate,
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.returns.restock"))],
    service: Annotated[RetailReturnService, Depends(get_retail_return_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)] = None,
) -> RetailReturnRead:
    try:
        result = await service.restock(
            context.membership.tenant_id,
            context.membership.pharmacy_id,
            return_id,
            data.return_line_id,
            data.batch_id,
            data.quantity,
            data.condition,
            data.idempotency_key,
        )
        await commit_or_raise(service.session)
        return RetailReturnRead.model_validate(await service.read(result))
    except Exception as exc:
        _operation_error(exc)


@router.post("/counts", response_model=StockCountRead, status_code=201)
async def create_count(
    data: StockCountCreate,
    context: Annotated[PortalContext, Depends(require_portal_capability("inventory.count.manage"))],
    service: Annotated[StockCountService, Depends(get_stock_count_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)] = None,
) -> StockCountRead:
    try:
        result = await service.create_count(
            context.membership.tenant_id,
            context.membership.pharmacy_id,
            data.count_type,
            data.product_ids,
            data.notes,
        )
        await commit_or_raise(service.session)
        return StockCountRead.model_validate(await service.read(result))
    except Exception as exc:
        _operation_error(exc)


@router.get("/counts", response_model=StockCountPage)
async def list_counts(
    context: Annotated[PortalContext, Depends(require_portal_capability("inventory.count.read"))],
    service: Annotated[StockCountService, Depends(get_stock_count_service)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> StockCountPage:
    items, total = await service.list_counts(
        context.membership.tenant_id, context.membership.pharmacy_id, page, page_size
    )
    return StockCountPage(
        items=[StockCountRead.model_validate(await service.read(item)) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/counts/{count_id}", response_model=StockCountRead)
async def get_count(
    count_id: UUID,
    context: Annotated[PortalContext, Depends(require_portal_capability("inventory.count.read"))],
    service: Annotated[StockCountService, Depends(get_stock_count_service)],
) -> StockCountRead:
    try:
        return StockCountRead.model_validate(
            await service.read(
                await service.get_count(
                    context.membership.tenant_id, context.membership.pharmacy_id, count_id
                )
            )
        )
    except Exception as exc:
        _operation_error(exc)


@router.post("/counts/{count_id}/complete", response_model=StockCountRead)
async def complete_count(
    count_id: UUID,
    data: StockCountComplete,
    context: Annotated[
        PortalContext, Depends(require_portal_capability("inventory.count.approve"))
    ],
    service: Annotated[StockCountService, Depends(get_stock_count_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)] = None,
) -> StockCountRead:
    try:
        result = await service.complete_count(
            context.membership.tenant_id,
            context.membership.pharmacy_id,
            count_id,
            [line.model_dump() for line in data.lines],
        )
        await commit_or_raise(service.session)
        return StockCountRead.model_validate(await service.read(result))
    except Exception as exc:
        _operation_error(exc)
