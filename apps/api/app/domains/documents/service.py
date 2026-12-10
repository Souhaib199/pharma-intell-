"""Assembling the three documents a depot prints.

A note on tax. MedixOS does not decide what the TVA treatment of a
medicine is, and does not compute a tax amount. The sources disagree about
whether medicines on the national nomenclature are exempt under article 9
of the code des taxes sur le chiffre d'affaires or carry the reduced rate
under article 23, and an invoice is the wrong place to resolve that: law
04-02 fines a wrong invoice, not a wrong opinion. So the tenant stores one
sentence, written by its accountant, and the invoice prints it verbatim.
The invoice schema enforces `grand_total = subtotal`, so the only amount
this system can currently express is a zero tax. The day the depot sells
parapharmacie at 19%, that constraint and this note both have to change.

The decree's required mentions that the data cannot supply are returned as
codes rather than left blank, so the person at the printer finds out before
the customer does.
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.catalog.models import Manufacturer, Product
from app.domains.documents.schemas import (
    BatchLabel,
    BatchLabelSheet,
    DeliveryDocument,
    DeliveryDocumentLine,
    DeliveryProofSummary,
    InvoiceDocument,
    InvoiceDocumentLine,
    PartyIdentity,
)
from app.domains.fulfillment.models import FulfillmentLine
from app.domains.inventory.models import Batch, InventoryBalance, StockLocation
from app.domains.logistics.models import Delivery, Vehicle
from app.domains.logistics.proof_models import DeliveryProof, DeliveryProofLine
from app.domains.orders.models import SalesOrder
from app.domains.pharmacies.models import Pharmacy
from app.domains.receivables.amount_words import french_words
from app.domains.receivables.models import Invoice, InvoiceLine
from app.domains.tenants.models import Tenant


class DocumentNotFound(Exception):
    """The document being printed does not exist in this tenant."""


# Mentions décret exécutif 05-468 requires of both parties. The codes are
# translated by whatever is about to print the document.
SELLER_REQUIRED: tuple[tuple[str, str], ...] = (
    ("address", "seller.address"),
    ("register_number", "seller.register_number"),
    ("tax_id", "seller.tax_id"),
    ("statistical_id", "seller.statistical_id"),
)
BUYER_REQUIRED: tuple[tuple[str, str], ...] = (
    ("address", "buyer.address"),
    ("register_number", "buyer.register_number"),
    ("tax_id", "buyer.tax_id"),
    ("statistical_id", "buyer.statistical_id"),
)


@dataclass(frozen=True, slots=True)
class _ProofTotals:
    summary: DeliveryProofSummary | None
    received: dict[tuple[UUID, UUID], int]

    @property
    def counted(self) -> bool:
        return self.summary is not None


class DocumentService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def invoice_document(self, tenant_id: UUID, invoice_id: UUID) -> InvoiceDocument:
        invoice = await self.session.scalar(
            select(Invoice).where(Invoice.tenant_id == tenant_id, Invoice.id == invoice_id)
        )
        if invoice is None:
            raise DocumentNotFound
        tenant = await self._tenant(tenant_id)
        seller = _seller_identity(tenant)
        order_number = await self.session.scalar(
            select(SalesOrder.order_number).where(
                SalesOrder.tenant_id == tenant_id, SalesOrder.id == invoice.order_id
            )
        )
        delivery_numbers = list(
            (
                await self.session.scalars(
                    select(Delivery.delivery_number)
                    .where(Delivery.tenant_id == tenant_id, Delivery.order_id == invoice.order_id)
                    .order_by(Delivery.delivery_number)
                )
            ).all()
        )
        lines = (
            await self.session.scalars(
                select(InvoiceLine)
                .where(
                    InvoiceLine.tenant_id == tenant_id,
                    InvoiceLine.invoice_id == invoice.id,
                )
                .order_by(InvoiceLine.product_name_snapshot)
            )
        ).all()
        # The buyer is read from the invoice's own snapshots, not from the
        # pharmacy record. A reprint has to say what the original said.
        buyer = PartyIdentity(
            name=invoice.pharmacy_name_snapshot,
            address=invoice.pharmacy_address_snapshot,
            register_number=invoice.pharmacy_register_number_snapshot,
            tax_id=invoice.pharmacy_tax_id_snapshot,
            statistical_id=invoice.pharmacy_statistical_id_snapshot,
            taxation_article=invoice.pharmacy_taxation_article_snapshot,
            customer_code=invoice.pharmacy_code_snapshot,
        )
        return InvoiceDocument(
            seller=seller,
            buyer=buyer,
            invoice_number=invoice.invoice_number,
            status=invoice.status,
            order_number=order_number or "",
            delivery_numbers=delivery_numbers,
            issue_date=invoice.issue_date,
            due_date=invoice.due_date,
            payment_term_days=invoice.payment_term_days_snapshot,
            currency_code=invoice.currency_code,
            lines=[
                InvoiceDocumentLine(
                    designation=_designation(
                        line.product_name_snapshot,
                        line.strength_snapshot,
                        line.presentation_snapshot,
                    ),
                    product_code=line.product_code_snapshot,
                    quantity=line.quantity,
                    unit_price=line.unit_price,
                    line_total=line.line_total,
                )
                for line in lines
            ],
            subtotal=invoice.subtotal,
            grand_total=invoice.grand_total,
            total_in_words=french_words(invoice.grand_total),
            tax_mention=tenant.invoice_tax_mention,
            missing_mentions=_missing(seller, buyer),
        )

    async def delivery_document(self, tenant_id: UUID, delivery_id: UUID) -> DeliveryDocument:
        delivery = await self.session.scalar(
            select(Delivery).where(Delivery.tenant_id == tenant_id, Delivery.id == delivery_id)
        )
        if delivery is None:
            raise DocumentNotFound
        seller = _seller_identity(await self._tenant(tenant_id))
        buyer = await self._buyer(tenant_id, delivery.pharmacy_id)
        order_number = await self.session.scalar(
            select(SalesOrder.order_number).where(
                SalesOrder.tenant_id == tenant_id, SalesOrder.id == delivery.order_id
            )
        )
        invoice_number = await self.session.scalar(
            select(Invoice.invoice_number).where(
                Invoice.tenant_id == tenant_id, Invoice.order_id == delivery.order_id
            )
        )
        registration = None
        if delivery.vehicle_id is not None:
            registration = await self.session.scalar(
                select(Vehicle.registration_plate).where(
                    Vehicle.tenant_id == tenant_id, Vehicle.id == delivery.vehicle_id
                )
            )
        rows = (
            await self.session.execute(
                select(FulfillmentLine, Product, Batch)
                .join(
                    Product,
                    and_(
                        Product.tenant_id == FulfillmentLine.tenant_id,
                        Product.id == FulfillmentLine.product_id,
                    ),
                )
                .join(
                    Batch,
                    and_(
                        Batch.tenant_id == FulfillmentLine.tenant_id,
                        Batch.id == FulfillmentLine.batch_id,
                    ),
                )
                .where(
                    FulfillmentLine.tenant_id == tenant_id,
                    FulfillmentLine.fulfillment_id == delivery.fulfillment_id,
                )
                .order_by(Product.commercial_name, Batch.expiry_date)
            )
        ).all()
        proof = await self._proof(tenant_id, delivery.id)
        lines = [
            DeliveryDocumentLine(
                designation=_designation(
                    product.commercial_name, product.strength, product.presentation
                ),
                product_code=product.product_code,
                batch_number=batch.batch_number,
                expiry_date=batch.expiry_date,
                storage_class=product.storage_class,
                registration_reference=product.registration_reference,
                quantity_loaded=line.quantity,
                quantity_received=(
                    proof.received.get((product.id, batch.id), 0) if proof.counted else None
                ),
            )
            for line, product, batch in rows
        ]
        return DeliveryDocument(
            seller=seller,
            buyer=buyer,
            delivery_number=delivery.delivery_number,
            status=delivery.status,
            order_number=order_number or "",
            invoice_number=invoice_number,
            planned_date=delivery.planned_date,
            dispatched_at=delivery.dispatched_at,
            delivered_at=delivery.delivered_at,
            vehicle_registration=registration,
            lines=lines,
            total_units_loaded=sum(line.quantity_loaded for line in lines),
            total_units_received=(
                sum(line.quantity_received or 0 for line in lines) if proof.counted else None
            ),
            proof=proof.summary,
            notes=delivery.delivery_notes,
            # A delivery note is not a tax document, so the decree's
            # identifiers are not all required on it. The pharmacy's
            # address and licence are, because that is who may receive
            # medicines and where.
            missing_mentions=_missing_for_delivery(seller, buyer),
        )

    async def batch_labels(self, tenant_id: UUID, batch_ids: list[UUID]) -> BatchLabelSheet:
        rows = (
            await self.session.execute(
                select(Batch, Product, Manufacturer.name)
                .join(
                    Product,
                    and_(Product.tenant_id == Batch.tenant_id, Product.id == Batch.product_id),
                )
                .outerjoin(
                    Manufacturer,
                    and_(
                        Manufacturer.tenant_id == Product.tenant_id,
                        Manufacturer.id == Product.manufacturer_id,
                    ),
                )
                .where(Batch.tenant_id == tenant_id, Batch.id.in_(batch_ids))
                .order_by(Product.commercial_name, Batch.expiry_date)
            )
        ).all()
        if not rows:
            raise DocumentNotFound
        placements = await self._placements(tenant_id, [batch.id for batch, _, _ in rows])
        return BatchLabelSheet(
            labels=[
                BatchLabel(
                    batch_id=batch.id,
                    batch_number=batch.batch_number,
                    product_code=product.product_code,
                    product_name=product.commercial_name,
                    strength=product.strength,
                    presentation=product.presentation,
                    manufacturer=maker,
                    expiry_date=batch.expiry_date,
                    received_date=batch.received_date,
                    storage_class=product.storage_class,
                    quality_status=batch.quality_status,
                    quantity=placements.get(batch.id, (0, None))[0],
                    location_code=placements.get(batch.id, (0, None))[1],
                )
                for batch, product, maker in rows
            ],
        )

    async def _placements(
        self, tenant_id: UUID, batch_ids: list[UUID]
    ) -> dict[UUID, tuple[int, str | None]]:
        """Where each lot is and how much of it there is.

        A lot split across two locations gets its quantity summed and the
        location left blank rather than one of the two picked at random: a
        label that names the wrong shelf sends someone to the wrong shelf.
        """
        rows = (
            await self.session.execute(
                select(
                    InventoryBalance.batch_id,
                    InventoryBalance.quantity,
                    StockLocation.location_code,
                )
                .join(
                    StockLocation,
                    and_(
                        StockLocation.tenant_id == InventoryBalance.tenant_id,
                        StockLocation.id == InventoryBalance.location_id,
                    ),
                )
                .where(
                    InventoryBalance.tenant_id == tenant_id,
                    InventoryBalance.batch_id.in_(batch_ids),
                    InventoryBalance.quantity > 0,
                )
            )
        ).all()
        totals: dict[UUID, int] = {}
        codes: dict[UUID, set[str]] = {}
        for batch_id, quantity, code in rows:
            totals[batch_id] = totals.get(batch_id, 0) + quantity
            codes.setdefault(batch_id, set()).add(code)
        return {
            batch_id: (
                total,
                next(iter(codes[batch_id])) if len(codes.get(batch_id, ())) == 1 else None,
            )
            for batch_id, total in totals.items()
        }

    async def _proof(self, tenant_id: UUID, delivery_id: UUID) -> _ProofTotals:
        proof = await self.session.scalar(
            select(DeliveryProof).where(
                DeliveryProof.tenant_id == tenant_id, DeliveryProof.delivery_id == delivery_id
            )
        )
        if proof is None:
            return _ProofTotals(summary=None, received={})
        lines = (
            await self.session.scalars(
                select(DeliveryProofLine).where(
                    DeliveryProofLine.tenant_id == tenant_id,
                    DeliveryProofLine.proof_id == proof.id,
                )
            )
        ).all()
        return _ProofTotals(
            summary=DeliveryProofSummary(
                received_by_name=proof.received_by_name,
                received_by_capacity=proof.received_by_capacity,
                received_at=proof.received_at,
                notes=proof.notes,
            ),
            received={(line.product_id, line.batch_id): line.received_quantity for line in lines},
        )

    async def _tenant(self, tenant_id: UUID) -> Tenant:
        tenant = await self.session.get(Tenant, tenant_id)
        if tenant is None:
            raise DocumentNotFound
        return tenant

    async def _buyer(self, tenant_id: UUID, pharmacy_id: UUID | None) -> PartyIdentity:
        if pharmacy_id is None:
            raise DocumentNotFound
        pharmacy = await self.session.scalar(
            select(Pharmacy).where(Pharmacy.tenant_id == tenant_id, Pharmacy.id == pharmacy_id)
        )
        if pharmacy is None:
            raise DocumentNotFound
        return PartyIdentity(
            name=pharmacy.trade_name or pharmacy.legal_name,
            legal_form=pharmacy.legal_form,
            address=pharmacy.postal_address,
            phone=pharmacy.business_phone,
            email=pharmacy.business_email,
            register_number=pharmacy.register_number,
            tax_id=pharmacy.tax_id,
            statistical_id=pharmacy.statistical_id,
            taxation_article=pharmacy.taxation_article,
            pharmacist_licence_number=pharmacy.pharmacist_licence_number,
            customer_code=pharmacy.customer_code,
        )


def _seller_identity(tenant: Tenant) -> PartyIdentity:
    return PartyIdentity(
        name=tenant.legal_name,
        legal_form=tenant.legal_form,
        activity_nature=tenant.activity_nature,
        share_capital=tenant.share_capital,
        address=tenant.postal_address,
        phone=tenant.business_phone,
        fax=tenant.business_fax,
        email=tenant.business_email,
        register_number=tenant.register_number,
        tax_id=tenant.tax_id,
        statistical_id=tenant.statistical_id,
        taxation_article=tenant.taxation_article,
        bank_name=tenant.bank_name,
        bank_account_number=tenant.bank_account_number,
    )


def _designation(name: str, strength: str | None, presentation: str | None) -> str:
    """The decree asks for a precise designation, so the dose is part of it.

    Two lots of the same brand at different strengths are different
    products to a pharmacist, and an invoice line that says only the brand
    is the start of an argument.
    """
    return " ".join(part for part in (name, strength, presentation) if part)


def _missing(seller: PartyIdentity, buyer: PartyIdentity) -> list[str]:
    missing = [code for field, code in SELLER_REQUIRED if not getattr(seller, field)]
    missing += [code for field, code in BUYER_REQUIRED if not getattr(buyer, field)]
    return missing


def _missing_for_delivery(seller: PartyIdentity, buyer: PartyIdentity) -> list[str]:
    missing: list[str] = []
    if not seller.address:
        missing.append("seller.address")
    if not buyer.address:
        missing.append("buyer.address")
    if not buyer.pharmacist_licence_number:
        missing.append("buyer.pharmacist_licence_number")
    return missing
