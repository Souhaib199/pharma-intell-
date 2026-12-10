"""The invoice total written out in French words.

Décret exécutif 05-468 requires the total to appear twice on an Algerian
invoice: in figures and in letters. The letters are not decoration. They
are what makes the figure hard to alter after the fact, which is why the
sentence names the centimes even when there are none.

French, not Arabic, because that is the language Algerian commercial
invoices between companies are written in, and because Arabic numerals in
words carry gender agreement that deserves a native reading before it goes
on a tax document. Adding Arabic later is a table and a function; printing
Arabic that reads wrong to an accountant is worse than printing French.

The spelling follows the traditional convention rather than the 1990
reform: "vingt et un", not "vingt-et-un". Algerian commercial paperwork
uses the traditional forms.
"""

from decimal import ROUND_HALF_UP, Decimal

# 0-19 are irregular enough to be worth a table.
_SMALL = (
    "zéro",
    "un",
    "deux",
    "trois",
    "quatre",
    "cinq",
    "six",
    "sept",
    "huit",
    "neuf",
    "dix",
    "onze",
    "douze",
    "treize",
    "quatorze",
    "quinze",
    "seize",
    "dix-sept",
    "dix-huit",
    "dix-neuf",
)
_TENS = {2: "vingt", 3: "trente", 4: "quarante", 5: "cinquante", 6: "soixante"}

_CENTIMES = Decimal("0.01")
_MAX = Decimal("999999999999.99")


def french_words(value: Decimal) -> str:
    """Write a dinar amount as a French sentence fragment.

    >>> french_words(Decimal("744.00"))
    'sept cent quarante-quatre dinars algériens et zéro centime'
    """
    if value < 0:
        raise ValueError("An invoice total is never negative.")
    if value > _MAX:
        raise ValueError("The amount is larger than this system writes out.")
    quantized = value.quantize(_CENTIMES, rounding=ROUND_HALF_UP)
    dinars = int(quantized)
    centimes = int((quantized - dinars) * 100)
    return (
        f"{_integer_words(dinars)} {_plural(dinars, 'dinar')} "
        f"{_algerian(dinars)} et {_integer_words(centimes)} {_plural(centimes, 'centime')}"
    )


def _algerian(count: int) -> str:
    # "un dinar algérien", "deux dinars algériens".
    return "algérien" if count <= 1 else "algériens"


def _plural(count: int, noun: str) -> str:
    # French keeps the singular after zéro: "zéro centime", not "zéro
    # centimes". The scale nouns use the same rule, and a zero group is
    # never written out, so they never reach this with 0.
    return noun if count <= 1 else f"{noun}s"


def _integer_words(value: int) -> str:
    if value == 0:
        return _SMALL[0]
    groups = (
        (value // 1_000_000_000, "milliard", False),
        (value // 1_000_000 % 1_000, "million", False),
        (value // 1_000 % 1_000, "mille", True),
        (value % 1_000, "", False),
    )
    spoken: list[str] = []
    for count, scale, before_numeral in groups:
        if count == 0:
            continue
        if scale == "":
            spoken.append(_under_thousand(count, before_numeral))
        elif scale == "mille":
            # "mille", never "un mille", and never "milles".
            head = "" if count == 1 else f"{_under_thousand(count, before_numeral)} "
            spoken.append(f"{head}mille")
        else:
            # million and milliard are nouns: they take "un" and an "s".
            spoken.append(f"{_under_thousand(count, before_numeral)} {_plural(count, scale)}")
    return " ".join(spoken)


def _under_thousand(value: int, before_numeral: bool) -> str:
    """Write 1-999. `before_numeral` suppresses the plural s on cent and vingt.

    "deux cent mille" loses the s because mille is a numeral; "deux cents
    millions" keeps it because million is a noun.
    """
    hundreds, rest = divmod(value, 100)
    parts: list[str] = []
    if hundreds:
        plural = hundreds > 1 and rest == 0 and not before_numeral
        head = "" if hundreds == 1 else f"{_SMALL[hundreds]} "
        parts.append(f"{head}cent{'s' if plural else ''}")
    if rest:
        parts.append(_under_hundred(rest, before_numeral))
    return " ".join(parts)


def _under_hundred(value: int, before_numeral: bool) -> str:
    if value < 20:
        return _SMALL[value]
    if value < 70:
        tens, unit = divmod(value, 10)
        if unit == 0:
            return _TENS[tens]
        if unit == 1:
            return f"{_TENS[tens]} et un"
        return f"{_TENS[tens]}-{_SMALL[unit]}"
    if value < 80:
        # 70-79 count onward from soixante: soixante-dix, soixante et onze.
        remainder = value - 60
        if remainder == 11:
            return "soixante et onze"
        return f"soixante-{_SMALL[remainder]}"
    # 80-99 count onward from quatre-vingt, and take no "et": quatre-vingt-un.
    remainder = value - 80
    if remainder == 0:
        return "quatre-vingts" if not before_numeral else "quatre-vingt"
    return f"quatre-vingt-{_SMALL[remainder]}"
