from datetime import date
from html import escape
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from app.api.dependencies import (
    get_pharmacy_pos_service,
    require_portal_capability,
    require_portal_csrf_token,
)
from app.api.v1.admin._helpers import commit_or_raise
from app.core.errors import ApplicationError
from app.domains.audit.actions import AuditActionCode
from app.domains.pharmacy_inventory.models import PharmacyProduct
from app.domains.pharmacy_pos.schemas import (
    POSSearchRead,
    RetailClosingCreate,
    RetailClosingRead,
    RetailPriceUpdate,
    RetailSaleCreate,
    RetailSaleRead,
    RetailSaleSummaryRead,
)
from app.domains.pharmacy_pos.service import (
    PharmacyPOSConflict,
    PharmacyPOSNotFound,
    PharmacyPOSService,
    PharmacyPOSValidation,
)
from app.domains.portal.service import PortalContext
from app.services.audit import AuditService

router = APIRouter(prefix="/portal/pos", tags=["Pharmacy POS"])


def _raise(exc: Exception) -> None:
    if isinstance(exc, PharmacyPOSNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=404
        ) from exc
    if isinstance(exc, PharmacyPOSConflict):
        raise ApplicationError(code="conflict", message=str(exc), status_code=409) from exc
    if isinstance(exc, PharmacyPOSValidation):
        raise ApplicationError(code="validation_error", message=str(exc), status_code=422) from exc
    raise exc


@router.get("/search", response_model=list[POSSearchRead])
async def search(
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.read"))],
    service: Annotated[PharmacyPOSService, Depends(get_pharmacy_pos_service)],
    q: str | None = Query(default=None, max_length=120),
) -> list[POSSearchRead]:
    return [
        POSSearchRead.model_validate(item)
        for item in await service.search(
            context.membership.tenant_id, context.membership.pharmacy_id, q
        )
    ]


