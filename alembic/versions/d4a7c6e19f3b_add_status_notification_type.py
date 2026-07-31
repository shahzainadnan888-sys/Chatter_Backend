"""Add 'status' value to notification_type enum.

Revision ID: d4a7c6e19f3b
Revises: d9e6a13c4b52
Create Date: 2026-08-01 02:45:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d4a7c6e19f3b"
down_revision: Union[str, None] = "d9e6a13c4b52"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(sa.text("ALTER TYPE notification_type ADD VALUE IF NOT EXISTS 'status'"))


def downgrade() -> None:
    # Postgres does not support removing a single enum value; rebuilding the
    # type would require rewriting the notifications table. No-op downgrade.
    pass
