import uuid

from sqlalchemy import CHAR, JSON, Float, TypeDecorator
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID

from app.core.config import settings

JSONBType = JSON().with_variant(JSONB(), "postgresql")


class GUID(TypeDecorator):
    """UUID column portable between PostgreSQL and SQLite."""

    impl = CHAR
    cache_ok = True

    def load_dialect_impl(self, dialect):  # type: ignore[no-untyped-def]
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PGUUID(as_uuid=True))
        return dialect.type_descriptor(CHAR(36))

    def process_bind_param(self, value, dialect):  # type: ignore[no-untyped-def]
        if value is None:
            return None
        if dialect.name == "postgresql":
            return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
        return str(value)

    def process_result_value(self, value, dialect):  # type: ignore[no-untyped-def]
        if value is None:
            return None
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


def embedding_column_type():  # type: ignore[no-untyped-def]
    """Vector column on PostgreSQL, JSON fallback elsewhere (tests/SQLite)."""
    try:
        from pgvector.sqlalchemy import Vector
    except ImportError:  # pragma: no cover - pgvector optional at runtime
        return JSON()
    return JSON().with_variant(Vector(settings.embedding_dimensions), "postgresql")


FloatArray = JSON().with_variant(JSONB(), "postgresql")

__all__ = ["GUID", "JSONBType", "FloatArray", "Float", "embedding_column_type"]
