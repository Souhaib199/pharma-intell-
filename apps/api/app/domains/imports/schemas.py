from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.domains.imports.models import ImportKind, ImportStatus


class ImportErrorRead(BaseModel):
    #: The line in the file, counting the header as line 1.
    row_number: int
    #: The column, or empty when the problem is with the row as a whole.
    field: str | None
    message: str


class ImportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: ImportKind
    status: ImportStatus
    filename: str
    file_sha256: str
    row_count: int
    error_count: int
    file_errors: list[str]
    created_by: UUID
    created_at: datetime
    committed_by: UUID | None
    committed_at: datetime | None
    discarded_at: datetime | None


class ImportReportRead(ImportRead):
    errors: list[ImportErrorRead]


class ImportTemplateRead(BaseModel):
    kind: ImportKind
    required_columns: list[str]
    optional_columns: list[str]


class OpeningReceivableRead(BaseModel):
    id: UUID
    pharmacy_id: UUID
    pharmacy_code: str
    pharmacy_name: str
    document_number: str
    document_date: date | None
    due_date: date
    amount: Decimal
    currency_code: str
    #: As the rest of receivables reports it: not_due, due or overdue.
    state: str
    days_overdue: int
    #: current, 1_30, 31_60, 61_90 or 90_plus.
    aging_bucket: str
    import_id: UUID
