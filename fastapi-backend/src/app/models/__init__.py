"""Database ORM models.

Importing these modules registers the model classes on ``Base.metadata`` so
Alembic autogenerate can detect them.
"""

from app.models.audit_event import AuditEvent
from app.models.document import ConnectorConfig, Document, DocumentChunk, IngestionJob
from app.models.tenant import Tenant
from app.models.user import User

__all__ = [
    "AuditEvent",
    "ConnectorConfig",
    "Document",
    "DocumentChunk",
    "IngestionJob",
    "Tenant",
    "User",
]
