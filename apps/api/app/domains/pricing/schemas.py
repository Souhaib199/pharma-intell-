from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.domains.pricing.margin import MarginBasis

RATE = Field(default=None, ge=Decimal("0"), lt=Decimal("1"), max_digits=6, decimal_places=4)


class BandIn(BaseModel):
    #: Purchase prices up to and including this amount; null for the top band.
    up_to: Decimal | None = Field(default=None, gt=Decimal("0"), max_digits=18, decimal_places=2)
    rate: Decimal = Field(ge=Decimal("0"), lt=Decimal("1"), max_digits=6, decimal_places=4)


class PricingPolicyWrite(BaseModel):
    """The company's answers. Every field may stay empty."""

    basis: MarginBasis | None = None
    local_rate: Decimal | None = RATE
    imported_rate: Decimal | None = RATE
    bands: list[BandIn] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def bands_climb(self) -> "PricingPolicyWrite":
        previous: Decimal | None = None
        for index, band in enumerate(self.bands):
            last = index == len(self.bands) - 1
            if band.up_to is None and not last:
                raise ValueError("Only the last band can be open-ended.")
            if band.up_to is not None and previous is not None and band.up_to <= previous:
                raise ValueError("Each band must start above the one before it.")
            previous = band.up_to
        return self


class PricingPolicyRead(BaseModel):
    basis: MarginBasis | None
    local_rate: Decimal | None
    imported_rate: Decimal | None
    bands: list[BandIn]
    #: What still has to be filled in before any price can be suggested.
    missing: list[str]


class CurrentPrice(BaseModel):
    id: UUID
    unit_price: Decimal
    effective_from: date


class ProductPricing(BaseModel):
    product_id: UUID
    product_code: str
    product_name: str
    category: str
    #: "local" when made in Algeria, "imported" when made elsewhere, null if unknown.
    origin: str | None
    regulated: bool
    cost: Decimal | None
    #: "purchase" (last received purchase) or "typed".
    cost_source: str | None
    typed_cost: Decimal | None
    currency_code: str
    price: CurrentPrice | None
    suggested_price: Decimal | None
    #: Why there is no suggestion: basis, rate, origin or cost.
    no_suggestion_because: str | None
    ceiling_rate: Decimal | None
    ceiling_price: Decimal | None
    over_ceiling: bool


class ProductPricingPage(BaseModel):
    items: list[ProductPricing]
    page: int
    page_size: int
    total: int


class ProductPricingWrite(BaseModel):
    """Set today's selling price, the typed cost, or both."""

    unit_price: Decimal | None = Field(
        default=None, ge=Decimal("0"), max_digits=18, decimal_places=2
    )
    typed_cost: Decimal | None = Field(
        default=None, ge=Decimal("0"), max_digits=18, decimal_places=2
    )

    @model_validator(mode="after")
    def something(self) -> "ProductPricingWrite":
        if not self.model_fields_set:
            raise ValueError("Give a price, a cost or both.")
        if "unit_price" in self.model_fields_set and self.unit_price is None:
            raise ValueError("A selling price cannot be removed, only replaced.")
        return self
