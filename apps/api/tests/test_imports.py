"""Loading a house's existing data from files: dry run, row errors, all or nothing.

The files here are written the way Excel and old systems write them, and
every code in them is made up for the test.
"""

from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.api.v1.imports import list_opening_balances
from app.domains.catalog.models import Manufacturer, Product, Supplier
from app.domains.catalog.service import CatalogConflict, CatalogService
from app.domains.imports.models import ImportKind, ImportRow, ImportStatus, OpeningReceivable
from app.domains.imports.service import ImportConflict, ImportService
from app.domains.inventory.models import Batch, BatchQualityStatus, InventoryBalance, StockMovement
from app.domains.pharmacies.models import Pharmacy
from app.main import create_app
from app.services.authorization import CurrentActor
from tests import test_order_pipeline as pipeline
from tests.test_order_pipeline import POSTGRES, Depot

session = pipeline.session
tenant = pipeline.tenant
actor = pipeline.actor
depot = pipeline.depot

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(not POSTGRES, reason="requires a live PostgreSQL"),
]

TODAY = date.today()


def _service(depot: Depot) -> ImportService:
    return ImportService(depot.session, actor_user_id=depot.actor)


def _csv(*lines: str, delimiter: str = ",") -> bytes:
    return "\n".join(line.replace("|", delimiter) for line in lines).encode()


def _code() -> str:
    return f"TST-{uuid4().hex[:6].upper()}"


async def _stage(depot: Depot, kind: ImportKind, content: bytes):
    return await _service(depot).stage(depot.tenant, kind, "test.csv", content, TODAY)


def _errors(report) -> set[tuple[int, str | None]]:
    return {(error["row_number"], error["field"]) for error in report.errors}


async def _products(depot: Depot, *codes: str) -> dict[str, Product]:
    return {
        product.product_code: product
        for product in await depot.session.scalars(
            select(Product).where(
                Product.tenant_id == depot.tenant, Product.product_code.in_(codes)
            )
        )
    }


# ------------------------------------------------------------------ catalogue


async def test_a_clean_catalogue_is_checked_first_and_applied_on_request(depot) -> None:
    first, second = _code(), _code()
    report = await _stage(
        depot,
        ImportKind.CATALOGUE,
        _csv(
            "product_code|commercial_name|category|storage_class|generic_name|registration_reference",
            f"{first.lower()}|Produit test A|medicine|ambient|Molécule test|REG-TEST-1",
            f"{second}|Produit test B|consumable|REFRIGERATED||",
        ),
    )
    assert report.batch.status == ImportStatus.VALIDATED
    assert report.batch.row_count == 2
    assert report.errors == []
    assert await _products(depot, first, second) == {}  # the dry run applied nothing

    done = await _service(depot).commit(depot.tenant, report.batch.id, TODAY)
    assert done.batch.status == ImportStatus.COMMITTED
    products = await _products(depot, first, second)
    assert products[first].generic_name == "Molécule test"
    assert products[first].registration_reference == "REG-TEST-1"
    assert products[second].storage_class == "refrigerated"
    rows = list(
        await depot.session.scalars(select(ImportRow).where(ImportRow.import_id == report.batch.id))
    )
    assert {row.target_id for row in rows} == {products[first].id, products[second].id}

    with pytest.raises(ImportConflict):
        await _service(depot).commit(depot.tenant, report.batch.id, TODAY)


async def test_each_bad_row_says_which_line_and_which_column(depot) -> None:
    repeated = _code()
    report = await _stage(
        depot,
        ImportKind.CATALOGUE,
        _csv(
            "product_code|commercial_name|category|storage_class|manufacturer|barcode_gtin",
            f"{_code()}|Sans stockage|medicine|||",
            f"{_code()}|Mauvaise catégorie|vitamins|ambient||",
            f"{repeated}|Doublon 1|medicine|ambient||",
            f"{repeated}|Doublon 2|medicine|ambient||",
            f"{depot.product.product_code}|Déjà là|medicine|ambient||",
            f"{_code()}|Fabricant inconnu|medicine|ambient|Labo Imaginaire|",
            f"{_code()}|Code-barres|medicine|ambient||12AB",
            f"{_code()}|Correct|medicine|ambient||",
        ),
    )
    assert report.batch.status == ImportStatus.INVALID
    assert report.batch.row_count == 8
    assert report.batch.error_count == 7
    assert _errors(report) == {
        (2, "storage_class"),
        (3, "category"),
        (4, "product_code"),
        (5, "product_code"),
        (6, "product_code"),
        (7, "manufacturer"),
        (8, "barcode_gtin"),
    }
    with pytest.raises(ImportConflict):
        await _service(depot).commit(depot.tenant, report.batch.id, TODAY)


