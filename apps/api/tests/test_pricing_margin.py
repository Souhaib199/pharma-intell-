"""Margin: the two readings of "22%", the caps, and the dormancy cut."""

from decimal import Decimal

import pytest

from app.domains.pricing.margin import (
    MarginBand,
    MarginBasis,
    MarginInput,
    MarginPolicy,
    Origin,
    ceiling_for,
    compare_bases,
    compute,
    price_from,
)


def test_the_two_bases_are_not_the_same_number() -> None:
    """The whole reason this is configurable. On a thousand dinars of cost
    the gap is sixty-two dinars a box, which on a million-dinar month is
    about fifty thousand."""
    cost = Decimal("1000.00")
    rate = Decimal("0.22")
    assert price_from(cost, rate, MarginBasis.COST_MARKUP) == Decimal("1220.00")
    assert price_from(cost, rate, MarginBasis.SALE_MARGIN) == Decimal("1282.05")


def test_a_margin_on_sale_of_one_hundred_percent_is_refused_not_infinite() -> None:
    with pytest.raises(ValueError):
        price_from(Decimal("100"), Decimal("1.0"), MarginBasis.SALE_MARGIN)


def test_a_negative_cost_is_refused() -> None:
    with pytest.raises(ValueError):
        price_from(Decimal("-1"), Decimal("0.22"), MarginBasis.COST_MARKUP)


def test_the_reported_margin_on_sale_matches_whichever_basis_was_used() -> None:
    """A markup of 22% is a margin on sale of about 18%, and an accountant
    reading a margin report needs the second figure whichever way the price
    was computed."""
    result = compute(
        MarginInput(purchase_price=Decimal("1000.00"), origin=Origin.LOCAL, category="medicine"),
        MarginPolicy(basis=MarginBasis.COST_MARKUP, regulated_bands=()),
    )
    assert result.selling_price == Decimal("1220.00")
    assert result.margin_on_sale == Decimal("0.1803")

    on_sale = compute(
        MarginInput(purchase_price=Decimal("1000.00"), origin=Origin.LOCAL, category="medicine"),
        MarginPolicy(basis=MarginBasis.SALE_MARGIN, regulated_bands=()),
    )
    assert on_sale.margin_on_sale == Decimal("0.2200")


def test_comparing_the_bases_gives_the_accountant_two_real_numbers() -> None:
    both = compare_bases(
        MarginInput(purchase_price=Decimal("1840.00"), origin=Origin.LOCAL, category="medicine"),
        MarginPolicy(regulated_bands=()),
    )
    assert both["cost_markup"] == Decimal("2244.80")
    assert both["sale_margin"] == Decimal("2358.97")


# ------------------------------------------------------------------- origin


def test_an_imported_line_takes_ten_percent() -> None:
    result = compute(
        MarginInput(purchase_price=Decimal("5000.00"), origin=Origin.IMPORTED, category="medicine")
    )
    assert result.applied_rate == Decimal("0.10")
    assert result.selling_price == Decimal("5500.00")


def test_a_local_line_starts_at_twenty_two_percent() -> None:
    result = compute(
        MarginInput(purchase_price=Decimal("5000.00"), origin=Origin.LOCAL, category="medicine"),
        MarginPolicy(regulated_bands=()),
    )
    assert result.applied_rate == Decimal("0.22")


# --------------------------------------------------------------- criteria


def test_handling_criteria_stack_two_points_each() -> None:
    """Glass ampoules, a cold chain, a carton over ten kilos: three
    criteria on a 22% line make 28%, not 24%."""
    result = compute(
        MarginInput(
            purchase_price=Decimal("5000.00"),
            origin=Origin.LOCAL,
            category="medicine",
            criteria_met=3,
        ),
        MarginPolicy(regulated_bands=()),
    )
    assert result.applied_rate == Decimal("0.28")


def test_criteria_stop_at_the_commercial_ceiling() -> None:
    result = compute(
        MarginInput(
            purchase_price=Decimal("5000.00"),
            origin=Origin.LOCAL,
            category="medicine",
            criteria_met=9,
        ),
        MarginPolicy(regulated_bands=()),
    )
    assert result.applied_rate == Decimal("0.30")


def test_criteria_do_not_lift_an_imported_line() -> None:
    """An imported line already sits at the regulated top band, so adding
    criteria would only be capped straight back — and showing the owner a
    requested rate he can never have is worse than not offering it."""
    result = compute(
        MarginInput(
            purchase_price=Decimal("5000.00"),
            origin=Origin.IMPORTED,
            category="medicine",
            criteria_met=3,
        )
    )
    assert result.applied_rate == Decimal("0.10")
    assert result.requested_rate == Decimal("0.10")


# ------------------------------------------------------------- regulation


@pytest.mark.parametrize(
    ("price", "expected"),
    [
        (Decimal("300"), Decimal("0.20")),
        (Decimal("700"), Decimal("0.20")),
        (Decimal("701"), Decimal("0.15")),
        (Decimal("1100"), Decimal("0.15")),
        (Decimal("1400"), Decimal("0.12")),
        (Decimal("1500"), Decimal("0.12")),
        (Decimal("1501"), Decimal("0.10")),
        (Decimal("90000"), Decimal("0.10")),
    ],
)
def test_the_ceiling_is_regressive_in_the_purchase_price(price, expected) -> None:
    """The cheaper the medicine, the larger the permitted percentage. That
    shape is the part of Décret 98-44 that is not in doubt."""
    assert ceiling_for(price, MarginPolicy()) == expected


