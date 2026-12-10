"""Fill one tenant with a day's worth of plausible depot activity.

For looking at the screens before real data exists. Everything goes in
through the services rather than straight into the tables, so the stock it
creates has passed the same gates real stock passes — a lot sitting in
staging is genuinely unsellable here, not merely labelled so.

Idempotent by product code and batch number: running it twice adds nothing.

    python -I scripts/seed_demo.py --tenant-slug at-pharm

It writes nothing outside the named tenant, and connects as the ordinary
runtime role, so row-level security applies exactly as it does in service.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

import app.db.metadata  # noqa: F401  (registers every model)
from app.core.config import get_settings
from app.db.session import create_db_engine, create_session_factory
from app.db.tenancy import tenant_scope
from app.domains.catalog.models import Product, ProductStatus, Supplier, SupplierStatus
from app.domains.inventory.models import (
    LocationStatus,
    LocationType,
    StockLocation,
    Warehouse,
    WarehouseStatus,
)
from app.domains.inventory.schemas import StockReceiptCreate
from app.domains.inventory.service import InventoryService
from app.domains.quality.models import InspectionStatus, QualityInspection
from app.domains.quality.service import QualityService
from app.domains.users.models import User

TODAY = date.today()


@dataclass(frozen=True, slots=True)
class LotPlan:
    """One lot, and how far through the three gates it has got."""

    product_code: str
    name: str
    storage_class: str
    batch_number: str
    quantity: int
    expiry_days: int
    location: str
    #: quarantined | under_review | released | rejected
    gate: str
    inspection: str | None = None
    inspection_note: str | None = None


LOCATIONS = [
    ("REC-01", "Quai de réception", LocationType.STAGING.value, "ambient", False),
    ("QUAR-01", "Zone de quarantaine", LocationType.QUARANTINE.value, "ambient", False),
    ("A-03", "Allée A-03", LocationType.STORAGE.value, "ambient", False),
    ("A-07", "Allée A-07", LocationType.STORAGE.value, "ambient", False),
    ("CF-2", "Chambre froide 2", LocationType.COLD_ROOM.value, "refrigerated", False),
    ("SEC-01", "Armoire sécurisée", LocationType.STORAGE.value, "ambient", True),
]

LOTS = [
    # Released and properly put away: this is what sellable stock looks like.
    LotPlan(
        "SAI-AMX-500",
        "Amoxicilline 500 mg gélules",
        "ambient",
        "AMX-4471",
        240,
        540,
        "A-03",
        "released",
        "passed",
    ),
    LotPlan(
        "SAI-PAR-1000",
        "Paracétamol 1000 mg comprimés",
        "ambient",
        "PAR-8832",
        600,
        720,
        "A-07",
        "released",
        "passed",
    ),
    # Waiting on the pharmacist, and standing in the quarantine bay: releasing
    # these frees nothing until somebody puts them away.
    LotPlan(
        "SAN-DOL-1000",
        "Doliprane 1000 mg",
        "ambient",
        "DOL-1000-A",
        320,
        480,
        "QUAR-01",
        "under_review",
        "passed",
    ),
    LotPlan(
        "NOV-INS-100",
        "Insuline glargine 100 UI/ml",
        "refrigerated",
        "INS-2208",
        80,
        300,
        "CF-2",
        "under_review",
        "passed",
    ),
    # The cold-chain failure: a decision, not a task.
    LotPlan(
        "GSK-VEN-100",
        "Ventoline 100 µg suspension",
        "ambient",
        "VEN-2208",
        166,
        420,
        "QUAR-01",
        "under_review",
        "failed",
        "Rupture de chaîne du froid : 11,4 °C pendant 2 h 40 au transport.",
    ),
    # Not yet looked at.
    LotPlan(
        "SAI-IBU-400",
        "Ibuprofène 400 mg comprimés",
        "ambient",
        "IBU-5510",
        450,
        600,
        "REC-01",
        "quarantined",
    ),
    LotPlan(
        "BIO-AMO-125",
        "Amoxicilline 125 mg suspension",
        "ambient",
        "AMO-1192",
        200,
        210,
        "REC-01",
        "quarantined",
    ),
    # A controlled substance in the locked cupboard.
    LotPlan(
        "SAI-DIA-10",
        "Diazépam 10 mg comprimés",
        "controlled",
        "DIA-3301",
        60,
        540,
        "SEC-01",
        "under_review",
        "passed",
    ),
    # Near expiry: the discount ladder has something to work on.
    LotPlan(
        "SAI-CEF-1G",
        "Céfazoline 1 g injectable",
        "ambient",
        "CEF-7740",
        120,
        46,
        "A-03",
        "released",
        "passed",
    ),
]


async def _tenant_and_actor(session: AsyncSession, slug: str) -> tuple[UUID, UUID]:
    tenant_id = await session.scalar(
        text("select id from tenants where slug = :slug"), {"slug": slug}
    )
    if tenant_id is None:
        raise SystemExit(f"No tenant with slug {slug!r}. Create one with create-tenant-admin.")
    async with tenant_scope(session, tenant_id):
        user_id = await session.scalar(select(User.id).where(User.tenant_id == tenant_id).limit(1))
    if user_id is None:
        raise SystemExit(f"Tenant {slug!r} has no users. Create one with create-tenant-admin.")
    return tenant_id, user_id


async def _warehouse(session: AsyncSession, tenant_id: UUID) -> Warehouse:
    existing = await session.scalar(select(Warehouse).where(Warehouse.tenant_id == tenant_id))
    if existing is not None:
        return existing
    warehouse = Warehouse(
        tenant_id=tenant_id,
        warehouse_code="ALG-01",
        name="Dépôt Alger",
        status=WarehouseStatus.ACTIVE.value,
        country_code="DZ",
    )
    session.add(warehouse)
    await session.flush()
    return warehouse


async def _locations(
    session: AsyncSession, tenant_id: UUID, warehouse: Warehouse
) -> dict[str, StockLocation]:
    by_code: dict[str, StockLocation] = {}
    for code, name, purpose, temperature, secure in LOCATIONS:
        found = await session.scalar(
            select(StockLocation).where(
                StockLocation.tenant_id == tenant_id, StockLocation.location_code == code
            )
        )
        if found is None:
            found = StockLocation(
                tenant_id=tenant_id,
                warehouse_id=warehouse.id,
                location_code=code,
                name=name,
                location_type=purpose,
                status=LocationStatus.ACTIVE.value,
                temperature_class=temperature,
                secure=secure,
            )
            session.add(found)
            await session.flush()
        by_code[code] = found
    return by_code


async def _supplier(session: AsyncSession, tenant_id: UUID) -> Supplier:
    found = await session.scalar(
        select(Supplier).where(Supplier.tenant_id == tenant_id, Supplier.supplier_code == "SAIDAL")
    )
    if found is not None:
        return found
    supplier = Supplier(
        tenant_id=tenant_id,
        supplier_code="SAIDAL",
        legal_name="Groupe SAIDAL",
        status=SupplierStatus.ACTIVE.value,
        country_code="DZ",
    )
    session.add(supplier)
    await session.flush()
    return supplier


async def _product(session: AsyncSession, tenant_id: UUID, lot: LotPlan) -> Product:
    found = await session.scalar(
        select(Product).where(
            Product.tenant_id == tenant_id, Product.product_code == lot.product_code
        )
    )
    if found is not None:
        return found
    product = Product(
        tenant_id=tenant_id,
        product_code=lot.product_code,
        commercial_name=lot.name,
        category="medicine",
        storage_class=lot.storage_class,
        status=ProductStatus.ACTIVE.value,
    )
    session.add(product)
    await session.flush()
    return product


async def _seed_lot(
    session: AsyncSession,
    tenant_id: UUID,
    actor: UUID,
    warehouse: Warehouse,
    locations: dict[str, StockLocation],
    lot: LotPlan,
) -> str:
    product = await _product(session, tenant_id, lot)

    inventory = InventoryService(session, actor_user_id=actor)
    result = await inventory.receive_stock(
        tenant_id,
        StockReceiptCreate(
            warehouse_id=warehouse.id,
            location_id=locations[lot.location].id,
            product_id=product.id,
            quantity=lot.quantity,
            batch_number=lot.batch_number,
            expiry_date=TODAY + timedelta(days=lot.expiry_days),
            reference=f"BL-SAIDAL-{TODAY.year}-{lot.batch_number[-4:]}",
        ),
    )
    await session.flush()
    batch = result.balances[0].batch

    if lot.inspection:
        session.add(
            QualityInspection(
                tenant_id=tenant_id,
                batch_id=batch.id,
                product_id=product.id,
                test_type="cold_chain" if lot.storage_class == "refrigerated" else "identity",
                status=(
                    InspectionStatus.PASSED.value
                    if lot.inspection == "passed"
                    else InspectionStatus.FAILED.value
                ),
                test_date=datetime.now(UTC),
                result_summary=lot.inspection_note,
                created_by=actor,
            )
        )
        await session.flush()

    quality = QualityService(session, actor_user_id=actor, settings=get_settings())
    if lot.gate in {"under_review", "released", "rejected"}:
        await quality.start_review(tenant_id, batch.id)
    if lot.gate == "released":
        await quality.release_batch(tenant_id, batch.id)
    elif lot.gate == "rejected":
        await quality.reject_batch(tenant_id, batch.id)

    return f"{lot.batch_number:<12} {lot.gate:<13} {lot.location:<8} {lot.quantity:>5}"


# --------------------------------------------------------------- actions

#: Divergences the depot would actually be chasing on a given morning. Raised
#: through the service so each one carries its real SLA, owner and severity.
ACTION_PLANS = [
    (
        "quality.storage_condition_mismatch",
        "Chambre froide 2 : 11,4 °C pendant 2 h 40",
        "Relevé de la sonde pendant la coupure. Vérifier les lots exposés.",
        "batch",
        "INS-2208",
    ),
    (
        "inventory.putaway_incomplete",
        "Lot rangé en zone vendable sans libération",
        None,
        "batch",
        "AMO-1192",
    ),
    (
        "finance.payment_overdue",
        "Pharmacie El Nour : 318 400,00 DZD à 52 jours",
        "Relancer avant blocage du compte.",
        None,
        None,
    ),
    (
        "inventory.near_expiry_at_risk",
        "Céfazoline 1 g : 120 boîtes à 46 jours",
        "Proposer une remise avant que le stock ne soit perdu.",
        "batch",
        "CEF-7740",
    ),
    (
        "desk.staff_reported_error",
        "Facture SAIDAL 2026-3318 : 12 boîtes de plus que le BL",
        "Signalé par le comptoir. Écart à trancher avec le fournisseur.",
        None,
        None,
    ),
]


async def _seed_actions(session: AsyncSession, tenant_id: UUID, actor: UUID) -> list[str]:
    from app.domains.actions.service import ActionService
    from app.domains.actions.triggers import ActionTrigger

    batches = dict(
        (
            await session.execute(
                text("select batch_number, id from batches where tenant_id = :t").bindparams(
                    t=tenant_id
                )
            )
        ).all()
    )

    service = ActionService(session)
    lines = []
    for code, title, description, source_type, source_key in ACTION_PLANS:
        trigger = ActionTrigger(code)
        source_id = batches.get(source_key) if source_key else None
        result = await service.raise_action(
            tenant_id=tenant_id,
            trigger=trigger,
            dedupe_key=f"seed:{code}:{source_key or title[:24]}",
            title=title,
            description=description,
            source_type=source_type if source_id else None,
            source_id=source_id,
        )
        if result.created:
            await service.assign(tenant_id, result.action.id, actor)
        lines.append(
            f"{result.action.reference:<8} {'raised' if result.created else 'already there':<14}"
            f" {code}"
        )
    return lines


# ------------------------------------------------------ pharmacy and prices


#: One pharmacy that can actually sign in, so the portal has a customer.
@dataclass(frozen=True, slots=True)
class PharmacyPlan:
    """A customer, with the papers an invoice to it has to carry."""

    code: str
    name: str
    email: str
    address: str
    phone: str
    licence: str
    #: None means a cash customer: no terms, so credit control treats it
    #: differently from the two on account.
    payment_term_days: int | None


# Three, not one. A single customer leaves the order queue, the catalogue
# and credit control with nothing to tell apart, and the first thing anyone
# wants to know is what the desk looks like with several pharmacies on it.
#
# Every identifier is deliberately fake. A real NIF is fifteen digits
# belonging to a real company, and typing a plausible one into a demo risks
# printing somebody else's on an invoice.
PHARMACIES = (
    PharmacyPlan(
        "PH-0442",
        "Pharmacie El Nour",
        "pharmacie@elnour.dz",
        "12 rue Didouche Mourad, Alger Centre, Alger",
        "+213 21 00 00 00",
        "AGR-0000-00",
        45,
    ),
    PharmacyPlan(
        "PH-0518",
        "Pharmacie Ibn Sina",
        "pharmacie@ibnsina.dz",
        "7 boulevard Krim Belkacem, Bab El Oued, Alger",
        "+213 21 00 00 02",
        "AGR-0000-01",
        30,
    ),
    PharmacyPlan(
        "PH-0603",
        "Pharmacie Es Salam",
        "pharmacie@essalam.dz",
        "24 rue de Tripoli, Hussein Dey, Alger",
        "+213 21 00 00 03",
        "AGR-0000-02",
        None,
    ),
)

PHARMACY_CODE = PHARMACIES[0].code
PHARMACY_NAME = PHARMACIES[0].name
PORTAL_EMAIL = PHARMACIES[0].email
PORTAL_PASSWORD = "Demo!Passw0rd2026"

#: A price per product code, so the catalogue has something to show. These
#: are list prices in DZD, not the regulated ceiling — the pricing engine
#: works that out from a purchase price.
PRICES = {
    "SAI-AMX-500": "744.00",
    "SAI-PAR-1000": "212.00",
    "SAN-DOL-1000": "268.00",
    "NOV-INS-100": "1620.00",
    "GSK-VEN-100": "486.00",
    "SAI-IBU-400": "198.00",
    "BIO-AMO-125": "310.00",
    "SAI-DIA-10": "420.00",
    "SAI-CEF-1G": "1180.00",
}


async def _pharmacy_and_portal_user(session: AsyncSession, tenant_id: UUID, settings) -> list[str]:
    from app.domains.pharmacies.models import Pharmacy
    from app.domains.portal.models import (
        PharmacyMembership,
        PortalMembershipRole,
        PortalMembershipStatus,
        PortalUser,
        PortalUserStatus,
    )
    from app.services.passwords import PasswordHasherService

    lines: list[str] = []
    hasher = PasswordHasherService(
        time_cost=settings.password_hash_time_cost,
        memory_cost=settings.password_hash_memory_cost,
        parallelism=settings.password_hash_parallelism,
    )

    for plan in PHARMACIES:
        pharmacy = await session.scalar(
            select(Pharmacy).where(
                Pharmacy.tenant_id == tenant_id, Pharmacy.customer_code == plan.code
            )
        )
        if pharmacy is None:
            pharmacy = Pharmacy(
                tenant_id=tenant_id,
                legal_name=plan.name,
                customer_code=plan.code,
                status="active",
                country_code="DZ",
                postal_address=plan.address,
                business_phone=plan.phone,
                legal_form="Officine",
                payment_term_days=plan.payment_term_days,
                payment_terms_enabled=plan.payment_term_days is not None,
                register_number="00/00-0000000X00",
                tax_id="000000000000000",
                statistical_id="000000000000000",
                taxation_article="00000000000",
                pharmacist_licence_number=plan.licence,
            )
            session.add(pharmacy)
            await session.flush()
            lines.append(f"{plan.code:<12} pharmacy       {plan.name}")

        portal_user = await session.scalar(
            select(PortalUser).where(
                PortalUser.tenant_id == tenant_id, PortalUser.normalized_email == plan.email
            )
        )
        if portal_user is None:
            portal_user = PortalUser(
                tenant_id=tenant_id,
                email=plan.email,
                normalized_email=plan.email,
                password_hash=hasher.hash_password(PORTAL_PASSWORD),
                status=PortalUserStatus.ACTIVE.value,
            )
            session.add(portal_user)
            await session.flush()
            session.add(
                PharmacyMembership(
                    tenant_id=tenant_id,
                    pharmacy_id=pharmacy.id,
                    portal_user_id=portal_user.id,
                    role=PortalMembershipRole.PHARMACY_ADMIN.value,
                    status=PortalMembershipStatus.ACTIVE.value,
                )
            )
            await session.flush()
            lines.append(f"{plan.email:<22} portal login")

    return lines


@dataclass(frozen=True, slots=True)
class OrderPlan:
    """An order, and how far through the desk it has been pushed."""

    pharmacy_code: str
    reference: str
    #: (product code, quantity)
    lines: tuple[tuple[str, int], ...]
    #: submitted | confirmed | allocated
    stage: str
    note: str


# An empty queue teaches nothing. Three orders, each stopped at a different
# link in the chain, so the desk opens with one of every button to press.
#
# The first is deliberately short: 400 ampoules of céfazoline against 120 on
# the shelf. That is the case the desk exists for — the red banner naming
# the line to telephone about — and it only appears with real numbers
# behind it. A pharmacy could not order that through the portal, where the
# catalogue caps what it offers; this is the order that came in by phone.
ORDERS = (
    OrderPlan(
        "PH-0442",
        "CMD-ELNOUR-212",
        (("SAI-CEF-1G", 400), ("SAI-PAR-1000", 50)),
        "submitted",
        "Commande téléphonique, à rappeler pour la céfazoline.",
    ),
    OrderPlan(
        "PH-0518",
        "CMD-IBNSINA-087",
        (("SAI-AMX-500", 60), ("SAI-PAR-1000", 120)),
        "confirmed",
        "",
    ),
    OrderPlan(
        "PH-0603",
        "CMD-ESSALAM-034",
        (("SAI-AMX-500", 80), ("SAI-CEF-1G", 40)),
        "allocated",
        "",
    ),
)


async def _orders(session: AsyncSession, tenant_id: UUID, actor: UUID) -> list[str]:
    """Push each planned order as far down the chain as its stage says."""
    from app.domains.catalog.models import Product
    from app.domains.orders.models import SalesOrder
    from app.domains.orders.schemas import OrderCreate, OrderLineCreate
    from app.domains.orders.service import OrderService
    from app.domains.pharmacies.models import Pharmacy

    service = OrderService(session, actor_user_id=actor)
    lines: list[str] = []
    for plan in ORDERS:
        existing = await session.scalar(
            select(SalesOrder.id).where(
                SalesOrder.tenant_id == tenant_id,
                SalesOrder.customer_reference == plan.reference,
            )
        )
        if existing is not None:
            lines.append(f"{plan.reference:<18} already there, left alone")
            continue

        pharmacy_id = await session.scalar(
            select(Pharmacy.id).where(
                Pharmacy.tenant_id == tenant_id, Pharmacy.customer_code == plan.pharmacy_code
            )
        )
        if pharmacy_id is None:
            continue
        product_ids = []
        for code, quantity in plan.lines:
            product_id = await session.scalar(
                select(Product.id).where(
                    Product.tenant_id == tenant_id, Product.product_code == code
                )
            )
            if product_id is not None:
                product_ids.append(OrderLineCreate(product_id=product_id, quantity=quantity))
        if not product_ids:
            continue

        record = await service.create_order(
            tenant_id,
            actor,
            OrderCreate(
                pharmacy_id=pharmacy_id,
                lines=product_ids,
                customer_reference=plan.reference,
                notes=plan.note or None,
            ),
        )
        order_id = record.order.id
        await service.submit_order(tenant_id, order_id)
        if plan.stage in {"confirmed", "allocated"}:
            await service.confirm_order(tenant_id, order_id)
        if plan.stage == "allocated":
            await service.allocate_order(tenant_id, order_id)
        await session.flush()
        lines.append(f"{plan.reference:<18} order          {plan.stage}")
    return lines


async def _prices(session: AsyncSession, tenant_id: UUID) -> list[str]:
    from decimal import Decimal

    from app.domains.orders.models import ProductPrice

    priced = 0
    for code, amount in PRICES.items():
        product = await session.scalar(
            select(Product).where(Product.tenant_id == tenant_id, Product.product_code == code)
        )
        if product is None:
            continue
        existing = await session.scalar(
            select(ProductPrice).where(
                ProductPrice.tenant_id == tenant_id,
                ProductPrice.product_id == product.id,
                ProductPrice.active.is_(True),
            )
        )
        if existing is not None:
            continue
        session.add(
            ProductPrice(
                tenant_id=tenant_id,
                product_id=product.id,
                currency_code="DZD",
                unit_price=Decimal(amount),
                effective_from=TODAY,
                active=True,
            )
        )
        priced += 1
    await session.flush()
    return [f"{'prices':<12} {priced} set"] if priced else []


#: Dosage form, maker and origin per product. Kept beside the lots rather
#: than inside them: a product has these whether or not a lot of it ever
#: arrives, and the catalogue filters are built on them.
CATALOGUE_DETAIL = {
    "SAI-AMX-500": ("capsule", "Groupe SAIDAL", "DZ"),
    "SAI-PAR-1000": ("tablet", "Groupe SAIDAL", "DZ"),
    "SAN-DOL-1000": ("tablet", "Sanofi Algérie", "FR"),
    "NOV-INS-100": ("injection", "Novo Nordisk", "DK"),
    "GSK-VEN-100": ("inhalation", "GSK Algérie", "GB"),
    "SAI-IBU-400": ("tablet", "Groupe SAIDAL", "DZ"),
    "BIO-AMO-125": ("syrup", "Biopharm", "DZ"),
    "SAI-DIA-10": ("tablet", "Groupe SAIDAL", "DZ"),
    "SAI-CEF-1G": ("injection", "Groupe SAIDAL", "DZ"),
}


async def _enrich_catalogue(session: AsyncSession, tenant_id: UUID) -> list[str]:
    """Give each product its form, maker and origin.

    Without these the portal's filter panel has nothing to offer: the
    facets are counted from real columns, so an empty column is an empty
    filter rather than an invented one.
    """
    from app.domains.catalog.models import Manufacturer

    makers: dict[str, Manufacturer] = {}
    touched = 0
    for code, (form, maker_name, origin) in CATALOGUE_DETAIL.items():
        product = await session.scalar(
            select(Product).where(Product.tenant_id == tenant_id, Product.product_code == code)
        )
        if product is None or product.dosage_form is not None:
            continue
        if maker_name not in makers:
            found = await session.scalar(
                select(Manufacturer).where(
                    Manufacturer.tenant_id == tenant_id, Manufacturer.name == maker_name
                )
            )
            if found is None:
                found = Manufacturer(
                    tenant_id=tenant_id, name=maker_name, country_code=origin, status="active"
                )
                session.add(found)
                await session.flush()
            makers[maker_name] = found
        product.dosage_form = form
        product.manufacturer_id = makers[maker_name].id
        product.country_of_manufacture = origin
        touched += 1
    await session.flush()
    return [f"{'catalogue':<12} {touched} products detailed"] if touched else []


async def _ensure_tenant(session: AsyncSession, args) -> list[str]:
    """Create the tenant and its first administrator, once.

    Standing up a fresh instance should not need an interactive password
    prompt; `python -m app.cli create-tenant-admin` is still the way to add
    one by hand.
    """
    from app.domains.tenants.schemas import TenantCreate
    from app.domains.users.schemas import UserCreate
    from app.services.provisioning import TenantAdminProvisioningService

    existing = await session.scalar(
        text("select id from tenants where slug = :slug"), {"slug": args.tenant_slug}
    )
    if existing is not None:
        return []

    # provision() owns its own transaction, and the lookup above opened
    # one. Close it before handing the session over.
    await session.rollback()

    settings = get_settings()
    result = await TenantAdminProvisioningService(session, settings).provision(
        tenant=TenantCreate(
            legal_name="AT PHARM SARL",
            display_name="AT PHARM",
            slug=args.tenant_slug,
        ),
        user=UserCreate(
            email=args.admin_email,
            first_name="Sohaib",
            last_name="Owner",
        ),
        password=args.admin_password,
    )
    # The company's own papers, which every printed document carries. The
    # identifiers are placeholders of obviously-fake digits; the real ones
    # go in from the registre de commerce before a single invoice is issued,
    # because law 04-02 fines a wrong one at 80% of the invoice.
    await session.execute(
        text(
            "update tenants set legal_form = :form, activity_nature = :activity, "
            "share_capital = :capital, register_number = :rc, tax_id = :nif, "
            "statistical_id = :nis, taxation_article = :ai, "
            "postal_address = :address, business_phone = :phone, "
            "business_email = :email, bank_name = :bank, "
            "bank_account_number = :rib, invoice_tax_mention = :tax "
            "where slug = :slug"
        ),
        {
            "form": "SARL",
            "activity": "Distribution en gros de produits pharmaceutiques",
            "capital": "20000000.00",
            "rc": "00/00-0000000X00",
            "nif": "000000000000000",
            "nis": "000000000000000",
            "ai": "00000000000",
            "address": "Zone d'activité, Route de Baraki, Alger",
            "phone": "+213 21 00 00 01",
            "email": args.admin_email,
            "bank": "Banque (à renseigner)",
            "rib": "00000000000000000000",
            # Printed verbatim on every invoice. MedixOS does not decide the
            # TVA treatment of a medicine; the accountant writes this line.
            "tax": "Régime à confirmer par le comptable avant la première émission.",
            "slug": args.tenant_slug,
        },
    )
    await session.commit()
    return [f"{'tenant':<12} created      {args.tenant_slug} / {result.email}"]


async def _vehicle(session: AsyncSession, tenant_id: UUID) -> list[str]:
    """One van, so an order can actually leave the depot.

    Dispatch is refused without a vehicle assigned, which is correct —
    nobody should be able to send goods out on nothing — and it means a
    demo with no van stops one step short of delivered.
    """
    from app.domains.logistics.models import Vehicle

    found = await session.scalar(
        select(Vehicle).where(Vehicle.tenant_id == tenant_id, Vehicle.vehicle_code == "VAN-01")
    )
    if found is not None:
        return []
    session.add(
        Vehicle(
            tenant_id=tenant_id,
            vehicle_code="VAN-01",
            registration_plate="16-00123-119",
            vehicle_type="van",
            status="available",
            maintenance_state="current",
        )
    )
    await session.flush()
    return [f"{'VAN-01':<12} vehicle        Camionnette Alger"]


async def main() -> int:
    parser = argparse.ArgumentParser(prog="seed_demo")
    parser.add_argument("--tenant-slug", default="at-pharm")
    parser.add_argument(
        "--ensure-tenant",
        action="store_true",
        help="Create the tenant and its first administrator if they are absent.",
    )
    parser.add_argument("--admin-email", default="admin@atpharm.dz")
    parser.add_argument("--admin-password", default="Demo!Passw0rd2026")
    args = parser.parse_args()

    settings = get_settings()
    if not settings.database_url:
        raise SystemExit("DATABASE_URL is required.")

    engine = create_db_engine(settings.database_url)
    factory = create_session_factory(engine)
    try:
        async with factory() as session:
            if args.ensure_tenant:
                for line in await _ensure_tenant(session, args):
                    print(line)
            tenant_id, actor = await _tenant_and_actor(session, args.tenant_slug)
            async with tenant_scope(session, tenant_id):
                warehouse = await _warehouse(session, tenant_id)
                locations = await _locations(session, tenant_id, warehouse)
                await _supplier(session, tenant_id)

                existing = set(
                    (
                        await session.scalars(
                            text(
                                "select batch_number from batches where tenant_id = :t"
                            ).bindparams(t=tenant_id)
                        )
                    ).all()
                )

                for lot in LOTS:
                    if lot.batch_number in existing:
                        print(f"{lot.batch_number:<12} already there, left alone")
                        continue
                    print(await _seed_lot(session, tenant_id, actor, warehouse, locations, lot))

                for line in await _enrich_catalogue(session, tenant_id):
                    print(line)
                for line in await _vehicle(session, tenant_id):
                    print(line)
                for line in await _pharmacy_and_portal_user(session, tenant_id, settings):
                    print(line)
                for line in await _prices(session, tenant_id):
                    print(line)
                for line in await _orders(session, tenant_id, actor):
                    print(line)
                for line in await _seed_actions(session, tenant_id, actor):
                    print(line)

                await session.commit()
    finally:
        await engine.dispose()

    print(f"\nSeeded tenant {args.tenant_slug}.", file=sys.stderr)
    return 0


raise SystemExit(asyncio.run(main()))
