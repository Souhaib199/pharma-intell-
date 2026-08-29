from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class PaymentMixRead(BaseModel):
    method: str
    amount: Decimal


class ProductSalesRead(BaseModel):
    product_id: UUID
    product_name: str
    quantity: int
    revenue: Decimal
    cogs: Decimal | None
    cost_complete: bool


class SalesTrendRead(BaseModel):
    day: date
    quantity: int
    revenue: Decimal


class SalesAnalyticsRead(BaseModel):
    from_date: date
    to_date: date
    source: Literal["all", "walk_in", "marketplace"]
    completed_sales: int
    gross_sales: Decimal
    voids: Decimal
    returns: Decimal
    net_sales: Decimal
    cogs: Decimal | None
    gross_profit: Decimal | None
    gross_margin_percent: Decimal | None
    cost_coverage_percent: Decimal
    payment_mix: list[PaymentMixRead]
    trend: list[SalesTrendRead]
    best_sellers: list[ProductSalesRead]


class StockProductRead(BaseModel):
    product_id: UUID
    product_name: str
    catalog_product_id: UUID | None = None
    usable_quantity: int
    expired_quantity: int
    known_stock_value: Decimal
    expired_cost_exposure: Decimal
    unknown_cost_units: int
    reorder_point: int | None
    target_stock: int | None
    last_sold_at: datetime | None = None
    last_received_at: datetime | None = None
    units_sold_lookback: int = 0
    average_daily_sales: Decimal = Decimal("0")
    estimated_days_cover: Decimal | None = None
    slow_moving: bool = False
    dead_stock: bool = False


class StockAnalyticsRead(BaseModel):
    usable_stock_value: Decimal
    expired_cost_exposure: Decimal
    expiry_loss: Decimal | None = None
    damaged_loss: Decimal | None = None
    unknown_cost_units: int
    near_expiry_products: int
    low_stock_products: int
    out_of_stock_products: int
    products: list[StockProductRead]


class ReorderSuggestionRead(BaseModel):
    product_id: UUID
    product_name: str
    current_stock: int
    reorder_point: int
    target_stock: int
    average_daily_sales: Decimal
    estimated_days_cover: Decimal | None
    suggested_quantity: int
    reason: str
    can_add_to_distributor_cart: bool


class OverviewRead(BaseModel):
    today_sales: int
    today_revenue: Decimal
    gross_profit: Decimal | None
    usable_stock_value: Decimal
    low_stock_products: int
    out_of_stock_products: int
    near_expiry_products: int
    open_stock_count_discrepancies: int


class IntelligenceRead(BaseModel):
    overview: OverviewRead
    sales: SalesAnalyticsRead
    stock: StockAnalyticsRead
    reorder: list[ReorderSuggestionRead]
