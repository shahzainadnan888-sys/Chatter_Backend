"""Alembic migration script template."""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = 'aebd58b8301d'
down_revision: str | None = '59152c7e4364'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
