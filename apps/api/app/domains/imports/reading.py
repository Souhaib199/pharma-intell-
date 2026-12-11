"""Reading a spreadsheet export into rows, and the cell formats accepted.

Files come from Excel and from old pharmacy systems, so the reader accepts
what those produce: a semicolon, comma or tab between columns, dates as
2026-03-31 or 31/03/2026, and amounts with a comma or a point for the
decimals. It refuses what it would have to guess at: a file that is not
UTF-8 (a misread accent in a product name is worse than an error), a column
it does not know (a misspelt header would otherwise be dropped in silence),
and an amount with both a comma and a point in it.
"""

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 20_000

_DELIMITERS = (";", ",", "\t")
_SPACES = re.compile(r"[\s  ]+")


class CellError(ValueError):
    """A cell that cannot be read as what its column holds."""


@dataclass(slots=True)
class ReadFile:
    columns: list[str] = field(default_factory=list)
    #: (line number in the file, {column: cell text}, more cells than columns)
    rows: list[tuple[int, dict[str, str], bool]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _column(name: str) -> str:
    return _SPACES.sub("_", name.strip().lower())


def read_file(content: bytes, *, required: tuple[str, ...], optional: tuple[str, ...]) -> ReadFile:
    result = ReadFile()
    if len(content) > MAX_BYTES:
        result.errors.append(f"The file is larger than {MAX_BYTES // (1024 * 1024)} MB.")
        return result
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        result.errors.append(
            "The file is not UTF-8 text. In Excel, use Save As and pick 'CSV UTF-8'."
        )
        return result
    lines = text.splitlines()
    header_line = next((line for line in lines if line.strip()), "")
    if not header_line:
        result.errors.append("The file is empty.")
        return result
    delimiter = max(_DELIMITERS, key=header_line.count)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    header: list[str] | None = None
    for line_number, cells in enumerate(reader, start=1):
        if not any(cell.strip() for cell in cells):
            continue
        if header is None:
            header = [_column(cell) for cell in cells]
            known = set(required) | set(optional)
            unknown = [name for name in header if name and name not in known]
            missing = [name for name in required if name not in header]
            duplicated = sorted({name for name in header if name and header.count(name) > 1})
            if unknown:
                result.errors.append(f"Unknown columns: {', '.join(unknown)}.")
            if missing:
                result.errors.append(f"Missing columns: {', '.join(missing)}.")
            if duplicated:
                result.errors.append(f"Columns given twice: {', '.join(duplicated)}.")
            if result.errors:
                return result
            result.columns = header
            continue
        if len(result.rows) >= MAX_ROWS:
            result.errors.append(f"The file has more than {MAX_ROWS} rows; split it.")
            return result
        overflow = any(cell.strip() for cell in cells[len(header) :])
        values = {
            name: (cells[index] if index < len(cells) else "")
            for index, name in enumerate(header)
            if name
        }
        result.rows.append((line_number, values, overflow))
    if header is not None and not result.rows:
        result.errors.append("The file has a header but no rows.")
    return result


def text(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def parse_date(value: str) -> date:
    value = value.strip()
    for pattern in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, pattern).date()
        except ValueError:
            continue
    raise CellError("Not a date. Use 2026-03-31 or 31/03/2026.")


def parse_quantity(value: str) -> int:
    cleaned = _SPACES.sub("", value)
    if not cleaned.isdigit():
        raise CellError("Not a whole number of units.")
    quantity = int(cleaned)
    if quantity <= 0:
        raise CellError("Must be more than zero.")
    if quantity > 1_000_000_000:
        raise CellError("Too large.")
    return quantity


def parse_amount(value: str) -> Decimal:
    cleaned = _SPACES.sub("", value)
    if "," in cleaned and "." in cleaned:
        raise CellError(
            "Has both a comma and a point; write the amount with one decimal mark and no "
            "thousands separator."
        )
    cleaned = cleaned.replace(",", ".")
    if not re.fullmatch(r"\d+(\.\d{1,2})?", cleaned):
        raise CellError("Not an amount with at most two decimals.")
    try:
        amount = Decimal(cleaned)
    except InvalidOperation as exc:  # pragma: no cover - the pattern above rules it out
        raise CellError("Not an amount.") from exc
    if amount <= 0:
        raise CellError("Must be more than zero.")
    if amount >= Decimal("10000000000000000"):
        raise CellError("Too large.")
    return amount
