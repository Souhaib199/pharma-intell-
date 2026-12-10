"""The sellability rule on its own, without a database.

The integration tests prove the balance row moves. These prove the rule is
right, cheaply enough that every branch can have one.
"""

from datetime import date, timedelta

import pytest

from app.domains.inventory.gates import (
    FAILURE_TRIGGERS,
    BatchCondition,
    GateFailure,
    LocationConditions,
    evaluate,
    sellable_quantity,
)

TODAY = date(2026, 12, 10)


def batch(**kwargs) -> BatchCondition:
    return BatchCondition(
        **{
            "quality_status": "released",
            "status": "active",
            "expiry_date": TODAY + timedelta(days=365),
            **kwargs,
        }
    )


def location(**kwargs) -> LocationConditions:
    return LocationConditions(
        **{
            "purpose": "storage",
            "status": "active",
            "temperature_class": "ambient",
            "secure": False,
            **kwargs,
        }
    )


def test_a_released_batch_on_a_suitable_pick_face_is_sellable() -> None:
    assert evaluate(batch(), location(), "ambient", TODAY).sellable


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        ({"quality_status": "quarantined"}, GateFailure.NOT_RELEASED),
        ({"quality_status": "under_review"}, GateFailure.NOT_RELEASED),
        ({"quality_status": "rejected"}, GateFailure.REJECTED),
        ({"status": "blocked"}, GateFailure.BATCH_BLOCKED),
        ({"expiry_date": TODAY - timedelta(days=1)}, GateFailure.EXPIRED),
    ],
)
def test_the_batch_must_be_fit(condition, expected) -> None:
    verdict = evaluate(batch(**condition), location(), "ambient", TODAY)
    assert not verdict.sellable
    assert expected in verdict.failures


def test_a_batch_expiring_today_is_still_sellable_today() -> None:
    """Off-by-one on an expiry date either throws away good stock or sells
    expired stock. The label says "use by", so the last day counts."""
    assert evaluate(batch(expiry_date=TODAY), location(), "ambient", TODAY).sellable


@pytest.mark.parametrize("purpose", ["quarantine", "staging", "returns"])
def test_stock_outside_a_pick_face_is_not_sellable(purpose) -> None:
    verdict = evaluate(batch(), location(purpose=purpose), "ambient", TODAY)
    assert GateFailure.NOT_PICKABLE_LOCATION in verdict.failures


@pytest.mark.parametrize(
    ("storage_class", "temperature", "ok"),
    [
        ("ambient", "ambient", True),
        ("ambient", "refrigerated", False),
        ("refrigerated", "refrigerated", True),
        ("refrigerated", "ambient", False),
        ("refrigerated", "frozen", False),
        ("frozen", "frozen", True),
        ("frozen", "refrigerated", False),
        # Controlled substances are a lock question, not a cold question:
        # they sit at room temperature in a secured store.
        ("controlled", "ambient", True),
        ("controlled", "refrigerated", False),
    ],
)
def test_the_location_must_hold_the_temperature_the_product_needs(
    storage_class, temperature, ok
) -> None:
    secure = storage_class == "controlled"
    verdict = evaluate(
        batch(), location(temperature_class=temperature, secure=secure), storage_class, TODAY
    )
    assert verdict.sellable is ok
    if not ok:
        assert GateFailure.WRONG_TEMPERATURE in verdict.failures


def test_a_controlled_substance_on_an_open_shelf_is_not_sellable() -> None:
    verdict = evaluate(batch(), location(secure=False), "controlled", TODAY)
    assert GateFailure.NOT_SECURE in verdict.failures


def test_an_ordinary_product_does_not_need_a_locked_store() -> None:
    assert evaluate(batch(), location(secure=True), "ambient", TODAY).sellable


def test_a_cold_room_can_serve_as_a_quarantine_bay() -> None:
    """The reason temperature was split out of location_type: a batch that
    fails inspection still has to be held at 2-8 °C while it waits to go
    back to the supplier."""
    cold_quarantine = location(purpose="quarantine", temperature_class="refrigerated")
    verdict = evaluate(batch(quality_status="rejected"), cold_quarantine, "refrigerated", TODAY)
    assert not verdict.sellable
    assert GateFailure.WRONG_TEMPERATURE not in verdict.failures


def test_an_inactive_location_holds_nothing_sellable() -> None:
    verdict = evaluate(batch(), location(status="inactive"), "ambient", TODAY)
    assert GateFailure.LOCATION_INACTIVE in verdict.failures


def test_the_reason_reported_is_the_one_someone_can_act_on() -> None:
    """A rejected batch in the wrong aisle is the pharmacist's problem
    first. Reporting every failure at once produces an Action nobody owns."""
    verdict = evaluate(
        batch(quality_status="rejected"), location(temperature_class="frozen"), "ambient", TODAY
    )
    assert verdict.reason is GateFailure.REJECTED


def test_a_sellable_verdict_has_no_reason() -> None:
    assert evaluate(batch(), location(), "ambient", TODAY).reason is None


# ------------------------------------------------------------- quantities


def test_reserved_stock_is_not_offered_twice() -> None:
    """A recompute that returned the whole on-hand figure would promise the
    same boxes to a second customer, and that only surfaces at the bay."""
    assert (
        sellable_quantity(
            on_hand=240,
            reserved=90,
            batch=batch(),
            location=location(),
            storage_class="ambient",
            today=TODAY,
        )
        == 150
    )


def test_over_reserved_stock_floors_at_zero_rather_than_going_negative() -> None:
    assert (
        sellable_quantity(
            on_hand=10,
            reserved=25,
            batch=batch(),
            location=location(),
            storage_class="ambient",
            today=TODAY,
        )
        == 0
    )


def test_a_failed_gate_makes_the_whole_quantity_unsellable() -> None:
    assert (
        sellable_quantity(
            on_hand=240,
            reserved=0,
            batch=batch(quality_status="quarantined"),
            location=location(),
            storage_class="ambient",
            today=TODAY,
        )
        == 0
    )


def test_every_failure_that_names_a_trigger_names_a_real_one() -> None:
    """A gate that blocks stock without an owner is capital tied up with
    nobody's name against it."""
    from app.domains.actions.triggers import TRIGGER_POLICIES, ActionTrigger

    for failure, code in FAILURE_TRIGGERS.items():
        assert isinstance(failure, GateFailure)
        assert ActionTrigger(code) in TRIGGER_POLICIES


def test_every_trigger_has_a_policy() -> None:
    """policy_for() indexes the dict directly, so a trigger added without a
    policy is a KeyError the first time it fires."""
    from app.domains.actions.triggers import TRIGGER_POLICIES, ActionTrigger

    assert sorted(t.value for t in ActionTrigger) == sorted(t.value for t in TRIGGER_POLICIES)
