"""Selling price from purchase price.

Two things make this harder than a multiplication.

First, "22%" is ambiguous and the two readings give different money. A 22%
*markup on cost* on 1 000 DZD is 1 220. A 22% *margin on the selling
price* on the same cost is 1 282.05, because the margin is a share of the
price rather than of the cost. On a million-dinar month that gap is about
fifty thousand dinars. Rather than guess, both are implemented and the
tenant's policy picks one: when the accountant answers, it is a stored
value and not a rebuild.

Second, Algerian pharmaceutical margins are capped. Décret exécutif 98-44
of 1 February 1998 sets ceiling margins for wholesale distribution in four
bands, assigned inversely to the ex-factory or CAF price: the cheaper the
medicine, the larger the permitted percentage. The band thresholds are
written in 1998 dinars and the percentages in circulation come from a
single comparative paper, so both live in the tenant's policy as data to
be corrected rather than as constants in code. What is not in doubt, and
is what this module enforces, is the shape: a ceiling, applied per band,
that a computed margin may not exceed.

Parapharmacy, supplements and non-reimbursable lines sit outside the
regulated schedule and take the commercial margin uncapped.
"""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

DINAR = Decimal("0.01")
ONE = Decimal("1")
HUNDRED = Decimal("100")


class MarginBasis(StrEnum):
    """Which of the two readings of "a 22% margin" the business means.

    COST_MARKUP   price = cost x (1 + rate)
    SALE_MARGIN   price = cost / (1 - rate)   the margin is a share of price
    """

    COST_MARKUP = "cost_markup"
    SALE_MARGIN = "sale_margin"


class Origin(StrEnum):
    IMPORTED = "imported"
    LOCAL = "local"


@dataclass(frozen=True, slots=True)
class MarginBand:
    """A ceiling margin for purchase prices up to `up_to`.

    `up_to` of None is the open-ended top band, which is why the list is
    ordered and the last entry carries no bound: the 1998 thresholds are
    long overtaken by inflation and a band with a hard upper limit would
    simply stop matching.
    """

    up_to: Decimal | None
    ceiling_rate: Decimal


@dataclass(frozen=True, slots=True)
class MarginPolicy:
    """Everything about margin that belongs to the business, not the code.

    Defaults carry AT PHARM's stated policy so the engine is usable before
    anyone opens a settings screen, and every number is overridable because
    every one of them is a commercial or regulatory decision that will
    change.
    """

    basis: MarginBasis = MarginBasis.COST_MARKUP
    #: Imported lines: 10%, which is also the regulated top band.
    imported_rate: Decimal = Decimal("0.10")
    #: Locally manufactured lines, before any handling criteria.
    local_rate: Decimal = Decimal("0.22")
    #: The ceiling a local line may reach once criteria are added.
    local_rate_max: Decimal = Decimal("0.30")
    #: Added per handling criterion met, cumulatively: glass ampoules, a
    #: cold chain, a carton over ten kilos, special purchase terms. They
    #: stack, so three criteria on a 22% line make 28%.
    criterion_rate: Decimal = Decimal("0.02")
    #: Regressive ceilings by purchase price, cheapest band first.
    regulated_bands: tuple[MarginBand, ...] = field(
        default_factory=lambda: (
            MarginBand(up_to=Decimal("700"), ceiling_rate=Decimal("0.20")),
            MarginBand(up_to=Decimal("1100"), ceiling_rate=Decimal("0.15")),
            MarginBand(up_to=Decimal("1500"), ceiling_rate=Decimal("0.12")),
            MarginBand(up_to=None, ceiling_rate=Decimal("0.10")),
        )
    )
    #: Categories outside the regulated schedule.
    unregulated_categories: frozenset[str] = frozenset(
        {"parapharmacy", "supplement", "cosmetic", "medical_device"}
    )
    #: Stock that has not moved for this long has its margin halved, to get
    #: cash back out of it before it becomes a write-off.
    dormant_after_days: int = 60
    dormant_rate_multiplier: Decimal = Decimal("0.5")


@dataclass(frozen=True, slots=True)
class MarginInput:
    purchase_price: Decimal
    origin: Origin
    category: str
    #: How many of the cumulative handling criteria this product meets.
    criteria_met: int = 0
    #: Days since the last sale of this product, if known.
    days_dormant: int | None = None


