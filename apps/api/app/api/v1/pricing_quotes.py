"""Pricing quotes: margin, and the near-expiry ladder.

Named `pricing_quotes` rather than `pricing` because orders already
exports a `pricing_router` for the price list, and two routers under one
name in main.py silently mounted one of them twice.

Read-only and stateless. These answer "what would this sell for", which is
a question the owner and the comptable ask constantly while setting policy,
and which currently has no answer anywhere in the product.

The `/pricing/margin/compare` endpoint exists for one conversation: an
accountant looking at two real prices against a real purchase price,
rather than at the words "markup" and "margin".
"""

from datetime import date
from decimal import Decimal
from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.dependencies import require_permission
from app.core.errors import ApplicationError
from app.domains.pricing.expiry import ExpiryPolicy, ladder_preview, quote
from app.domains.pricing.margin import (
    MarginBasis,
    MarginInput,
    MarginPolicy,
    Origin,
    compare_bases,
    compute,
)
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor

router = APIRouter(prefix="/pricing", tags=["pricing"])


class MarginQuoteRequest(BaseModel):
    purchase_price: Decimal = Field(gt=0, le=Decimal("100000000"))
    origin: Origin
    category: str = Field(min_length=2, max_length=60)
    #: Glass ampoules, a cold chain, a carton over ten kilos, special
    #: purchase terms. They stack at two points each.
    criteria_met: int = Field(default=0, ge=0, le=10)
    days_dormant: int | None = Field(default=None, ge=0, le=3650)
    basis: MarginBasis | None = None


class MarginQuoteResponse(BaseModel):
    purchase_price: Decimal
    selling_price: Decimal
    applied_rate: Decimal
    requested_rate: Decimal
    ceiling_rate: Decimal | None
    capped_by_regulation: bool
    reduced_for_dormancy: bool
    gross_profit: Decimal
    margin_on_sale: Decimal


class MarginComparison(BaseModel):
    purchase_price: Decimal
    cost_markup: Decimal
    sale_margin: Decimal
    difference: Decimal
    note: str


class ExpiryQuoteRequest(BaseModel):
    list_price: Decimal = Field(gt=0, le=Decimal("100000000"))
    purchase_price: Decimal = Field(gt=0, le=Decimal("100000000"))
    expiry_date: date
    window_days: int = Field(default=90, ge=7, le=730)
    step_rate: Decimal = Field(default=Decimal("0.15"), ge=0, le=1)
    max_rate: Decimal = Field(default=Decimal("0.60"), ge=0, le=1)
    floor_margin_rate: Decimal = Field(default=Decimal("0.02"), ge=0, le=1)
    allow_below_floor: bool = False


class ExpiryRung(BaseModel):
    days_remaining: int
    steps: int
    ladder_rate: Decimal
    discount_rate: Decimal
    price: Decimal
    margin_kept: Decimal
    floored: bool
    sellable: bool


class ExpiryQuoteResponse(BaseModel):
    today: ExpiryRung
    ladder: list[ExpiryRung]


def _rung(value) -> ExpiryRung:
    return ExpiryRung(
        days_remaining=value.days_remaining,
        steps=value.steps,
        ladder_rate=value.ladder_rate,
        discount_rate=value.discount_rate,
        price=value.price,
        margin_kept=value.margin_kept,
        floored=value.floored,
        sellable=value.sellable,
    )


def _policy(payload: ExpiryQuoteRequest) -> ExpiryPolicy:
    return ExpiryPolicy(
        window_days=payload.window_days,
        step_rate=payload.step_rate,
        max_rate=payload.max_rate,
        floor_margin_rate=payload.floor_margin_rate,
        allow_below_floor=payload.allow_below_floor,
    )


@router.post("/margin/quote", response_model=MarginQuoteResponse)
async def quote_margin(
    payload: MarginQuoteRequest,
    _actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRICING_READ))],
) -> MarginQuoteResponse:
    policy = MarginPolicy(basis=payload.basis) if payload.basis else MarginPolicy()
    result = compute(
        MarginInput(
            purchase_price=payload.purchase_price,
            origin=payload.origin,
            category=payload.category,
            criteria_met=payload.criteria_met,
            days_dormant=payload.days_dormant,
        ),
        policy,
    )
    return MarginQuoteResponse(
        purchase_price=result.purchase_price,
        selling_price=result.selling_price,
        applied_rate=result.applied_rate,
        requested_rate=result.requested_rate,
        ceiling_rate=result.ceiling_rate,
        capped_by_regulation=result.capped_by_regulation,
        reduced_for_dormancy=result.reduced_for_dormancy,
        gross_profit=result.gross_profit,
        margin_on_sale=result.margin_on_sale,
    )


@router.post("/margin/compare", response_model=MarginComparison)
async def compare_margin_bases(
    payload: MarginQuoteRequest,
    _actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRICING_READ))],
) -> MarginComparison:
    """The same line priced both ways, for settling which one the business
    means. A 22% markup and a 22% margin on sale are different money."""
    both = compare_bases(
        MarginInput(
            purchase_price=payload.purchase_price,
            origin=payload.origin,
            category=payload.category,
            criteria_met=payload.criteria_met,
            days_dormant=payload.days_dormant,
        )
    )
    markup = both[MarginBasis.COST_MARKUP.value]
    on_sale = both[MarginBasis.SALE_MARGIN.value]
    return MarginComparison(
        purchase_price=payload.purchase_price,
        cost_markup=markup,
        sale_margin=on_sale,
        difference=(on_sale - markup).quantize(Decimal("0.01")),
        note=(
            "cost_markup prices at cost x (1 + rate). sale_margin prices so the "
            "rate is the share of the selling price that is profit."
        ),
    )


@router.post("/expiry/quote", response_model=ExpiryQuoteResponse)
async def quote_expiry_discount(
    payload: ExpiryQuoteRequest,
    _actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.PRICING_READ))],
) -> ExpiryQuoteResponse:
    if payload.purchase_price > payload.list_price:
        raise ApplicationError(
            code="validation_error",
            message=(
                "The purchase price is above the list price, so there is no margin to discount."
            ),
            status_code=HTTPStatus.BAD_REQUEST,
        )
    policy = _policy(payload)
    today = date.today()
    return ExpiryQuoteResponse(
        today=_rung(
            quote(
                list_price=payload.list_price,
                purchase_price=payload.purchase_price,
                expiry_date=payload.expiry_date,
                today=today,
                policy=policy,
            )
        ),
        ladder=[
            _rung(rung)
            for rung in ladder_preview(
                list_price=payload.list_price,
                purchase_price=payload.purchase_price,
                expiry_date=payload.expiry_date,
                today=today,
                policy=policy,
            )
        ],
    )
