from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM entities in the AI & Notifications service."""


# Native JSONB on PostgreSQL; falls back to JSON on SQLite for unit tests.
JSONType = JSON().with_variant(JSONB(), "postgresql")