@dataclass(frozen=True, slots=True)
class MarginResult:
    purchase_price: Decimal
    selling_price: Decimal
    applied_rate: Decimal
    #: The rate before any ceiling or dormancy adjustment, so a pricing
    #: screen can show what was wanted beside what was allowed.
    requested_rate: Decimal
    ceiling_rate: Decimal | None
    capped_by_regulation: bool
    reduced_for_dormancy: bool

    @property
    def gross_profit(self) -> Decimal:
        return (self.selling_price - self.purchase_price).quantize(DINAR)

    @property
    def margin_on_sale(self) -> Decimal:
        """The share of the selling price that is profit.

        Worth reporting whichever basis was used: it is the figure an
        accountant recognises, and the one that makes the two bases
        comparable on the same screen.
        """
        if self.selling_price == 0:
            return Decimal("0")
        return (self.gross_profit / self.selling_price).quantize(Decimal("0.0001"))


def price_from(cost: Decimal, rate: Decimal, basis: MarginBasis) -> Decimal:
    """Turn a cost and a rate into a price, the way the business means it."""
    if cost < 0:
        raise ValueError("A purchase price cannot be negative.")
    if basis is MarginBasis.SALE_MARGIN:
        if rate >= ONE:
            raise ValueError(
                "A margin on the selling price must be below 100%: at 100% the price is infinite."
            )
        return (cost / (ONE - rate)).quantize(DINAR, rounding=ROUND_HALF_UP)
    return (cost * (ONE + rate)).quantize(DINAR, rounding=ROUND_HALF_UP)


def ceiling_for(purchase_price: Decimal, policy: MarginPolicy) -> Decimal | None:
    """The regulated ceiling for this purchase price.

    Bands are tried cheapest first and the first match wins, which is what
    makes the schedule regressive: a 500 DZD line takes the 20% band, a
    5 000 DZD line falls through to the open-ended 10% band.
    """
    for band in policy.regulated_bands:
        if band.up_to is None or purchase_price <= band.up_to:
            return band.ceiling_rate
    return None


def compute(data: MarginInput, policy: MarginPolicy | None = None) -> MarginResult:
    """The selling price, and a record of how it got there.

    The result carries the requested rate alongside the applied one because
    "we wanted 28% and the law allowed 15%" is a thing the owner needs to
    see on the screen rather than discover from a margin report later.
    """
    policy = policy or MarginPolicy()
    base = policy.imported_rate if data.origin is Origin.IMPORTED else policy.local_rate

    # Handling criteria stack, then hit the commercial ceiling for local
    # lines. An imported line is already at the regulated top band, so
    # adding criteria to it would only be capped straight back.
    rate = base
    if data.criteria_met > 0 and data.origin is Origin.LOCAL:
        rate = min(
            base + policy.criterion_rate * data.criteria_met,
            policy.local_rate_max,
        )
    requested = rate

    reduced = False
    if (
        data.days_dormant is not None
        and data.days_dormant >= policy.dormant_after_days
        and policy.dormant_rate_multiplier < ONE
    ):
        # Cash out of dead stock beats a full margin nobody is paying.
        rate = (rate * policy.dormant_rate_multiplier).quantize(Decimal("0.0001"))
        reduced = True

    regulated = data.category not in policy.unregulated_categories
    ceiling = ceiling_for(data.purchase_price, policy) if regulated else None
    capped = False
    if ceiling is not None and rate > ceiling:
        rate = ceiling
        capped = True

    return MarginResult(
        purchase_price=data.purchase_price.quantize(DINAR),
        selling_price=price_from(data.purchase_price, rate, policy.basis),
        applied_rate=rate,
        requested_rate=requested,
        ceiling_rate=ceiling,
        capped_by_regulation=capped,
        reduced_for_dormancy=reduced,
    )


def compare_bases(data: MarginInput, policy: MarginPolicy | None = None) -> dict[str, Decimal]:
    """The same line priced both ways.

    For the one conversation that settles this: the accountant looks at two
    numbers against a real purchase price rather than at a definition.
    """
    policy = policy or MarginPolicy()
    return {
        basis.value: compute(
            data,
            MarginPolicy(
                basis=basis,
                imported_rate=policy.imported_rate,
                local_rate=policy.local_rate,
                local_rate_max=policy.local_rate_max,
                criterion_rate=policy.criterion_rate,
                regulated_bands=policy.regulated_bands,
                unregulated_categories=policy.unregulated_categories,
                dormant_after_days=policy.dormant_after_days,
                dormant_rate_multiplier=policy.dormant_rate_multiplier,
            ),
        ).selling_price
        for basis in MarginBasis
    }
