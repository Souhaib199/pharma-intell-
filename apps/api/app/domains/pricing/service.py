"""Selling prices as the company sets them, beside what its own rules suggest.

The suggestion uses the margin engine with the company's stored answers and
nothing else: no basis, rate or band is assumed. Until the owner fills them
in on the Company screen, products show their price and no suggestion.

Two readings are made from data already on the product, and are worth
knowing because they decide the numbers:

- origin: a product made in Algeria (country of manufacture DZ) takes the
  local rate, any other country the imported rate;
- regulated: only medicines are held to the regulated ceiling. Devices,
  consumables and para-pharmacy sit outside the 1998 schedule.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.audit.actions import AuditActionCode
from app.domains.catalog.models import Product, ProductCategory, ProductStatus
from app.domains.orders.models import ProductPrice
from app.domains.orders.schemas import PriceCreate, PriceUpdate
from app.domains.orders.service import OrderService, OrdersNotFound
from app.domains.pricing.margin import (
    MarginBand,
    MarginBasis,
    MarginPolicy,
    ceiling_for,
    price_from,
)
from app.domains.pricing.schemas import (
    BandIn,
    CurrentPrice,
    PricingPolicyRead,
    PricingPolicyWrite,
    ProductPricing,
    ProductPricingWrite,
)
from app.domains.purchasing.models import PurchaseOrderLine, PurchaseReceipt, PurchaseReceiptLine
from app.domains.tenants.models import Tenant

LOCAL_COUNTRY = "DZ"


@dataclass(frozen=True, slots=True)
class Rules:
    basis: MarginBasis | None
    local_rate: Decimal | None
    imported_rate: Decimal | None
    bands: tuple[MarginBand, ...]

    def missing(self) -> list[str]:
        gaps = []
        if self.basis is None:
            gaps.append("basis")
        if self.local_rate is None:
            gaps.append("local_rate")
        if self.imported_rate is None:
            gaps.append("imported_rate")
        if not self.bands:
            gaps.append("bands")
        return gaps


def origin_of(product: Product) -> str | None:
    if not product.country_of_manufacture:
        return None
    return "local" if product.country_of_manufacture == LOCAL_COUNTRY else "imported"


def assess(
    product: Product,
    rules: Rules,
    cost: Decimal | None,
    current: Decimal | None,
) -> dict:
    """The suggestion and the ceiling for one product, or why there is none."""
    origin = origin_of(product)
    regulated = product.category == ProductCategory.MEDICINE.value
    ceiling = None
    if regulated and rules.bands and cost is not None:
        ceiling = ceiling_for(cost, MarginPolicy(regulated_bands=rules.bands))
    ceiling_price = (
        price_from(cost, ceiling, rules.basis)
        if ceiling is not None and cost is not None and rules.basis is not None
        else None
    )
    rate = None
    if origin == "local":
        rate = rules.local_rate
    elif origin == "imported":
        rate = rules.imported_rate
    reason = None
    if rules.basis is None:
        reason = "basis"
    elif origin is None:
        reason = "origin"
    elif rate is None:
        reason = "rate"
    elif cost is None:
        reason = "cost"
    suggested = None
    if reason is None:
        applied = min(rate, ceiling) if ceiling is not None else rate
        suggested = price_from(cost, applied, rules.basis)
    return {
        "origin": origin,
        "regulated": regulated,
        "suggested_price": suggested,
        "no_suggestion_because": reason,
        "ceiling_rate": ceiling,
        "ceiling_price": ceiling_price,
        "over_ceiling": bool(
            current is not None and ceiling_price is not None and current > ceiling_price
        ),
    }


class PricingService:
    def __init__(self, session: AsyncSession, orders: OrderService) -> None:
        self.session = session
        self.orders = orders

    async def _tenant(self, tenant_id: UUID) -> Tenant:
        tenant = await self.session.get(Tenant, tenant_id)
        if tenant is None:
            raise OrdersNotFound
        return tenant

    @staticmethod
    def rules_of(tenant: Tenant) -> Rules:
        bands = tuple(
            MarginBand(
                up_to=Decimal(band["up_to"]) if band.get("up_to") is not None else None,
                ceiling_rate=Decimal(band["rate"]),
            )
            for band in (tenant.pricing_bands or [])
        )
        return Rules(
            basis=MarginBasis(tenant.pricing_basis) if tenant.pricing_basis else None,
            local_rate=tenant.pricing_local_rate,
            imported_rate=tenant.pricing_imported_rate,
            bands=bands,
        )

    @staticmethod
    def _policy_read(rules: Rules) -> PricingPolicyRead:
        return PricingPolicyRead(
            basis=rules.basis,
            local_rate=rules.local_rate,
            imported_rate=rules.imported_rate,
            bands=[BandIn(up_to=band.up_to, rate=band.ceiling_rate) for band in rules.bands],
            missing=rules.missing(),
        )

    async def get_policy(self, tenant_id: UUID) -> PricingPolicyRead:
        return self._policy_read(self.rules_of(await self._tenant(tenant_id)))

    async def set_policy(self, tenant_id: UUID, data: PricingPolicyWrite) -> PricingPolicyRead:
        tenant = await self._tenant(tenant_id)
        tenant.pricing_basis = data.basis.value if data.basis else None
        tenant.pricing_local_rate = data.local_rate
        tenant.pricing_imported_rate = data.imported_rate
        tenant.pricing_bands = [
            {"up_to": str(band.up_to) if band.up_to is not None else None, "rate": str(band.rate)}
            for band in data.bands
        ]
        await self.session.flush()
        await self.orders._record(tenant_id, AuditActionCode.TENANT_UPDATED, tenant_id)
        return self._policy_read(self.rules_of(tenant))

    async def _purchase_costs(
        self, tenant_id: UUID, product_ids: list[UUID]
    ) -> dict[UUID, Decimal]:
        """The unit cost of each product's most recent received purchase."""
        if not product_ids:
            return {}
        result = await self.session.execute(
            select(PurchaseReceiptLine.product_id, PurchaseOrderLine.unit_cost)
            .join(
                PurchaseOrderLine,
                (PurchaseOrderLine.tenant_id == PurchaseReceiptLine.tenant_id)
                & (PurchaseOrderLine.id == PurchaseReceiptLine.purchase_order_line_id),
            )
            .join(
                PurchaseReceipt,
                (PurchaseReceipt.tenant_id == PurchaseReceiptLine.tenant_id)
                & (PurchaseReceipt.id == PurchaseReceiptLine.receipt_id),
            )
            .where(
                PurchaseReceiptLine.tenant_id == tenant_id,
                PurchaseReceiptLine.product_id.in_(product_ids),
            )
            .order_by(
                PurchaseReceiptLine.product_id,
                PurchaseReceipt.received_date.desc(),
                PurchaseReceipt.created_at.desc(),
            )
            .distinct(PurchaseReceiptLine.product_id)
        )
        return dict(result.all())

    async def list_products(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        on_date: date | None = None,
    ) -> tuple[list[ProductPricing], int]:
        tenant = await self._tenant(tenant_id)
        rules = self.rules_of(tenant)
        today = on_date or date.today()
        filters = [
            Product.tenant_id == tenant_id,
            Product.status != ProductStatus.DISCONTINUED.value,
        ]
        if search:
            term = f"%{search.strip()}%"
            filters.append(
                or_(
                    Product.product_code.ilike(term),
                    Product.commercial_name.ilike(term),
                    Product.generic_name.ilike(term),
                )
            )
        total = int(
            await self.session.scalar(select(func.count()).select_from(Product).where(*filters))
            or 0
        )
        products = list(
            (
                await self.session.execute(
                    select(Product)
                    .where(*filters)
                    .order_by(Product.product_code)
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            )
            .scalars()
            .all()
        )
        return await self._items(tenant_id, tenant, rules, products, today), total

    async def _items(
        self, tenant_id: UUID, tenant: Tenant, rules: Rules, products: list[Product], today: date
    ) -> list[ProductPricing]:
        ids = [product.id for product in products]
        prices = await self.orders._prices_for_products(
            tenant_id, ids, tenant.default_currency_code, today
        )
        purchase = await self._purchase_costs(tenant_id, ids)
        items = []
        for product in products:
            price = prices.get(product.id)
            cost = purchase.get(product.id, product.typed_cost)
            source = (
                "purchase"
                if product.id in purchase
                else ("typed" if product.typed_cost is not None else None)
            )
            items.append(
                ProductPricing(
                    product_id=product.id,
                    product_code=product.product_code,
                    product_name=product.commercial_name,
                    category=product.category,
                    cost=cost,
                    cost_source=source,
                    typed_cost=product.typed_cost,
                    currency_code=tenant.default_currency_code,
                    price=(
                        CurrentPrice(
                            id=price.id,
                            unit_price=price.unit_price,
                            effective_from=price.effective_from,
                        )
                        if price
                        else None
                    ),
                    **assess(product, rules, cost, price.unit_price if price else None),
                )
            )
        return items

    async def set_product(
        self,
        tenant_id: UUID,
        product_id: UUID,
        data: ProductPricingWrite,
        on_date: date | None = None,
    ) -> ProductPricing:
        """Today's price replaces the current one; yesterday's stays on record.

        A price that started today is corrected in place, since no order can
        have been priced on a version that existed for minutes. Older prices
        end yesterday, so an order already placed keeps the price it was taken
        at and the history reads in one line per change.
        """
        today = on_date or date.today()
        tenant = await self._tenant(tenant_id)
        product = await self.session.scalar(
            select(Product).where(Product.tenant_id == tenant_id, Product.id == product_id)
        )
        if product is None:
            raise OrdersNotFound
        if "typed_cost" in data.model_fields_set and product.typed_cost != data.typed_cost:
            product.typed_cost = data.typed_cost
            await self.orders._record(tenant_id, AuditActionCode.PRODUCT_UPDATED, product.id)
        if data.unit_price is not None:
            current = (
                await self.orders._prices_for_products(
                    tenant_id, [product_id], tenant.default_currency_code, today
                )
            ).get(product_id)
            if current is not None and current.effective_from == today:
                await self.orders.update_price(
                    tenant_id, current.id, PriceUpdate(unit_price=data.unit_price)
                )
            else:
                if current is not None:
                    await self.orders.update_price(
                        tenant_id, current.id, PriceUpdate(effective_to=today - timedelta(days=1))
                    )
                await self.orders.create_price(
                    tenant_id,
                    PriceCreate(
                        product_id=product_id,
                        currency_code=tenant.default_currency_code,
                        unit_price=data.unit_price,
                        effective_from=today,
                    ),
                )
        await self.session.flush()
        await self.session.refresh(product)
        return (await self._items(tenant_id, tenant, self.rules_of(tenant), [product], today))[0]


__all__ = ["PricingService", "ProductPrice", "Rules", "assess", "origin_of"]
