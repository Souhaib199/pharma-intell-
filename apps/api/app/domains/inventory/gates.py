"""The three gates a batch passes before anyone can sell it.

One rule, in one place. Before this module the rule lived in a conditional
expression inside `receive_stock` and nowhere else, so releasing a batch
changed its status, announced that the lot was sellable, and left two
hundred and forty boxes at zero available with nothing on any screen
explaining why.

The gates, and what each one is actually protecting:

  1. Received   Stock nobody booked in cannot be traced back to a supplier.
                A recall then has no starting point, which is the one thing
                the récépissé de distribution is supposed to guarantee.

  2. Released   Selling before the pharmacien directeur technique signs is
                the offence that costs the licence. Not a paperwork slip.

  3. Put away   Insulin in a dry aisle is still insulin on the system's
                books. It will be picked, loaded and delivered unless
                something says otherwise, and the only thing that can say
                otherwise is this.

`gated_availability` is the whole of the rule, and every caller that moves
stock asks it rather than deciding for itself.
"""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class TemperatureClass(StrEnum):
    AMBIENT = "ambient"
    REFRIGERATED = "refrigerated"
    FROZEN = "frozen"


#: Purposes a location can serve. Separate from what it can *do*: a cold
#: room may be a quarantine bay, because a batch that fails inspection
#: still has to be held at 2-8 °C while it waits to go back to the
#: supplier. The old model put `cold_room` in this list, which made a cold
#: quarantine inexpressible.
PICKABLE_PURPOSES = frozenset({"storage", "cold_room"})

#: Product storage classes, and the temperature a location must hold.
#: `controlled` is about the lock, not the thermometer: psychotropes and
#: stupéfiants are stored at room temperature in a secured store.
REQUIRED_TEMPERATURE = {
    "ambient": TemperatureClass.AMBIENT,
    "refrigerated": TemperatureClass.REFRIGERATED,
    "frozen": TemperatureClass.FROZEN,
    "controlled": TemperatureClass.AMBIENT,
}

SECURE_STORAGE_CLASSES = frozenset({"controlled"})


class GateFailure(StrEnum):
    """Why a quantity is not sellable. These map one-to-one onto Action
    triggers, so a blocked quantity always names the thing to go and fix."""

    BATCH_BLOCKED = "batch_blocked"
    NOT_RELEASED = "not_released"
    REJECTED = "rejected"
    EXPIRED = "expired"
    NOT_PICKABLE_LOCATION = "not_pickable_location"
    WRONG_TEMPERATURE = "wrong_temperature"
    NOT_SECURE = "not_secure"
    LOCATION_INACTIVE = "location_inactive"


@dataclass(frozen=True, slots=True)
class LocationConditions:
    """What a location can offer. Taken from the row rather than passed
    around as a bag of booleans, so a new condition is added in one place."""

    purpose: str
    status: str
    temperature_class: str
    secure: bool


@dataclass(frozen=True, slots=True)
class BatchCondition:
    quality_status: str
    status: str
    expiry_date: date


@dataclass(frozen=True, slots=True)
class GateVerdict:
    sellable: bool
    failures: tuple[GateFailure, ...]

    @property
    def reason(self) -> GateFailure | None:
        """The failure worth telling someone about.

        Ordered by who has to act: a rejected batch is the pharmacist's,
        a misplaced one is the warehouse's. Reporting all of them at once
        produces an Action nobody owns.
        """
        return self.failures[0] if self.failures else None


def location_failures(
    location: LocationConditions,
    storage_class: str,
) -> tuple[GateFailure, ...]:
    """Gate three alone: is this a place these goods may be sold from?

    Separated from the batch's own fitness because put-away asks a narrower
    question. Where a carton may stand has nothing to do with whether the
    pharmacist has signed for it yet — stock is routinely put away before
    release, and judging a destination by the lot's quality status would
    reject every shelf in the depot for a lot still under review.
    """
    failures: list[GateFailure] = []

    if location.status != "active":
        failures.append(GateFailure.LOCATION_INACTIVE)
    if location.purpose not in PICKABLE_PURPOSES:
        failures.append(GateFailure.NOT_PICKABLE_LOCATION)

    required = REQUIRED_TEMPERATURE.get(storage_class, TemperatureClass.AMBIENT)
    if location.temperature_class != required.value:
        failures.append(GateFailure.WRONG_TEMPERATURE)
    if storage_class in SECURE_STORAGE_CLASSES and not location.secure:
        failures.append(GateFailure.NOT_SECURE)

    return tuple(failures)


