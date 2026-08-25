from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import DeclarativeBase

from app.db.mixins import IDMixin, TimestampMixin, new_uuid, utc_now


class ConventionBase(DeclarativeBase):
    pass


class ExampleRecord(IDMixin, TimestampMixin, ConventionBase):
    __tablename__ = "example_records"


def test_new_uuid_returns_unique_uuid_values() -> None:
    first_id = new_uuid()
    second_id = new_uuid()

    assert isinstance(first_id, UUID)
    assert isinstance(second_id, UUID)
    assert first_id != second_id


def test_id_column_uses_postgresql_uuid_primary_key() -> None:
    id_column = ExampleRecord.__table__.c.id

    assert id_column.primary_key is True
    assert id_column.type.as_uuid is True
    assert id_column.default is not None


def test_timestamp_defaults_are_timezone_aware_utc() -> None:
    timestamp = utc_now()

    assert isinstance(timestamp, datetime)
    assert timestamp.tzinfo is UTC
    assert timestamp.utcoffset() is not None


def test_timestamp_columns_are_timezone_aware() -> None:
    created_at = ExampleRecord.__table__.c.created_at
    updated_at = ExampleRecord.__table__.c.updated_at

    assert created_at.type.timezone is True
    assert updated_at.type.timezone is True
    assert created_at.nullable is False
    assert updated_at.nullable is False
    assert created_at.default is not None
    assert updated_at.default is not None
    assert updated_at.onupdate is not None