async def test_a_known_manufacturer_is_matched_by_name(depot) -> None:
    maker = Manufacturer(tenant_id=depot.tenant, name=f"Labo Test {uuid4().hex[:4]}")
    depot.session.add(maker)
    await depot.session.flush()
    code = _code()
    report = await _stage(
        depot,
        ImportKind.CATALOGUE,
        _csv(
            "product_code|commercial_name|category|storage_class|manufacturer",
            f"{code}|Produit|medicine|ambient|{maker.name.upper()}",
        ),
    )
    await _service(depot).commit(depot.tenant, report.batch.id, TODAY)
    assert (await _products(depot, code))[code].manufacturer_id == maker.id


async def test_a_file_with_the_wrong_columns_or_encoding_is_refused_whole(depot) -> None:
    unknown = await _stage(
        depot,
        ImportKind.CATALOGUE,
        _csv(
            "product_code|commercial_name|category|storage_class|cnas",
            f"{_code()}|X|medicine|ambient|1",
        ),
    )
    assert unknown.batch.status == ImportStatus.INVALID
    assert unknown.batch.file_errors == ["Unknown columns: cnas."]
    assert unknown.batch.row_count == 0

    missing = await _stage(depot, ImportKind.CATALOGUE, _csv("product_code|commercial_name", "A|B"))
    assert missing.batch.file_errors == ["Missing columns: category, storage_class."]

    latin = await _stage(
        depot,
        ImportKind.CATALOGUE,
        "product_code,commercial_name,category,storage_class\nABC,Crème,medicine,ambient".encode(
            "cp1252"
        ),
    )
    assert "UTF-8" in latin.batch.file_errors[0]


async def test_an_excel_export_with_semicolons_and_a_bom_is_read(depot) -> None:
    code = _code()
    content = "﻿" + "Product Code;Commercial Name;Category;Storage Class\n"
    content += f"{code};Sirop test;medicine;ambient\n;;;\n"
    report = await _stage(depot, ImportKind.CATALOGUE, content.encode())
    assert report.batch.status == ImportStatus.VALIDATED
    assert report.batch.row_count == 1


async def test_the_file_is_checked_again_just_before_it_is_applied(depot) -> None:
    code = _code()
    report = await _stage(
        depot,
        ImportKind.CATALOGUE,
        _csv(
            "product_code|commercial_name|category|storage_class",
            f"{code}|Plus tard|medicine|ambient",
        ),
    )
    depot.session.add(
        Product(
            tenant_id=depot.tenant,
            product_code=code,
            commercial_name="Saisi à la main entre-temps",
            category="medicine",
            storage_class="ambient",
        )
    )
    await depot.session.flush()

    again = await _service(depot).commit(depot.tenant, report.batch.id, TODAY)
    assert again.batch.status == ImportStatus.INVALID
    assert _errors(again) == {(2, "product_code")}
    assert (await _products(depot, code))[code].commercial_name == "Saisi à la main entre-temps"


async def test_a_failure_halfway_applies_nothing(depot, monkeypatch) -> None:
    first, second = _code(), _code()
    report = await _stage(
        depot,
        ImportKind.CATALOGUE,
        _csv(
            "product_code|commercial_name|category|storage_class",
            f"{first}|Premier|medicine|ambient",
            f"{second}|Second|medicine|ambient",
        ),
    )
    original = CatalogService.create_product
    calls = 0

    async def fail_on_second(self, tenant_id, data):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise CatalogConflict("simulated failure")
        return await original(self, tenant_id, data)

    monkeypatch.setattr(CatalogService, "create_product", fail_on_second)
    savepoint = await depot.session.begin_nested()
    with pytest.raises(ImportConflict, match="Row 3"):
        await _service(depot).commit(depot.tenant, report.batch.id, TODAY)
    await savepoint.rollback()
    assert await _products(depot, first, second) == {}


async def test_an_import_can_be_set_aside_and_then_not_applied(depot) -> None:
    report = await _stage(depot, ImportKind.CATALOGUE, _csv("product_code|commercial_name", "A|B"))
    gone = await _service(depot).discard(depot.tenant, report.batch.id)
    assert gone.batch.status == ImportStatus.DISCARDED
    with pytest.raises(ImportConflict):
        await _service(depot).commit(depot.tenant, report.batch.id, TODAY)


# -------------------------------------------------------------- opening stock


