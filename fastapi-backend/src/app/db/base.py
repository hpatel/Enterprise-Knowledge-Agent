"""Re-export the declarative base for Alembic autogeneration.

Importing the models registers their tables on ``Base.metadata``.
"""

from app.db.session import Base
from app.models import (  # noqa: F401
    AuditEvent,
    ConnectorConfig,
    Document,
    DocumentChunk,
    IngestionJob,
    Tenant,
    User,
)

__all__ = ["Base"]