def evaluate(
    batch: BatchCondition,
    location: LocationConditions,
    storage_class: str,
    today: date,
) -> GateVerdict:
    """Decide whether stock of this batch, in this location, may be sold."""
    failures: list[GateFailure] = []

    # Gate 2, and the batch's own fitness. Ordered worst-first: a rejected
    # batch is a different conversation from one merely awaiting review.
    if batch.quality_status == "rejected":
        failures.append(GateFailure.REJECTED)
    elif batch.quality_status != "released":
        failures.append(GateFailure.NOT_RELEASED)
    if batch.status == "blocked":
        failures.append(GateFailure.BATCH_BLOCKED)
    if batch.expiry_date < today:
        failures.append(GateFailure.EXPIRED)

    # Gate 3, shared with put-away so the two cannot drift apart.
    failures.extend(location_failures(location, storage_class))

    return GateVerdict(sellable=not failures, failures=tuple(failures))


def gated_availability(
    *,
    on_hand: int,
    current_available: int,
    batch: BatchCondition,
    location: LocationConditions,
    storage_class: str,
    today: date,
    releasing: bool = False,
) -> int:
    """What `available_quantity` should be after a gate is re-evaluated.

    This clamps down and, on an explicit release, opens up. It deliberately
    does not recompute availability from `on_hand`, because availability is
    not a function of it:

      * Picking decrements `quantity` *and* `available_quantity` together,
        so a row mid-dispatch legitimately has available below on-hand.
        Recomputing from on-hand would resurrect stock already on a van.

      * Supplier QC accepts part of a receipt by incrementing
        `available_quantity` directly. Recomputing would release the part
        that was never accepted.

      * Reservations are *not* subtracted here. `allocate_order` subtracts
        active reservations from this column when it looks for stock, so
        taking them off again would hand out the same boxes twice —
        two hundred and forty on hand with ninety reserved would read as a
        hundred and fifty once and sixty the next time something touched
        the row.

    `releasing` is the one case where availability may rise: a batch coming
    out of quarantine has never been picked, because it was never sellable.
    Even then a partial acceptance already recorded on the row wins, which
    is why the rise only applies when the row sits at zero.
    """
    if not evaluate(batch, location, storage_class, today).sellable:
        return 0
    if releasing and current_available == 0:
        return max(on_hand, 0)
    return max(min(current_available, on_hand), 0)


#: Which Action a failed gate should raise. Keeping this mapping beside the
#: rule means a new gate cannot be added without deciding who gets told.
FAILURE_TRIGGERS = {
    GateFailure.WRONG_TEMPERATURE: "quality.storage_condition_mismatch",
    GateFailure.NOT_SECURE: "quality.storage_condition_mismatch",
    GateFailure.NOT_PICKABLE_LOCATION: "inventory.putaway_incomplete",
    GateFailure.EXPIRED: "inventory.expired_stock_on_hand",
}


def rejected_on_sale_shelf(verdict: GateVerdict, location_purpose: str) -> bool:
    """A lot the pharmacist refused, still standing where orders are picked.

    The gate already keeps it off sale. What it cannot stop is a person
    picking by hand from a shelf that looks like every other shelf.

    Only rejection counts. A lot awaiting release on a pick face is normal
    here: `location_failures` above says so, and put-away offers storage
    shelves to unreleased lots. Raising on those would raise on every
    delivery the depot receives. Whether that practice should change is the
    pharmacist's decision, not this function's.
    """
    return GateFailure.REJECTED in verdict.failures and location_purpose in PICKABLE_PURPOSES
