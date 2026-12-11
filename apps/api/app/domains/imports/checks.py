"""What each kind of file must contain, and how each row is checked.

Every check reads the database as it is now and changes nothing, so the same
functions serve the dry run and the second look taken just before a file is
applied: data can change between the two, and applying a file checked last
week against today's catalogue is how duplicates get in.

Each checker returns, per row, either the values ready to apply or the list
of problems with it, never both.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.catalog.models import Manufacturer, Product, ProductStatus, Supplier
from app.domains.catalog.schemas import ProductCreate, SupplierCreate
from app.domains.imports.models import ImportKind, OpeningReceivable
from app.domains.imports.reading import CellError, parse_amount, parse_date, parse_quantity, text
from app.domains.inventory.models import (
    Batch,
    BatchQualityStatus,
    BatchStatus,
    LocationStatus,
    StockLocation,
    Warehouse,
    WarehouseStatus,
)
from app.domains.pharmacies.models import Pharmacy
from app.domains.pharmacies.schemas import LEGAL_IDENTITY_FIELDS, PharmacyCreate

#: Columns per kind. The CNAS reimbursement and generic flags are left out on
#: purpose: the platform has no such columns yet, and what they should hold is
#: one of the open questions for the house.
COLUMNS: dict[ImportKind, tuple[tuple[str, ...], tuple[str, ...]]] = {
    ImportKind.CATALOGUE: (
        ("product_code", "commercial_name", "category", "storage_class"),
        (
            "generic_name",
            "strength",
            "dosage_form",
            "presentation",
            "manufacturer",
            "country_of_manufacture",
            "barcode_gtin",
            "registration_reference",
        ),
    ),
    ImportKind.OPENING_STOCK: (
        (
            "warehouse_code",
            "location_code",
            "product_code",
            "batch_number",
            "expiry_date",
            "quantity",
        ),
        ("manufacture_date",),
    ),
    ImportKind.OPENING_RECEIVABLES: (
        ("pharmacy_code", "document_number", "due_date", "amount"),
        ("document_date",),
    ),
    # Payment terms and credit limits are left out on purpose: each is set on
    # the pharmacy by the person who answers for it, never loaded in bulk.
    ImportKind.PHARMACIES: (
        ("customer_code", "legal_name"),
        (
            "trade_name",
            "region_code",
            "region_name",
            "locality",
            "postal_address",
            "business_phone",
            "business_email",
            *LEGAL_IDENTITY_FIELDS,
        ),
    ),
    ImportKind.SUPPLIERS: (
        ("supplier_code", "legal_name"),
        ("display_name", "country_code", "business_phone", "business_email", "address"),
    ),
}


@dataclass(slots=True)
class RowCheck:
    line: int
    values: dict[str, Any] = field(default_factory=dict)
    errors: list[dict[str, str | None]] = field(default_factory=list)

    def fail(self, column: str | None, message: str) -> None:
        self.errors.append({"field": column, "message": message})


def _code(value: str | None) -> str | None:
    value = text(value)
    return value.upper() if value else None


def _required(check: RowCheck, raw: dict[str, str], column: str) -> str | None:
    value = text(raw.get(column))
    if value is None:
        check.fail(column, "Required.")
    return value


def _cell(check: RowCheck, column: str, raw: dict[str, str], parse, *, required: bool):
    value = text(raw.get(column))
    if value is None:
        if required:
            check.fail(column, "Required.")
        return None
    try:
        return parse(value)
    except CellError as exc:
        check.fail(column, str(exc))
        return None


def _start(rows: list[tuple[int, dict[str, str], bool]]) -> list[RowCheck]:
    checks = []
    for line, _raw, overflow in rows:
        check = RowCheck(line=line)
        if overflow:
            check.fail(None, "This row has more cells than the header has columns.")
        checks.append(check)
    return checks


async def check_catalogue(
    session: AsyncSession, tenant_id: UUID, rows: list[tuple[int, dict[str, str], bool]]
) -> list[RowCheck]:
    checks = _start(rows)
    codes = [_code(raw.get("product_code")) for _, raw, _ in rows]
    repeated = {code for code, count in Counter(c for c in codes if c).items() if count > 1}
    existing = set(
        await session.scalars(
            select(Product.product_code).where(
                Product.tenant_id == tenant_id, Product.product_code.in_({c for c in codes if c})
            )
        )
    )
    manufacturers = {
        name.casefold(): manufacturer_id
        for manufacturer_id, name in (
            await session.execute(
                select(Manufacturer.id, Manufacturer.name).where(
                    Manufacturer.tenant_id == tenant_id
                )
            )
        ).all()
    }
    for check, (_, raw, _), code in zip(checks, rows, codes, strict=True):
        for column in ("category", "storage_class"):
            # The product model has defaults for both; an import must not
            # quietly store a fridge line as ambient because a cell was empty.
            _required(check, raw, column)
        manufacturer_id = None
        if manufacturer := text(raw.get("manufacturer")):
            manufacturer_id = manufacturers.get(manufacturer.casefold())
            if manufacturer_id is None:
                check.fail("manufacturer", "No manufacturer by that name. Add it first.")
        if code in repeated:
            check.fail("product_code", "This code appears more than once in the file.")
        if code in existing:
            check.fail("product_code", "A product with this code already exists.")
        fields = {
            name: value
            for name in COLUMNS[ImportKind.CATALOGUE][0] + COLUMNS[ImportKind.CATALOGUE][1]
            if name != "manufacturer" and (value := text(raw.get(name))) is not None
        }
        for name in ("category", "storage_class", "dosage_form"):
            if name in fields:
                fields[name] = fields[name].lower()
        try:
            product = ProductCreate(**fields, manufacturer_id=manufacturer_id)
        except ValidationError as exc:
            for error in exc.errors():
                column = str(error["loc"][0]) if error["loc"] else None
                if column in ("category", "storage_class") and column not in fields:
                    continue  # already reported as required
                message = str(error["msg"]).removeprefix("Value error, ")
                check.fail(column, message)
        else:
            if not check.errors:
                check.values = {"product": product}
    return checks


async def check_opening_stock(
    session: AsyncSession,
    tenant_id: UUID,
    rows: list[tuple[int, dict[str, str], bool]],
    today: date,
) -> list[RowCheck]:
    checks = _start(rows)
    warehouses = {
        warehouse.warehouse_code: warehouse
        for warehouse in await session.scalars(
            select(Warehouse).where(Warehouse.tenant_id == tenant_id)
        )
    }
    locations = {
        (location.warehouse_id, location.location_code): location
        for location in await session.scalars(
            select(StockLocation).where(StockLocation.tenant_id == tenant_id)
        )
    }
    product_codes = {_code(raw.get("product_code")) for _, raw, _ in rows} - {None}
    products = {
        product.product_code: product
        for product in await session.scalars(
            select(Product).where(
                Product.tenant_id == tenant_id, Product.product_code.in_(product_codes)
            )
        )
    }
    batches = {
        (batch.product_id, batch.batch_number): batch
        for batch in await session.scalars(
            select(Batch).where(
                Batch.tenant_id == tenant_id,
                Batch.product_id.in_({product.id for product in products.values()}),
            )
        )
    }

    seen_lines: Counter[tuple] = Counter()
    lot_expiry: dict[tuple[str, str], set[date]] = {}
    for check, (_, raw, _) in zip(checks, rows, strict=True):
        warehouse_code = _code(raw.get("warehouse_code"))
        location_code = _code(raw.get("location_code"))
        product_code = _code(raw.get("product_code"))
        batch_number = text(raw.get("batch_number"))
        expiry = _cell(check, "expiry_date", raw, parse_date, required=True)
        manufactured = _cell(check, "manufacture_date", raw, parse_date, required=False)
        quantity = _cell(check, "quantity", raw, parse_quantity, required=True)
        for column, value in (
            ("warehouse_code", warehouse_code),
            ("location_code", location_code),
            ("product_code", product_code),
            ("batch_number", batch_number),
        ):
            if value is None:
                check.fail(column, "Required.")
        if batch_number is not None and len(batch_number) > 120:
            check.fail("batch_number", "Longer than 120 characters.")

        warehouse = warehouses.get(warehouse_code) if warehouse_code else None
        if warehouse_code and warehouse is None:
            check.fail("warehouse_code", "No depot with this code.")
        elif warehouse is not None and warehouse.status != WarehouseStatus.ACTIVE.value:
            check.fail("warehouse_code", "This depot is inactive.")
        location = locations.get((warehouse.id, location_code)) if warehouse else None
        if warehouse is not None and location_code and location is None:
            check.fail("location_code", "No location with this code in this depot.")
        elif location is not None and location.status != LocationStatus.ACTIVE.value:
            check.fail("location_code", "This location is inactive.")
        product = products.get(product_code) if product_code else None
        if product_code and product is None:
            check.fail("product_code", "No product with this code. Import the catalogue first.")
        elif product is not None and product.status != ProductStatus.ACTIVE.value:
            check.fail("product_code", "This product is not active.")

        if expiry is not None and expiry < today:
            check.fail(
                "expiry_date",
                "This lot has expired. Expired stock cannot be booked in as available.",
            )
        if expiry is not None and manufactured is not None and manufactured > expiry:
            check.fail("manufacture_date", "After the expiry date.")

        batch = None
        if product is not None and batch_number:
            batch = batches.get((product.id, batch_number))
            if batch is not None:
                if expiry is not None and batch.expiry_date != expiry:
                    check.fail(
                        "expiry_date",
                        f"Lot {batch_number} is already recorded with expiry "
                        f"{batch.expiry_date.isoformat()}.",
                    )
                if batch.status != BatchStatus.ACTIVE.value:
                    check.fail("batch_number", "This lot is blocked.")
                if batch.quality_status == BatchQualityStatus.REJECTED.value:
                    check.fail("batch_number", "This lot was rejected.")
            if expiry is not None:
                lot_expiry.setdefault((product_code, batch_number), set()).add(expiry)
        if location is not None and product is not None and batch_number:
            seen_lines[(location.id, product.id, batch_number)] += 1

        check.values = {
            "warehouse": warehouse,
            "location": location,
            "product": product,
            "batch": batch,
            "batch_number": batch_number,
            "expiry_date": expiry,
            "manufacture_date": manufactured,
            "quantity": quantity,
        }

    for check, (_, raw, _) in zip(checks, rows, strict=True):
        key_product = _code(raw.get("product_code"))
        key_batch = text(raw.get("batch_number"))
        if len(lot_expiry.get((key_product, key_batch), set())) > 1:
            check.fail("expiry_date", "The same lot has different expiry dates in the file.")
        values = check.values
        if (
            values.get("location") is not None
            and values.get("product") is not None
            and seen_lines[(values["location"].id, values["product"].id, key_batch)] > 1
        ):
            check.fail("batch_number", "This lot appears more than once for the same location.")
        if check.errors:
            check.values = {}
    return checks


async def check_opening_receivables(
    session: AsyncSession, tenant_id: UUID, rows: list[tuple[int, dict[str, str], bool]]
) -> list[RowCheck]:
    checks = _start(rows)
    codes = {_code(raw.get("pharmacy_code")) for _, raw, _ in rows} - {None}
    pharmacies = {
        pharmacy.customer_code: pharmacy
        for pharmacy in await session.scalars(
            select(Pharmacy).where(
                Pharmacy.tenant_id == tenant_id, Pharmacy.customer_code.in_(codes)
            )
        )
    }
    existing = set(
        (
            await session.execute(
                select(OpeningReceivable.pharmacy_id, OpeningReceivable.document_number).where(
                    OpeningReceivable.tenant_id == tenant_id
                )
            )
        ).all()
    )
    keys = [
        (_code(raw.get("pharmacy_code")), text(raw.get("document_number"))) for _, raw, _ in rows
    ]
    repeated = {key for key, count in Counter(keys).items() if count > 1 and all(key)}
    for check, (_, raw, _), key in zip(checks, rows, keys, strict=True):
        code, number = key
        if code is None:
            check.fail("pharmacy_code", "Required.")
        if number is None:
            check.fail("document_number", "Required.")
        elif len(number) > 64:
            check.fail("document_number", "Longer than 64 characters.")
        due = _cell(check, "due_date", raw, parse_date, required=True)
        issued = _cell(check, "document_date", raw, parse_date, required=False)
        amount: Decimal | None = _cell(check, "amount", raw, parse_amount, required=True)
        if due is not None and issued is not None and issued > due:
            check.fail("document_date", "After the due date.")
        pharmacy = pharmacies.get(code) if code else None
        if code and pharmacy is None:
            check.fail("pharmacy_code", "No pharmacy with this customer code.")
        if key in repeated:
            check.fail("document_number", "This document appears more than once in the file.")
        if pharmacy is not None and (pharmacy.id, number) in existing:
            check.fail(
                "document_number", "An opening balance with this number is already recorded."
            )
        if not check.errors:
            check.values = {
                "pharmacy": pharmacy,
                "document_number": number,
                "document_date": issued,
                "due_date": due,
                "amount": amount,
            }
    return checks


def _validation_errors(check: RowCheck, exc: ValidationError) -> None:
    for error in exc.errors():
        column = str(error["loc"][0]) if error["loc"] else None
        check.fail(column, str(error["msg"]).removeprefix("Value error, "))


async def _check_parties(
    session: AsyncSession,
    tenant_id: UUID,
    rows: list[tuple[int, dict[str, str], bool]],
    kind: ImportKind,
    code_column: str,
    existing_codes,
    schema,
    noun: str,
) -> list[RowCheck]:
    """Pharmacies and suppliers: one new record per row, keyed by its code."""
    checks = _start(rows)
    codes = [_code(raw.get(code_column)) for _, raw, _ in rows]
    repeated = {code for code, count in Counter(c for c in codes if c).items() if count > 1}
    existing = set(await session.scalars(existing_codes({c for c in codes if c})))
    required, optional = COLUMNS[kind]
    for check, (_, raw, _), code in zip(checks, rows, codes, strict=True):
        if code in repeated:
            check.fail(code_column, "This code appears more than once in the file.")
        if code in existing:
            check.fail(code_column, f"A {noun} with this code already exists.")
        fields = {name: value for name in required + optional if (value := text(raw.get(name)))}
        for name in required:
            if name not in fields:
                check.fail(name, "Required.")
        if any(name not in fields for name in required):
            continue
        try:
            record = schema(**fields)
        except ValidationError as exc:
            _validation_errors(check, exc)
        else:
            if not check.errors:
                check.values = {"record": record}
    return checks


async def check_pharmacies(
    session: AsyncSession, tenant_id: UUID, rows: list[tuple[int, dict[str, str], bool]]
) -> list[RowCheck]:
    return await _check_parties(
        session,
        tenant_id,
        rows,
        ImportKind.PHARMACIES,
        "customer_code",
        lambda codes: select(Pharmacy.customer_code).where(
            Pharmacy.tenant_id == tenant_id, Pharmacy.customer_code.in_(codes)
        ),
        PharmacyCreate,
        "pharmacy",
    )


async def check_suppliers(
    session: AsyncSession, tenant_id: UUID, rows: list[tuple[int, dict[str, str], bool]]
) -> list[RowCheck]:
    return await _check_parties(
        session,
        tenant_id,
        rows,
        ImportKind.SUPPLIERS,
        "supplier_code",
        lambda codes: select(Supplier.supplier_code).where(
            Supplier.tenant_id == tenant_id, Supplier.supplier_code.in_(codes)
        ),
        SupplierCreate,
        "supplier",
    )


async def check_rows(
    session: AsyncSession,
    tenant_id: UUID,
    kind: ImportKind,
    rows: list[tuple[int, dict[str, str], bool]],
    today: date,
) -> list[RowCheck]:
    if kind == ImportKind.CATALOGUE:
        return await check_catalogue(session, tenant_id, rows)
    if kind == ImportKind.OPENING_STOCK:
        return await check_opening_stock(session, tenant_id, rows, today)
    if kind == ImportKind.PHARMACIES:
        return await check_pharmacies(session, tenant_id, rows)
    if kind == ImportKind.SUPPLIERS:
        return await check_suppliers(session, tenant_id, rows)
    return await check_opening_receivables(session, tenant_id, rows)
