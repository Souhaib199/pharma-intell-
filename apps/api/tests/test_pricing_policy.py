"""The company's pricing rules, and the price list that reads them.

Nothing is suggested on a rule nobody chose: the policy starts empty and the
tests below hold that line, then check the arithmetic once it is filled in.
"""

import os
from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import select, text

import app.db.metadata  # noqa: F401  (registers every model)
from app.db.session import create_db_engine, create_session_factory
from app.db.tenancy import tenant_scope
from app.domains.catalog.models import Product
from app.domains.orders.models import ProductPrice
from app.domains.orders.service import OrderService
from app.domains.pricing.margin import MarginBand, MarginBasis
from app.domains.pricing.schemas import PricingPolicyWrite, ProductPricingWrite
from app.domains.pricing.service import PricingService, Rules, assess

DATABASE_URL = os.environ.get("DATABASE_URL", "")
POSTGRES = DATABASE_URL.startswith(("postgresql://", "postgresql+"))

BANDS = (
    MarginBand(up_to=Decimal("700"), ceiling_rate=Decimal("0.20")),
    MarginBand(up_to=None, ceiling_rate=Decimal("0.10")),
)


def _product(country: str | None = "DZ", category: str = "medicine") -> Product:
    return Product(
        product_code="TEST-1",
        commercial_name="TEST",
        category=category,
        country_of_manufacture=country,
    )


def test_nothing_is_suggested_until_the_company_chooses_a_basis() -> None:
    empty = Rules(basis=None, local_rate=None, imported_rate=None, bands=())
    result = assess(_product(), empty, Decimal("500"), None)
    assert result["suggested_price"] is None
    assert result["no_suggestion_because"] == "basis"
    assert empty.missing() == ["basis", "local_rate", "imported_rate", "bands"]


def test_a_medicine_is_held_to_its_band_and_the_basis_changes_the_money() -> None:
    markup = Rules(MarginBasis.COST_MARKUP, Decimal("0.22"), Decimal("0.10"), BANDS)
    result = assess(_product(), markup, Decimal("500"), Decimal("650"))
    # 22% wanted, 20% allowed under 700 DZD.
    assert result["suggested_price"] == Decimal("600.00")
    assert result["ceiling_price"] == Decimal("600.00")
    assert result["over_ceiling"] is True

    margin = Rules(MarginBasis.SALE_MARGIN, Decimal("0.22"), Decimal("0.10"), BANDS)
    assert assess(_product(), margin, Decimal("500"), None)["suggested_price"] == Decimal("625.00")


def test_para_pharmacy_takes_its_rate_with_no_ceiling() -> None:
    rules = Rules(MarginBasis.COST_MARKUP, Decimal("0.22"), Decimal("0.10"), BANDS)
    result = assess(_product(category="para_pharmaceutical"), rules, Decimal("500"), None)
    assert result["suggested_price"] == Decimal("610.00")
    assert result["ceiling_rate"] is None
    assert result["regulated"] is False


def test_origin_and_cost_are_named_when_missing() -> None:
    rules = Rules(MarginBasis.COST_MARKUP, Decimal("0.22"), Decimal("0.10"), BANDS)
    assert (
        assess(_product(country=None), rules, Decimal("500"), None)["no_suggestion_because"]
        == "origin"
    )
    assert assess(_product(country="FR"), rules, None, None)["no_suggestion_because"] == "cost"
    imported = assess(_product(country="FR"), rules, Decimal("5000"), None)
    assert imported["origin"] == "imported"
    assert imported["suggested_price"] == Decimal("5500.00")


def test_bands_must_climb_and_only_the_last_may_be_open() -> None:
    with pytest.raises(ValidationError):
        PricingPolicyWrite(bands=[{"up_to": None, "rate": "0.2"}, {"up_to": "700", "rate": "0.1"}])
    with pytest.raises(ValidationError):
        PricingPolicyWrite(bands=[{"up_to": "700", "rate": "0.2"}, {"up_to": "500", "rate": "0.1"}])
    with pytest.raises(ValidationError):
        PricingPolicyWrite(local_rate="1")


@pytest.fixture
async def setup():
    if not POSTGRES:
        pytest.skip("requires a live PostgreSQL")
    engine = create_db_engine(DATABASE_URL)
    factory = create_session_factory(engine)
    async with factory() as session:
        tenant_id = uuid4()
        await session.execute(
            text(
                "insert into tenants (id, legal_name, display_name, slug, status, "
                "country_code, default_currency_code, default_timezone, created_at, updated_at) "
                "values (:id, 'TEST', 'TEST', :slug, 'active', 'DZ', 'DZD', 'Africa/Algiers', "
                "now(), now())"
            ),
            {"id": tenant_id, "slug": f"price-{tenant_id.hex[:8]}"},
        )
        await session.flush()
        async with tenant_scope(session, tenant_id):
            product = Product(
                tenant_id=tenant_id,
                product_code="TEST-001",
                commercial_name="TEST Paracétamol",
                category="medicine",
                country_of_manufacture="DZ",
            )
            session.add(product)
            await session.flush()
            yield session, tenant_id, product, PricingService(session, OrderService(session))
        await session.rollback()
    await engine.dispose()


@pytest.mark.anyio
async def test_the_policy_starts_empty_and_is_kept_as_written(setup) -> None:
    session, tenant_id, product, service = setup
    assert (await service.get_policy(tenant_id)).missing == [
        "basis",
        "local_rate",
        "imported_rate",
        "bands",
    ]
    items, total = await service.list_products(tenant_id, page=1, page_size=10)
    assert total == 1
    assert items[0].no_suggestion_because == "basis"

    policy = await service.set_policy(
        tenant_id,
        PricingPolicyWrite(
            basis="cost_markup",
            local_rate="0.22",
            imported_rate="0.10",
            bands=[{"up_to": "700", "rate": "0.20"}, {"up_to": None, "rate": "0.10"}],
        ),
    )
    assert policy.missing == []
    assert policy.bands[0].up_to == Decimal("700")

    row = await service.set_product(tenant_id, product.id, ProductPricingWrite(typed_cost="500"))
    assert (row.cost, row.cost_source, row.suggested_price) == (
        Decimal("500.00"),
        "typed",
        Decimal("600.00"),
    )


@pytest.mark.anyio
async def test_a_new_price_ends_the_old_one_yesterday(setup) -> None:
    session, tenant_id, product, service = setup
    today = date.today()
    await service.set_product(tenant_id, product.id, ProductPricingWrite(unit_price="100"), today)
    # The same day: corrected in place.
    await service.set_product(tenant_id, product.id, ProductPricingWrite(unit_price="110"), today)
    tomorrow = today + timedelta(days=1)
    row = await service.set_product(
        tenant_id, product.id, ProductPricingWrite(unit_price="120"), tomorrow
    )
    assert row.price.unit_price == Decimal("120.00")
    prices = (
        (await session.execute(select(ProductPrice).where(ProductPrice.product_id == product.id)))
        .scalars()
        .all()
    )
    history = sorted((p.effective_from, p.effective_to, p.unit_price) for p in prices)
    assert history == [(today, today, Decimal("110.00")), (tomorrow, None, Decimal("120.00"))]
