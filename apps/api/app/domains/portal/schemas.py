from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domains.portal.models import PortalMembershipRole, PortalMembershipStatus


class PortalLoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)


class PortalActivationRequest(BaseModel):
    token: str = Field(min_length=20, max_length=512)
    password: str = Field(min_length=1, max_length=1024)


class PortalInvitationPreview(BaseModel):
    status: str
    email: str | None = None
    pharmacy_name: str | None = None
    expires_at: datetime | None = None


class PortalDepotContact(BaseModel):
    """What a pharmacy needs before it has an account: whose portal this is,
    and the number to call. Nothing here is private to the depot."""

    name: str
    phone: str | None = None


class PortalPasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=1, max_length=1024)
    confirm_password: str = Field(min_length=1, max_length=1024)


class PortalPasswordResetRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)


class PortalPasswordResetConfirm(BaseModel):
    token: str = Field(min_length=20, max_length=512)
    new_password: str = Field(min_length=1, max_length=1024)
    confirm_password: str = Field(min_length=1, max_length=1024)


class PortalPasswordResetRead(BaseModel):
    id: UUID
    expires_at: datetime
    reset_url: str


class PortalMeRead(BaseModel):
    portal_user_id: UUID
    tenant_id: UUID
    pharmacy_id: UUID
    pharmacy_name: str
    customer_code: str
    pharmacy_status: str
    email: str
    role: PortalMembershipRole
    capabilities: list[str]
    #: Sent back as X-CSRF-Token. Derived from the session, so it does not
    #: depend on a second cookie surviving the proxy in front of the API.
    csrf_token: str | None = None


class PortalCatalogItem(BaseModel):
    id: UUID
    product_code: str
    commercial_name: str
    generic_name: str | None
    category: str
    strength: str | None
    dosage_form: str | None
    presentation: str | None
    manufacturer_name: str | None
    currency_code: str
    unit_price: Decimal | None
    availability: int
    #: A pharmacy plans its cold chain before it orders, not on delivery.
    storage_class: str
    #: Two letters, or null. Worth filtering on in a market where locally
    #: made and imported lines are priced under different ceilings.
    country_of_manufacture: str | None


class PortalCatalogFacets(BaseModel):
    """What this catalogue can actually be filtered by, with counts.

    Sent with the page so the panel offers only filters that have stock
    behind them, rather than a fixed list where half the options return
    nothing.
    """

    categories: dict[str, int]
    dosage_forms: dict[str, int]
    manufacturers: dict[str, int]
    cold_chain: int
    in_stock: int


class PortalCatalogPage(BaseModel):
    items: list[PortalCatalogItem]
    page: int
    page_size: int
    total: int
    facets: PortalCatalogFacets | None = None


class PortalOrderLineCreate(BaseModel):
    product_id: UUID
    quantity: int = Field(gt=0, le=1_000_000)


class PortalOrderCreate(BaseModel):
    items: list[PortalOrderLineCreate] = Field(min_length=1, max_length=100)
    customer_reference: str | None = Field(default=None, max_length=120)

    @field_validator("customer_reference")
    @classmethod
    def clean_reference(cls, value: str | None) -> str | None:
        return value.strip() if value and value.strip() else None


class PortalOrderLineRead(BaseModel):
    order_line_id: UUID
    product_id: UUID
    product_code: str
    product_name: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal
    #: What was actually picked for this line. None until it is picked.
    shipped: int | None = None
    #: What the proof of delivery recorded at the door. None until signed
    #: for. A pharmacy chasing a short delivery is asking exactly this,
    #: and asking it by telephone is how the order desk loses its morning.
    received: int | None = None


class PortalOrderRead(BaseModel):
    id: UUID
    order_number: str
    status: str
    currency_code: str
    subtotal: Decimal
    grand_total: Decimal
    customer_reference: str | None
    created_at: datetime
    submitted_at: datetime | None
    confirmed_at: datetime | None
    cancelled_at: datetime | None
    lines: list[PortalOrderLineRead]
    timeline: list["PortalTimelineEvent"] = []


class PortalTimelineEvent(BaseModel):
    key: str
    label: str
    occurred_at: datetime


class PortalReorderItem(BaseModel):
    product_id: UUID
    product_code: str
    product_name: str
    quantity: int
    unit_price: Decimal | None
    currency_code: str
    availability: int
    eligible: bool
    reason: str | None = None


class PortalReorderPage(BaseModel):
    order_id: UUID
    items: list[PortalReorderItem]


class PortalOrderPage(BaseModel):
    items: list[PortalOrderRead]
    page: int
    page_size: int
    total: int


class PortalDeliveryRead(BaseModel):
    id: UUID
    delivery_number: str
    order_number: str
    status: str
    planned_date: date | None
    dispatched_at: datetime | None
    delivered_at: datetime | None


class PortalDeliveryPage(BaseModel):
    items: list[PortalDeliveryRead]
    page: int
    page_size: int
    total: int


class PortalInvoiceLineRead(BaseModel):
    product_code: str
    product_name: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class PortalPaymentRead(BaseModel):
    payment_number: str
    amount: Decimal
    created_at: datetime


class PortalInvoiceRead(BaseModel):
    id: UUID
    invoice_number: str
    order_number: str
    status: str
    currency_code: str
    grand_total: Decimal
    amount_paid: Decimal
    outstanding: Decimal
    issue_date: date | None
    due_date: date
    lines: list[PortalInvoiceLineRead]
    payments: list[PortalPaymentRead]


class PortalInvoicePage(BaseModel):
    items: list[PortalInvoiceRead]
    page: int
    page_size: int
    total: int


class PortalFinanceSummary(BaseModel):
    currency_code: str
    outstanding: Decimal
    overdue: Decimal
    unpaid_invoice_count: int
    overdue_invoice_count: int


class PortalNotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    notification_type: str
    title: str
    message: str
    severity: str
    entity_type: str | None
    entity_id: UUID | None
    read_at: datetime | None
    created_at: datetime


class PortalNotificationPage(BaseModel):
    items: list[PortalNotificationRead]
    page: int
    page_size: int
    total: int
    unread_count: int


class PortalInvitationCreate(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    role: PortalMembershipRole = PortalMembershipRole.BUYER


class PortalInvitationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: str
    role: PortalMembershipRole
    expires_at: datetime
    accepted_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime
    invitation_url: str | None = None


class PortalMembershipRead(BaseModel):
    portal_user_id: UUID
    email: str
    role: PortalMembershipRole
    status: PortalMembershipStatus
    activated_at: datetime | None
    disabled_at: datetime | None


class PortalAccessRead(BaseModel):
    invitations: list[PortalInvitationRead]
    members: list[PortalMembershipRead]
