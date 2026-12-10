"""The French spelling rules the invoice total has to obey.

Every case here is a rule a reader would notice if it were wrong: the "et"
in vingt et un but not in quatre-vingt-un, the s on quatre-vingts that
disappears before mille, mille that is never "un mille", and the singular
after zéro.
"""

from decimal import Decimal

import pytest

from app.domains.receivables.amount_words import french_words


def words(amount: str) -> str:
    return french_words(Decimal(amount))


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        ("0.00", "zéro dinar algérien et zéro centime"),
        ("1.00", "un dinar algérien et zéro centime"),
        ("1.01", "un dinar algérien et un centime"),
        ("2.00", "deux dinars algériens et zéro centime"),
        ("744.00", "sept cent quarante-quatre dinars algériens et zéro centime"),
        ("744.50", "sept cent quarante-quatre dinars algériens et cinquante centimes"),
    ],
)
def test_the_noun_agrees_with_the_number(amount: str, expected: str) -> None:
    assert words(amount) == expected


@pytest.mark.parametrize(
    ("number", "expected"),
    [
        (16, "seize"),
        (17, "dix-sept"),
        (20, "vingt"),
        (21, "vingt et un"),
        (22, "vingt-deux"),
        (31, "trente et un"),
        (60, "soixante"),
        (61, "soixante et un"),
        (70, "soixante-dix"),
        (71, "soixante et onze"),
        (72, "soixante-douze"),
        (79, "soixante-dix-neuf"),
        (80, "quatre-vingts"),
        (81, "quatre-vingt-un"),
        (82, "quatre-vingt-deux"),
        (90, "quatre-vingt-dix"),
        (91, "quatre-vingt-onze"),
        (99, "quatre-vingt-dix-neuf"),
    ],
)
def test_the_seventies_and_eighties(number: int, expected: str) -> None:
    assert words(f"{number}.00").startswith(f"{expected} dinar")


@pytest.mark.parametrize(
    ("number", "expected"),
    [
        (100, "cent"),
        (101, "cent un"),
        (180, "cent quatre-vingts"),
        (200, "deux cents"),
        (201, "deux cent un"),
        (999, "neuf cent quatre-vingt-dix-neuf"),
    ],
)
def test_cent_takes_an_s_only_when_multiplied_and_final(number: int, expected: str) -> None:
    assert words(f"{number}.00").startswith(f"{expected} dinar")


@pytest.mark.parametrize(
    ("number", "expected"),
    [
        (1_000, "mille"),
        (1_001, "mille un"),
        (1_100, "mille cent"),
        (2_000, "deux mille"),
        (80_000, "quatre-vingt mille"),
        (200_000, "deux cent mille"),
        (999_999, "neuf cent quatre-vingt-dix-neuf mille neuf cent quatre-vingt-dix-neuf"),
    ],
)
def test_mille_is_invariable_and_never_takes_un(number: int, expected: str) -> None:
    assert words(f"{number}.00").startswith(f"{expected} dinar")


@pytest.mark.parametrize(
    ("number", "expected"),
    [
        (1_000_000, "un million"),
        (2_000_000, "deux millions"),
        # million is a noun, so cent and vingt keep their s before it.
        (200_000_000, "deux cents millions"),
        (80_000_000, "quatre-vingts millions"),
        (1_000_000_000, "un milliard"),
        (2_000_000_000, "deux milliards"),
        (1_234_567, "un million deux cent trente-quatre mille cinq cent soixante-sept"),
    ],
)
def test_million_and_milliard_are_nouns(number: int, expected: str) -> None:
    assert words(f"{number}.00").startswith(f"{expected} dinar")


def test_a_realistic_depot_invoice() -> None:
    assert words("1875420.75") == (
        "un million huit cent soixante-quinze mille quatre cent vingt "
        "dinars algériens et soixante-quinze centimes"
    )


def test_centimes_are_rounded_not_truncated() -> None:
    assert words("10.005").endswith("et un centime")


def test_a_negative_total_is_refused() -> None:
    # A credit note is its own document with its own number; it is not an
    # invoice with a minus sign.
    with pytest.raises(ValueError):
        words("-1.00")


def test_an_amount_beyond_the_table_is_refused_rather_than_mangled() -> None:
    with pytest.raises(ValueError):
        words("1000000000000.00")
