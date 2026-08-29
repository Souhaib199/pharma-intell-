from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domains.marketplace.models import (
    MarketplaceChannelPolicy,
    MarketplaceDeliveryMode,
    MarketplaceDeliveryStatus,
    MarketplaceOfferStatus,
    MarketplacePrescriptionStatus,
    MarketplaceRequestStatus,
    MarketplaceReservationStatus,
)


class MarketRegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=12, max_length=1024)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    phone: str | None = Field(default=None, max_length=32)


class MarketLoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)


class MarketVerificationConfirm(BaseModel):
    token: str = Field(min_length=20, max_length=512)


class MarketMeRead(BaseModel):
    consumer_id: UUID
    email: str
    first_name: str
    last_name: str
    phone: str | None
    status: str
    email_verification_status: str


class MarketMedicineRead(BaseModel):
    id: UUID
    pharmacy_product_id: UUID
    name: str
    generic_name: str | None
    strength: str | None
    dosage_form: str | None
    presentation: str | None
    manufacturer_name: str | None
    pharmacy_id: UUID
    pharmacy_name: str
    country_code: str
    region_name: str | None
    locality: str | None
    public_address: str | None
    public_phone: str | None
    availability: str
    pickup_supported: bool
    delivery_supported: bool
    channel_policy: MarketplaceChannelPolicy
    retail_price: Decimal | None = None
    currency_code: str | None = None


class MarketMedicinePage(BaseModel):
    items: list[MarketMedicineRead]
    page: int
    page_size: int
    total: int


class MarketAvailabilityRead(BaseModel):
    product_id: UUID
    name: str
    generic_name: str | None
    strength: str | None
    dosage_form: str | None
    pharmacies: list[MarketMedicineRead]


class MarketRequestCreate(BaseModel):
    catalog_product_id: UUID | None = None
    requested_name: str = Field(min_length=1, max_length=255)
    strength: str | None = Field(default=None, max_length=120)
    dosage_form: str | None = Field(default=None, max_length=80)
    requested_quantity: int = Field(gt=0, le=100)
    region_code: str | None = Field(default=None, max_length=32)
    locality: str | None = Field(default=None, max_length=120)
    prescription_available: bool = False
    note: str | None = Field(default=None, max_length=500)

    @field_validator("requested_name", "strength", "dosage_form", "region_code", "locality", "note")
    @classmethod
    def strip_text(cls, value: str | None) -> str | None:
        return value.strip() if value is not None and value.strip() else None


class MarketRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    requested_name: str
    strength: str | None
    dosage_form: str | None
    requested_quantity: int
    region_code: str | None
    locality: str | None
    prescription_available: bool
    prescription_status: MarketplacePrescriptionStatus
    status: MarketplaceRequestStatus
    created_at: datetime


class MarketRequestPage(BaseModel):
    items: list[MarketRequestRead]
    page: int
    page_size: int
    total: int


class MarketOfferCreate(BaseModel):
    pharmacy_product_id: UUID
    available_to_fulfill: bool = True
    available_quantity: int = Field(gt=0, le=100)
    retail_price: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    currency_code: str = Field(default="DZD", min_length=3, max_length=3)
    pickup_enabled: bool = True
    delivery_enabled: bool = False
    valid_until: datetime | None = None


class MarketOfferRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    request_id: UUID
    pharmacy_id: UUID
    pharmacy_product_id: UUID
    pharmacy_name: str
    region_name: str | None
    locality: str | None
    public_address: str | None
    status: MarketplaceOfferStatus
    available_quantity: int
    retail_price: Decimal
    currency_code: str
    pickup_enabled: bool
    delivery_enabled: bool
    valid_until: datetime


class MarketReservationCreate(BaseModel):
    delivery_mode: MarketplaceDeliveryMode = MarketplaceDeliveryMode.PICKUP
    delivery_address: str | None = Field(default=None, max_length=500)
    delivery_city: str | None = Field(default=None, max_length=120)
    delivery_region_code: str | None = Field(default=None, max_length=32)

    @field_validator("delivery_address", "delivery_city", "delivery_region_code")
    @classmethod
    def strip_address(cls, value: str | None) -> str | None:
        return value.strip() if value is not None and value.strip() else None


class MarketReservationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    request_id: UUID
    offer_id: UUID
    pharmacy_id: UUID
    pharmacy_name: str
    pharmacy_product_id: UUID
    quantity: int
    status: MarketplaceReservationStatus
    prescription_status: MarketplacePrescriptionStatus
    delivery_mode: MarketplaceDeliveryMode
    delivery_address: str | None
    delivery_city: str | None
    delivery_region_code: str | None
    expires_at: datetime
    fulfilled_at: datetime | None
    delivery_status: MarketplaceDeliveryStatus | None = None
    retail_price: Decimal | None = None
    currency_code: str | None = None


class MarketReservationPage(BaseModel):
    items: list[MarketReservationRead]
    page: int
    page_size: int
    total: int


class MarketNotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    notification_type: str
    title: str
    message: str
    request_id: UUID | None
    reservation_id: UUID | None
    read_at: datetime | None
    created_at: datetime


class MarketNotificationPage(BaseModel):
    items: list[MarketNotificationRead]
    page: int
    page_size: int
    total: int
    unread_count: int


class MarketNotificationPreferenceUpdate(BaseModel):
    notification_type: str = Field(min_length=1, max_length=80)
    channel: str = Field(pattern="^(in_app|email)$")
    enabled: bool


class MarketNotificationPreferenceRead(MarketNotificationPreferenceUpdate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID


class MarketplacePharmacySettingsRead(BaseModel):
    pharmacy_id: UUID
    pharmacy_name: str
    enabled: bool
    display_name: str | None
    public_address: str | None
    public_phone: str | None
    pickup_enabled: bool
    delivery_enabled: bool
    delivery_service_areas: str | None
    min_delivery_amount: Decimal
    delivery_fee: Decimal


class MarketplacePharmacySettingsUpdate(BaseModel):
    enabled: bool = False
    display_name: str | None = Field(default=None, max_length=255)
    public_address: str | None = Field(default=None, max_length=500)
    public_phone: str | None = Field(default=None, max_length=32)
    pickup_enabled: bool = True
    delivery_enabled: bool = False
    delivery_service_areas: str | None = Field(default=None, max_length=500)
    min_delivery_amount: Decimal = Field(default=0, ge=0, max_digits=18, decimal_places=2)
    delivery_fee: Decimal = Field(default=0, ge=0, max_digits=18, decimal_places=2)


class MarketplaceProductPolicyUpdate(BaseModel):
    pharmacy_product_id: UUID
    channel_policy: MarketplaceChannelPolicy = MarketplaceChannelPolicy.PHARMACY_REQUEST_ALLOWED
    retail_price: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    currency_code: str = Field(default="DZD", min_length=3, max_length=3)
    active: bool = True


class MarketplaceProductPolicyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    pharmacy_product_id: UUID
    product_name: str
    channel_policy: MarketplaceChannelPolicy
    retail_price: Decimal | None
    currency_code: str
    active: bool
