from datetime import date
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel


class DateRangeKey(StrEnum):
    TODAY = "today"
    LAST_7_DAYS = "last_7_days"
    LAST_30_DAYS = "last_30_days"
    THIS_MONTH = "this_month"
    PREVIOUS_MONTH = "previous_month"
    CUSTOM = "custom"


class IntelligenceRange(BaseModel):
    key: DateRangeKey
    start: date
    end: date


class FinanceSummaryRead(BaseModel):
    issued_invoice_value: Decimal
    payments_received: Decimal
    outstanding_receivables: Decimal
    overdue_receivables: Decimal
    aging: dict[str, Decimal]


class OverviewRead(BaseModel):
    date_range: IntelligenceRange
    currency_code: str
    orders: dict[str, int]
    commercial: dict[str, Decimal]
    customers: dict[str, int]
    inventory: dict[str, int]
    quality: dict[str, int]
    finance: FinanceSummaryRead
    purchasing: dict[str, Decimal | int]
    logistics: dict[str, int]


class InventoryIntelligenceRead(BaseModel):
    date_range: IntelligenceRange
    totals: dict[str, int]
    expiry: dict[str, int]
    by_warehouse: list[dict[str, int | str]]
    out_of_stock_products: list[dict[str, int | str]]


class ProductPerformanceRead(BaseModel):
    product_id: str
    product_code: str
    product_name: str
    quantity_ordered: int
    quantity_fulfilled: int
    confirmed_order_value: Decimal
    ordering_pharmacies: int


class PharmacyPerformanceRead(BaseModel):
    pharmacy_id: str
    pharmacy_code: str
    pharmacy_name: str
    confirmed_order_value: Decimal
    confirmed_orders: int
    last_order_at: date | None


class FinanceIntelligenceRead(FinanceSummaryRead):
    date_range: IntelligenceRange


class QualityIntelligenceRead(BaseModel):
    date_range: IntelligenceRange
    current_states: dict[str, int]
    completed_in_range: dict[str, int]
    missing_completion: int
