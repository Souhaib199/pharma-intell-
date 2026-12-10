"""Discounting stock that is running out of shelf life.

The policy is fifteen percent per fortnight. On its own that is a ladder
that walks straight past cost: six fortnights into a ninety-day window it
is ninety percent off, and on a twenty-two percent margin the house is
paying pharmacies to take the stock.

So the ladder has a floor. The discount deepens a step every fortnight the
batch spends inside the window, and stops at whichever comes first: the
configured maximum, or the point where the price would fall through cost
plus the margin the business is willing to keep. Going below that is a
write-off decision, which belongs to the owner and not to a loop running
at three in the morning — so it is possible, and it has to be asked for.

What this is protecting against is the ordinary way distributors lose
money on expiry: nobody discounts at sixty days because there is still
time, nobody discounts at thirty because it feels like a loss, and at
expiry the whole lot is destroyed at a hundred percent loss. A ladder that
starts early and is applied automatically trades a known small loss for an
unknown total one.
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

DINAR = Decimal("0.01")
ONE = Decimal("1")
FORTNIGHT = 14


@dataclass(frozen=True, slots=True)
class ExpiryPolicy:
    #: Discounting starts this many days before expiry. Ninety days is the
    #: usual point at which a pharmacy will still take short-dated stock,
    #: because they can still sell it.
    window_days: int = 90
    #: One step per fortnight inside the window.
    step_days: int = FORTNIGHT
    step_rate: Decimal = Decimal("0.15")
    #: The deepest discount the ladder will reach on its own.
    max_rate: Decimal = Decimal("0.60")
    #: The margin the business keeps even on clearance. The floor is cost
    #: plus this, so a discount can eat the margin but not the capital.
    floor_margin_rate: Decimal = Decimal("0.02")
    #: Below the floor is a write-off, and the owner decides those.
    allow_below_floor: bool = False
    #: Stock already expired is never offered at any price.
    block_expired: bool = True


@dataclass(frozen=True, slots=True)
class ExpiryQuote:
    list_price: Decimal
    purchase_price: Decimal
    expiry_date: date
    days_remaining: int
    #: Complete fortnights spent inside the discount window.
    steps: int
    #: The ladder's own figure, before the floor is applied.
    ladder_rate: Decimal
    #: What is actually offered.
    discount_rate: Decimal
    price: Decimal
    floored: bool
    expired: bool
    sellable: bool

    @property
    def saving(self) -> Decimal:
        return (self.list_price - self.price).quantize(DINAR)

    @property
    def margin_kept(self) -> Decimal:
        return (self.price - self.purchase_price).quantize(DINAR)


def days_until(expiry: date, today: date) -> int:
    return (expiry - today).days


def steps_taken(days_remaining: int, policy: ExpiryPolicy) -> int:
    """Complete fortnights spent inside the window.

    Counted from the window's start rather than from expiry so the first
    step lands a fortnight *after* the stock becomes short-dated, not the
    moment it crosses the line. Discounting on day one of a ninety-day
    window gives away margin on stock that would have sold anyway.
    """
    if days_remaining >= policy.window_days:
        return 0
    inside = policy.window_days - max(days_remaining, 0)
    return inside // policy.step_days


def floor_price(purchase_price: Decimal, policy: ExpiryPolicy) -> Decimal:
    return (purchase_price * (ONE + policy.floor_margin_rate)).quantize(
        DINAR, rounding=ROUND_HALF_UP
    )


def quote(
    *,
    list_price: Decimal,
    purchase_price: Decimal,
    expiry_date: date,
    today: date,
    policy: ExpiryPolicy | None = None,
) -> ExpiryQuote:
    """What this batch should be offered at today."""
    policy = policy or ExpiryPolicy()
    remaining = days_until(expiry_date, today)
    expired = remaining < 0
    steps = steps_taken(remaining, policy)
    ladder = min(policy.step_rate * steps, policy.max_rate)

    floor = floor_price(purchase_price, policy)
    candidate = (list_price * (ONE - ladder)).quantize(DINAR, rounding=ROUND_HALF_UP)

    floored = False
    if candidate < floor and not policy.allow_below_floor:
        candidate = min(floor, list_price)
        floored = True

    # Report the discount actually achieved, not the one the ladder asked
    # for: a screen that says "45% off" beside a price that is 31% off is
    # the kind of thing a pharmacy notices and a sales rep cannot explain.
    achieved = (
        Decimal("0")
        if list_price <= 0
        else ((list_price - candidate) / list_price).quantize(
            Decimal("0.0001"), rounding=ROUND_DOWN
        )
    )

    return ExpiryQuote(
        list_price=list_price.quantize(DINAR),
        purchase_price=purchase_price.quantize(DINAR),
        expiry_date=expiry_date,
        days_remaining=remaining,
        steps=steps,
        ladder_rate=ladder,
        discount_rate=max(achieved, Decimal("0")),
        price=candidate,
        floored=floored,
        expired=expired,
        sellable=not (expired and policy.block_expired),
    )


def ladder_preview(
    *,
    list_price: Decimal,
    purchase_price: Decimal,
    expiry_date: date,
    today: date,
    policy: ExpiryPolicy | None = None,
) -> list[ExpiryQuote]:
    """The whole ladder, fortnight by fortnight, from today to expiry.

    What the owner actually needs in order to approve a policy: the price
    on each date, where it stops falling, and how much margin is left at
    each rung. A single percentage in a settings field tells him nothing.
    """
    policy = policy or ExpiryPolicy()
    quotes: list[ExpiryQuote] = []
    remaining = days_until(expiry_date, today)
    day = max(min(remaining, policy.window_days), 0)
    while True:
        quotes.append(
            quote(
                list_price=list_price,
                purchase_price=purchase_price,
                expiry_date=expiry_date,
                today=expiry_date.fromordinal(expiry_date.toordinal() - day),
                policy=policy,
            )
        )
        if day == 0:
            return quotes
        day = max(day - policy.step_days, 0)