@router.post("/sales", response_model=RetailSaleRead, status_code=201)
async def create_sale(
    data: RetailSaleCreate,
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.sell"))],
    service: Annotated[PharmacyPOSService, Depends(get_pharmacy_pos_service)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    _: Annotated[None, Depends(require_portal_csrf_token)] = None,
) -> RetailSaleRead:
    if not idempotency_key or len(idempotency_key) > 180:
        raise ApplicationError(
            code="validation_error", message="Idempotency-Key is required", status_code=422
        )
    try:
        sale = await service.complete_sale(
            context.membership.tenant_id,
            context.membership.pharmacy_id,
            [line.model_dump() for line in data.lines],
            data.payment_method,
            idempotency_key,
            "pos.discount" in context.capabilities,
        )
        await commit_or_raise(service.session)
        return RetailSaleRead.model_validate(await service.sale_read(sale))
    except Exception as exc:
        _raise(exc)


@router.get("/sales", response_model=list[RetailSaleRead])
async def sales(
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.read"))],
    service: Annotated[PharmacyPOSService, Depends(get_pharmacy_pos_service)],
    limit: int = Query(default=50, ge=1, le=100),
) -> list[RetailSaleRead]:
    return [
        RetailSaleRead.model_validate(await service.sale_read(sale))
        for sale in await service.list_sales(
            context.membership.tenant_id, context.membership.pharmacy_id, limit
        )
    ]


@router.get("/sales/{sale_id}", response_model=RetailSaleRead)
async def sale_detail(
    sale_id: UUID,
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.read"))],
    service: Annotated[PharmacyPOSService, Depends(get_pharmacy_pos_service)],
) -> RetailSaleRead:
    try:
        sale = await service.get_sale(
            context.membership.tenant_id, context.membership.pharmacy_id, sale_id
        )
        return RetailSaleRead.model_validate(await service.sale_read(sale))
    except Exception as exc:
        _raise(exc)


@router.post("/sales/{sale_id}/void", response_model=RetailSaleRead)
async def void_sale(
    sale_id: UUID,
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.void"))],
    service: Annotated[PharmacyPOSService, Depends(get_pharmacy_pos_service)],
    reason: Annotated[str, Query(min_length=3, max_length=500)],
    _: Annotated[None, Depends(require_portal_csrf_token)] = None,
) -> RetailSaleRead:
    try:
        sale = await service.void_sale(
            context.membership.tenant_id, context.membership.pharmacy_id, sale_id, reason
        )
        await commit_or_raise(service.session)
        return RetailSaleRead.model_validate(await service.sale_read(sale))
    except Exception as exc:
        _raise(exc)


@router.get("/summary", response_model=RetailSaleSummaryRead)
async def summary(
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.reports"))],
    service: Annotated[PharmacyPOSService, Depends(get_pharmacy_pos_service)],
    business_date: date | None = None,
) -> RetailSaleSummaryRead:
    return RetailSaleSummaryRead.model_validate(
        await service.summary(
            context.membership.tenant_id,
            context.membership.pharmacy_id,
            business_date or date.today(),
        )
    )


@router.get("/closing-preview", response_model=RetailSaleSummaryRead)
async def closing_preview(
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.close"))],
    service: Annotated[PharmacyPOSService, Depends(get_pharmacy_pos_service)],
    business_date: date | None = None,
) -> RetailSaleSummaryRead:
    return await summary(context, service, business_date)


@router.post("/closing", response_model=RetailClosingRead, status_code=201)
async def close_day(
    data: RetailClosingCreate,
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.close"))],
    service: Annotated[PharmacyPOSService, Depends(get_pharmacy_pos_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)] = None,
) -> RetailClosingRead:
    try:
        closing = await service.close_day(
            context.membership.tenant_id,
            context.membership.pharmacy_id,
            data.business_date,
            data.actual_cash,
        )
        await commit_or_raise(service.session)
        return RetailClosingRead.model_validate(
            {
                **await service.summary(
                    context.membership.tenant_id, context.membership.pharmacy_id, data.business_date
                ),
                "id": closing.id,
                "actual_cash": closing.actual_cash,
                "variance": closing.variance,
                "closed_at": closing.closed_at,
            }
        )
    except Exception as exc:
        _raise(exc)


@router.patch("/products/{product_id}/price")
async def update_price(
    product_id: UUID,
    data: RetailPriceUpdate,
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.settings"))],
    service: Annotated[PharmacyPOSService, Depends(get_pharmacy_pos_service)],
    _: Annotated[None, Depends(require_portal_csrf_token)] = None,
) -> dict:
    product = await service.session.scalar(
        select(PharmacyProduct)
        .where(
            PharmacyProduct.tenant_id == context.membership.tenant_id,
            PharmacyProduct.pharmacy_id == context.membership.pharmacy_id,
            PharmacyProduct.id == product_id,
        )
        .with_for_update()
    )
    if product is None:
        raise ApplicationError(code="not_found", message="Resource not found", status_code=404)
    product.retail_price = data.retail_price
    await service.session.flush()
    await AuditService(service.session).record_event(
        tenant_id=context.membership.tenant_id,
        actor_user_id=context.user.id,
        action_code=AuditActionCode.POS_RETAIL_PRICE_CHANGED,
        target_type="pharmacy_product",
        target_id=product.id,
        request_id=service.request_id,
    )
    await commit_or_raise(service.session)
    return {"product_id": product.id, "retail_price": product.retail_price}


@router.get("/sales/{sale_id}/receipt", response_class=HTMLResponse)
async def receipt(
    sale_id: UUID,
    context: Annotated[PortalContext, Depends(require_portal_capability("pos.read"))],
    service: Annotated[PharmacyPOSService, Depends(get_pharmacy_pos_service)],
) -> HTMLResponse:
    try:
        sale = await service.sale_read(
            await service.get_sale(
                context.membership.tenant_id, context.membership.pharmacy_id, sale_id
            )
        )
    except Exception as exc:
        _raise(exc)
    sale_number = escape(str(sale["sale_number"]))
    total = escape(str(sale["total"]))
    rows = "".join(
        "<tr><td>"
        f"{escape(str(line['product_name']))}"
        "</td><td>"
        f"{escape(str(line['quantity']))}"
        "</td><td>"
        f"{escape(str(line['line_total']))}"
        "</td></tr>"
        for line in sale["lines"]
    )
    return HTMLResponse(
        "<!doctype html><html><head><title>"
        f"{sale_number}"
        "</title></head><body><main><h1>Pharma Intelligence</h1><p>"
        f"{sale_number}"
        "</p><table><thead><tr><th>Product</th><th>Qty</th><th>Total</th></tr></thead><tbody>"
        f"{rows}"
        "</tbody></table><p>Total: "
        f"{total}"
        "</p></main></body></html>"
    )