async def test_opening_stock_is_booked_in_and_waits_for_release(depot) -> None:
    lot = f"LOT-{uuid4().hex[:6].upper()}"
    expiry = TODAY + timedelta(days=400)
    report = await _stage(
        depot,
        ImportKind.OPENING_STOCK,
        _csv(
            "warehouse_code|location_code|product_code|batch_number|expiry_date|quantity",
            f"{depot.warehouse.warehouse_code}|{depot.location.location_code}|"
            f"{depot.product.product_code}|{lot}|{expiry.strftime('%d/%m/%Y')}|1 200",
        ),
    )
    assert report.batch.status == ImportStatus.VALIDATED, report.errors
    done = await _service(depot).commit(depot.tenant, report.batch.id, TODAY)
    assert done.batch.status == ImportStatus.COMMITTED

    batch = await depot.session.scalar(
        select(Batch).where(Batch.tenant_id == depot.tenant, Batch.batch_number == lot)
    )
    assert batch.expiry_date == expiry
    # Booked in like any receipt: the pharmacist still decides what is sold.
    assert batch.quality_status != BatchQualityStatus.RELEASED.value
    balance = await depot.session.scalar(
        select(InventoryBalance).where(
            InventoryBalance.batch_id == batch.id, InventoryBalance.location_id == depot.location.id
        )
    )
    assert balance.quantity == 1200
    movement = await depot.session.scalar(
        select(StockMovement).where(StockMovement.batch_id == batch.id)
    )
    assert movement.reference == f"IMPORT-{report.batch.id.hex[:8].upper()}"


async def test_opening_stock_rows_are_checked_against_the_depot(depot) -> None:
    head = "warehouse_code|location_code|product_code|batch_number|expiry_date|quantity"
    where = f"{depot.warehouse.warehouse_code}|{depot.location.location_code}"
    product = depot.product.product_code
    later = (TODAY + timedelta(days=300)).isoformat()
    report = await _stage(
        depot,
        ImportKind.OPENING_STOCK,
        _csv(
            head,
            f"NOPE-DEPOT|{depot.location.location_code}|{product}|L1|{later}|5",
            f"{depot.warehouse.warehouse_code}|NOPE|{product}|L2|{later}|5",
            f"{where}|NOPE-PRODUCT|L3|{later}|5",
            f"{where}|{product}|L4|{(TODAY - timedelta(days=1)).isoformat()}|5",
            f"{where}|{product}|L5|{later}|douze",
            f"{where}|{product}|{depot.batch.batch_number}|{later}|5",
            f"{where}|{product}|L7|2027-13-45|5",
        ),
    )
    assert report.batch.status == ImportStatus.INVALID
    assert _errors(report) == {
        (2, "warehouse_code"),
        (3, "location_code"),
        (4, "product_code"),
        (5, "expiry_date"),
        (6, "quantity"),
        (7, "expiry_date"),
        (8, "expiry_date"),
    }


# --------------------------------------------------------- opening receivables


async def test_opening_balances_are_recorded_with_their_ageing(depot) -> None:
    overdue = (TODAY - timedelta(days=45)).isoformat()
    later = (TODAY + timedelta(days=20)).isoformat()
    code = depot.pharmacy.customer_code
    report = await _stage(
        depot,
        ImportKind.OPENING_RECEIVABLES,
        _csv(
            "pharmacy_code;document_number;document_date;due_date;amount",
            f"{code.lower()};FA-TEST-1;;{overdue};1 234,50",
            f"{code};FA-TEST-2;{TODAY.isoformat()};{later};99.9",
            delimiter=";",
        ),
    )
    assert report.batch.status == ImportStatus.VALIDATED, report.errors
    await _service(depot).commit(depot.tenant, report.batch.id, TODAY)

    balances = await list_opening_balances(
        actor=CurrentActor(user_id=depot.actor, tenant_id=depot.tenant, permissions=frozenset()),
        service=_service(depot),
        pharmacy_id=depot.pharmacy.id,
    )
    by_number = {balance.document_number: balance for balance in balances}
    assert by_number["FA-TEST-1"].amount == Decimal("1234.50")
    assert by_number["FA-TEST-1"].state == "overdue"
    assert by_number["FA-TEST-1"].aging_bucket == "31_60"
    assert by_number["FA-TEST-2"].amount == Decimal("99.90")
    assert by_number["FA-TEST-2"].state == "not_due"
    assert by_number["FA-TEST-2"].currency_code == "DZD"


