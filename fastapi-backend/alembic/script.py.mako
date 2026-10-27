"""Alembic migration script template."""

import re
from typing import Literal

from alembic import context
from sqlalchemy.engine import Connection

revision: str
down_revision: str | None
branch_labels: str | None
depends_on: str | None


def upgrade() -> None:
    """Apply the migration."""
    pass


def downgrade() -> None:
    """Revert the migration."""
    pass


def _get_current_revision() -> str | None:
    """Return the current revision from the migration context."""
    return context.get_current_revision()


def _normalize_revision(rev: str) -> str:
    """Normalize a revision identifier."""
    return re.sub(r"[^a-zA-Z0-9]", "", rev)


def _upgrade_to_revision(rev: str) -> None:
    """Upgrade to a specific revision."""
    pass


def _downgrade_to_revision(rev: str) -> None:
    """Downgrade to a specific revision."""
    pass


def _run_migrations(connection: Connection, direction: Literal["up", "down"]) -> None:
    """Run migrations in the given direction."""
    pass