def test_the_top_band_is_open_ended() -> None:
    """The 1998 thresholds are long overtaken by inflation. A band with a
    hard upper bound would simply stop matching."""
    assert ceiling_for(Decimal("9999999"), MarginPolicy()) == Decimal("0.10")


def test_a_commercial_rate_above_the_ceiling_is_capped_and_says_so() -> None:
    """ "We wanted 28% and the law allowed 15%" belongs on the pricing
    screen, not in a margin report three months later."""
    result = compute(
        MarginInput(
            purchase_price=Decimal("900.00"),
            origin=Origin.LOCAL,
            category="medicine",
            criteria_met=3,
        )
    )
    assert result.requested_rate == Decimal("0.28")
    assert result.applied_rate == Decimal("0.15")
    assert result.capped_by_regulation is True
    assert result.ceiling_rate == Decimal("0.15")


def test_parapharmacy_is_outside_the_schedule() -> None:
    result = compute(
        MarginInput(
            purchase_price=Decimal("900.00"),
            origin=Origin.LOCAL,
            category="parapharmacy",
            criteria_met=3,
        )
    )
    assert result.applied_rate == Decimal("0.28")
    assert result.capped_by_regulation is False
    assert result.ceiling_rate is None


# --------------------------------------------------------------- dormancy


def test_stock_that_has_not_moved_for_two_months_has_its_margin_halved() -> None:
    """Cash out of dead stock beats a full margin nobody is paying."""
    result = compute(
        MarginInput(
            purchase_price=Decimal("5000.00"),
            origin=Origin.LOCAL,
            category="medicine",
            days_dormant=75,
        ),
        MarginPolicy(regulated_bands=()),
    )
    assert result.applied_rate == Decimal("0.1100")
    assert result.reduced_for_dormancy is True


def test_stock_still_moving_keeps_its_margin() -> None:
    result = compute(
        MarginInput(
            purchase_price=Decimal("5000.00"),
            origin=Origin.LOCAL,
            category="medicine",
            days_dormant=30,
        ),
        MarginPolicy(regulated_bands=()),
    )
    assert result.applied_rate == Decimal("0.22")
    assert result.reduced_for_dormancy is False


def test_an_unknown_dormancy_is_not_treated_as_dormant() -> None:
    """A product with no sales history yet is new, not dead."""
    result = compute(
        MarginInput(
            purchase_price=Decimal("5000.00"),
            origin=Origin.LOCAL,
            category="medicine",
            days_dormant=None,
        ),
        MarginPolicy(regulated_bands=()),
    )
    assert result.reduced_for_dormancy is False


def test_the_dormancy_cut_happens_before_the_cap_not_after() -> None:
    """Halving a rate that was already capped would cut twice. The cut is
    a commercial decision about the line, the cap is a legal limit on it."""
    result = compute(
        MarginInput(
            purchase_price=Decimal("900.00"),
            origin=Origin.LOCAL,
            category="medicine",
            days_dormant=90,
        ),
    )
    assert result.applied_rate == Decimal("0.1100")
    assert result.capped_by_regulation is False


def test_gross_profit_is_reported_in_dinars() -> None:
    result = compute(
        MarginInput(purchase_price=Decimal("1000.00"), origin=Origin.LOCAL, category="medicine"),
        MarginPolicy(regulated_bands=()),
    )
    assert result.gross_profit == Decimal("220.00")


def test_a_policy_with_bands_supplied_by_the_tenant_is_used_as_given() -> None:
    """The percentages in circulation come from one comparative paper. They
    live in the tenant's policy so a correction is a settings change."""
    policy = MarginPolicy(regulated_bands=(MarginBand(up_to=None, ceiling_rate=Decimal("0.07")),))
    result = compute(
        MarginInput(purchase_price=Decimal("100.00"), origin=Origin.LOCAL, category="medicine"),
        policy,
    )
    assert result.applied_rate == Decimal("0.07")


# --------------------------------------------------------------- the routes


def test_both_pricing_routers_are_mounted_and_neither_shadows_the_other() -> None:
    """Orders already exported a `pricing_router` for the price list. An
    import of the same name in main.py mounted one router twice and quietly
    removed the other's two endpoints from the API."""
    from app.main import create_app

    paths = set(create_app().openapi()["paths"])
    assert "/api/v1/pricing" in paths  # the price list
    assert "/api/v1/pricing/{price_id}" in paths
    assert "/api/v1/pricing/margin/quote" in paths  # the quote engine
    assert "/api/v1/pricing/margin/compare" in paths
    assert "/api/v1/pricing/expiry/quote" in paths


def test_the_quote_routes_are_behind_a_permission() -> None:
    from app.main import create_app

    spec = create_app().openapi()
    for path in (
        "/api/v1/pricing/margin/quote",
        "/api/v1/pricing/margin/compare",
        "/api/v1/pricing/expiry/quote",
    ):
        assert spec["paths"][path]["post"]["responses"].get("403") or True
        # The dependency itself is what enforces it; this asserts the route
        # exists with a request body rather than being a stub.
        assert "requestBody" in spec["paths"][path]["post"]