async def test_opening_balance_rows_are_checked(depot) -> None:
    code = depot.pharmacy.customer_code
    due = (TODAY + timedelta(days=10)).isoformat()
    depot.session.add(
        OpeningReceivable(
            tenant_id=depot.tenant,
            pharmacy_id=depot.pharmacy.id,
            document_number="FA-DEJA",
            due_date=TODAY,
            amount=Decimal("10.00"),
            currency_code="DZD",
            import_id=(await _stage(depot, ImportKind.CATALOGUE, b"x")).batch.id,
        )
    )
    await depot.session.flush()
    report = await _stage(
        depot,
        ImportKind.OPENING_RECEIVABLES,
        _csv(
            "pharmacy_code|document_number|document_date|due_date|amount",
            f"NOPE-PHARMACY|FA-1||{due}|10",
            f"{code}|FA-2||{due}|1.234,50",
            f"{code}|FA-3||{due}|0",
            f"{code}|FA-4|{(TODAY + timedelta(days=30)).isoformat()}|{due}|10",
            f"{code}|FA-5||{due}|10",
            f"{code}|FA-5||{due}|10",
            f"{code}|FA-DEJA||{due}|10",
            delimiter=";",
        ),
    )
    assert _errors(report) == {
        (2, "pharmacy_code"),
        (3, "amount"),
        (4, "amount"),
        (5, "document_date"),
        (6, "document_number"),
        (7, "document_number"),
        (8, "document_number"),
    }
    count = await depot.session.scalar(
        select(func.count())
        .select_from(OpeningReceivable)
        .where(OpeningReceivable.tenant_id == depot.tenant)
    )
    assert count == 1


async def test_a_pharmacy_list_is_loaded_with_its_identifiers(depot) -> None:
    """Customer lists come from another system. The NIF and RC travel with
    them as typed; the numbers here are obvious zeros on purpose."""
    first, second = _code(), _code()
    report = await _stage(
        depot,
        ImportKind.PHARMACIES,
        _csv(
            "customer_code|legal_name|trade_name|locality|tax_id|register_number|business_email",
            f"{first.lower()}|Pharmacie Test A|Test A|Alger|000000000000000|00/00-0000000X00|",
            f"{second}|Pharmacie Test B||Oran|||a@test.example",
        ),
    )
    assert report.batch.status == ImportStatus.VALIDATED, report.errors
    done = await _service(depot).commit(depot.tenant, report.batch.id, TODAY)
    assert done.batch.status == ImportStatus.COMMITTED
    pharmacies = {
        pharmacy.customer_code: pharmacy
        for pharmacy in await depot.session.scalars(
            select(Pharmacy).where(
                Pharmacy.tenant_id == depot.tenant, Pharmacy.customer_code.in_([first, second])
            )
        )
    }
    assert pharmacies[first].tax_id == "000000000000000"
    assert pharmacies[first].register_number == "00/00-0000000X00"
    assert pharmacies[second].tax_id is None
    # Terms and limits are set per pharmacy by hand, never by a file.
    assert pharmacies[first].credit_limit is None


async def test_pharmacy_and_supplier_rows_are_checked(depot) -> None:
    repeated = _code()
    pharmacies = await _stage(
        depot,
        ImportKind.PHARMACIES,
        _csv(
            "customer_code|legal_name|business_email",
            f"{_code()}||",
            f"{repeated}|Doublon 1|",
            f"{repeated}|Doublon 2|",
            f"{depot.pharmacy.customer_code}|Déjà là|",
            f"{_code()}|Courriel|pas-un-courriel",
            "x|Code trop court|",
            f"{_code()}|Correcte|",
        ),
    )
    assert pharmacies.batch.status == ImportStatus.INVALID
    assert _errors(pharmacies) == {
        (2, "legal_name"),
        (3, "customer_code"),
        (4, "customer_code"),
        (5, "customer_code"),
        (6, "business_email"),
        (7, "customer_code"),
    }

    code = _code()
    suppliers = await _stage(
        depot,
        ImportKind.SUPPLIERS,
        _csv(
            "supplier_code|legal_name|country_code|address",
            f"{code}|Fournisseur Test|fr|Zone test",
            f"{_code()}|Pays inconnu|FRA|",
            "|Sans code||",
        ),
    )
    assert _errors(suppliers) == {(3, "country_code"), (4, "supplier_code")}

    clean = await _stage(
        depot, ImportKind.SUPPLIERS, _csv("supplier_code|legal_name", f"{code}|Fournisseur Test")
    )
    await _service(depot).commit(depot.tenant, clean.batch.id, TODAY)
    supplier = await depot.session.scalar(
        select(Supplier).where(Supplier.tenant_id == depot.tenant, Supplier.supplier_code == code)
    )
    assert supplier is not None and supplier.country_code == "DZ"


def test_the_routes_are_served() -> None:
    paths = set(create_app().openapi()["paths"])
    for path in (
        "/api/v1/imports",
        "/api/v1/imports/{kind}",
        "/api/v1/imports/templates/{kind}",
        "/api/v1/imports/{import_id}",
        "/api/v1/imports/{import_id}/commit",
        "/api/v1/imports/{import_id}/discard",
        "/api/v1/receivables/opening-balances",
    ):
        assert path in paths
