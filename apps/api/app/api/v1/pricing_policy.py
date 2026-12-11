"""The company's pricing rules and the price list built on them."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    get_order_service,
    require_csrf_token,
    require_permission,
)
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.api.v1.orders import _raise_order_error
from app.domains.orders.service import OrderService
from app.domains.pricing.schemas import (
    PricingPolicyRead,
    PricingPolicyWrite,
    ProductPricing,
    ProductPricingPage,
    ProductPricingWrite,
)
from app.domains.pricing.service import PricingService
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor

router = APIRouter(prefix="/pricing", tags=["Pricing"])


def get_pricing_service(
    orders: Annotated[OrderService, Depends(get_order_service)],
) -> PricingService:
    return PricingService(orders.session, orders)


@router.get("/policy", response_model=PricingPolicyRead)
async def read_policy(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRICING_READ))],
    service: Annotated[PricingService, Depends(get_pricing_service)],
) -> PricingPolicyRead:
    try:
        return await service.get_policy(current_tenant_id(actor))
    except Exception as exc:
        _raise_order_error(exc)
    raise AssertionError("unreachable")


@router.put("/policy", response_model=PricingPolicyRead)
async def write_policy(
    data: PricingPolicyWrite,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRICING_MANAGE))],
    service: Annotated[PricingService, Depends(get_pricing_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> PricingPolicyRead:
    try:
        result = await service.set_policy(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise_order_error(exc)
    raise AssertionError("unreachable")


@router.get("/products", response_model=ProductPricingPage)
async def list_product_pricing(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRICING_READ))],
    service: Annotated[PricingService, Depends(get_pricing_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, max_length=100),
) -> ProductPricingPage:
    try:
        items, total = await service.list_products(
            current_tenant_id(actor), page=page, page_size=page_size, search=search
        )
    except Exception as exc:
        _raise_order_error(exc)
    return ProductPricingPage(items=items, page=page, page_size=page_size, total=total)


@router.put("/products/{product_id}", response_model=ProductPricing)
async def set_product_pricing(
    product_id: UUID,
    data: ProductPricingWrite,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRICING_MANAGE))],
    service: Annotated[PricingService, Depends(get_pricing_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ProductPricing:
    try:
        result = await service.set_product(current_tenant_id(actor), product_id, data)
        await commit_or_raise(service.session)
        return result
    except Exception as exc:
        _raise_order_error(exc)
    raise AssertionError("unreachable")
