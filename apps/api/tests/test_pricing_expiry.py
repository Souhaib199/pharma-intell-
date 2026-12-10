"""The near-expiry ladder, and the floor that stops it walking past cost."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.domains.pricing.expiry import (
    ExpiryPolicy,
    floor_price,
    ladder_preview,
    quote,
    steps_taken,
)

TODAY = date(2026, 12, 10)
LIST = Decimal("1000.00")
COST = Decimal("800.00")


def at(days: int) -> date:
    return TODAY + timedelta(days=days)


def ask(days: int, **kwargs):
    return quote(
        list_price=kwargs.pop("list_price", LIST),
        purchase_price=kwargs.pop("purchase_price", COST),
        expiry_date=at(days),
        today=TODAY,
        policy=kwargs.pop("policy", None),
    )


# ------------------------------------------------------------------ ladder


def test_stock_outside_the_window_is_not_discounted() -> None:
    """Discounting on day one of a ninety-day window gives away margin on
    stock that would have sold anyway."""
    assert ask(120).discount_rate == Decimal("0")
    assert ask(91).price == LIST


def test_the_first_step_lands_a_fortnight_into_the_window_not_at_its_edge() -> None:
    assert steps_taken(90, ExpiryPolicy()) == 0
    assert steps_taken(89, ExpiryPolicy()) == 0
    assert steps_taken(76, ExpiryPolicy()) == 1
    assert steps_taken(62, ExpiryPolicy()) == 2


def test_the_discount_deepens_one_step_every_fortnight() -> None:
    policy = ExpiryPolicy(floor_margin_rate=Decimal("0"), max_rate=Decimal("1"))
    assert ask(76, policy=policy).ladder_rate == Decimal("0.15")
    assert ask(62, policy=policy).ladder_rate == Decimal("0.30")
    assert ask(48, policy=policy).ladder_rate == Decimal("0.45")


def test_the_ladder_stops_at_its_configured_maximum() -> None:
    policy = ExpiryPolicy(floor_margin_rate=Decimal("0"), max_rate=Decimal("0.60"))
    assert ask(5, policy=policy).ladder_rate == Decimal("0.60")


# ------------------------------------------------------------------- floor


def test_the_ladder_will_not_walk_past_cost() -> None:
    """Fifteen percent a fortnight for six fortnights is ninety percent
    off. On a twenty-two percent margin the house would be paying
    pharmacies to take the stock."""
    result = ask(5)
    assert result.ladder_rate == Decimal("0.60")
    assert result.floored is True
    assert result.price == Decimal("816.00")  # cost + the 2% kept margin
    assert result.margin_kept == Decimal("16.00")


def test_the_reported_discount_is_the_one_achieved_not_the_one_asked_for() -> None:
    """A screen saying "60% off" beside a price that is 18% off is the kind
    of thing a pharmacy notices and a rep cannot explain."""
    result = ask(5)
    assert result.ladder_rate == Decimal("0.60")
    assert result.discount_rate == Decimal("0.1840")


def test_the_floor_moves_with_the_margin_the_business_wants_to_keep() -> None:
    assert floor_price(Decimal("800.00"), ExpiryPolicy()) == Decimal("816.00")
    assert floor_price(
        Decimal("800.00"), ExpiryPolicy(floor_margin_rate=Decimal("0.10"))
    ) == Decimal("880.00")


def test_going_below_the_floor_is_possible_but_has_to_be_asked_for() -> None:
    """A write-off is the owner's decision, not a loop's at three in the
    morning."""
    result = ask(5, policy=ExpiryPolicy(allow_below_floor=True))
    assert result.floored is False
    assert result.price == Decimal("400.00")
    assert result.margin_kept == Decimal("-400.00")


def test_a_floor_above_the_list_price_never_raises_it() -> None:
    """Stock bought dear and listed cheap: clearance must not become a
    price increase."""
    result = ask(5, list_price=Decimal("500.00"), purchase_price=Decimal("800.00"))
    assert result.price == Decimal("500.00")
    assert result.discount_rate == Decimal("0")


# ----------------------------------------------------------------- expired


def test_expired_stock_is_not_offered_at_any_price() -> None:
    result = ask(-1)
    assert result.expired is True
    assert result.sellable is False


def test_stock_expiring_today_is_still_sellable_today() -> None:
    result = ask(0)
    assert result.expired is False
    assert result.sellable is True


# ----------------------------------------------------------------- preview


def test_the_preview_walks_the_whole_ladder_to_expiry() -> None:
    """What the owner needs to approve a policy: the price at each rung and
    the margin left, not a single percentage in a settings field."""
    rungs = ladder_preview(list_price=LIST, purchase_price=COST, expiry_date=at(90), today=TODAY)
    assert [r.days_remaining for r in rungs] == [90, 76, 62, 48, 34, 20, 6, 0]
    assert rungs[0].price == LIST
    assert all(r.margin_kept >= Decimal("16.00") for r in rungs)
    # It flattens once the floor bites rather than carrying on down.
    assert rungs[-1].price == rungs[-2].price


def test_the_preview_starts_from_today_for_stock_already_inside_the_window() -> None:
    rungs = ladder_preview(list_price=LIST, purchase_price=COST, expiry_date=at(40), today=TODAY)
    assert rungs[0].days_remaining == 40
    assert rungs[-1].days_remaining == 0


@pytest.mark.parametrize("days", [90, 76, 62, 48, 34, 20, 6, 0])
def test_no_rung_of_the_default_ladder_ever_loses_money(days) -> None:
    assert ask(days).margin_kept >= Decimal("0")
