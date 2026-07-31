"""Add WebRTC one-to-one call signaling fields and call_events.

Revision ID: b7c4e91a2f10
Revises: aebd58b8301d
Create Date: 2026-07-31 17:30:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "b7c4e91a2f10"
down_revision: Union[str, None] = "aebd58b8301d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _add_enum_value(enum_name: str, value: str) -> None:
    op.execute(sa.text(f"ALTER TYPE {enum_name} ADD VALUE IF NOT EXISTS '{value}'"))


def upgrade() -> None:
    # Extend enums (committed implicitly by PostgreSQL; keep early in upgrade).
    _add_enum_value("call_type", "voice")
    _add_enum_value("call_status", "accepted")
    _add_enum_value("call_status", "rejected")
    _add_enum_value("call_status", "cancelled")
    _add_enum_value("call_status", "failed")

    op.execute(
        sa.text(
            """
            DO $$ BEGIN
                CREATE TYPE call_event_type AS ENUM (
                    'created', 'ringing', 'accepted', 'rejected', 'cancelled',
                    'missed', 'ended', 'failed', 'sdp_offer', 'sdp_answer',
                    'ice_candidate', 'media_state', 'network_quality'
                );
            EXCEPTION WHEN duplicate_object THEN NULL;
            END $$;
            """
        )
    )

    op.add_column(
        "calls",
        sa.Column("caller_id", sa.UUID(), nullable=True),
    )
    op.add_column(
        "calls",
        sa.Column("receiver_id", sa.UUID(), nullable=True),
    )
    op.add_column(
        "calls",
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "calls",
        sa.Column("ended_by", sa.UUID(), nullable=True),
    )
    op.add_column(
        "calls",
        sa.Column("failure_reason", sa.Text(), nullable=True),
    )

    op.execute(sa.text("UPDATE calls SET caller_id = initiator_id WHERE caller_id IS NULL"))
    op.alter_column("calls", "caller_id", nullable=False)

    op.create_foreign_key(
        op.f("fk_calls_caller_id_users"),
        "calls",
        "users",
        ["caller_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        op.f("fk_calls_receiver_id_users"),
        "calls",
        "users",
        ["receiver_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        op.f("fk_calls_ended_by_users"),
        "calls",
        "users",
        ["ended_by"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_index("ix_calls_caller_id", "calls", ["caller_id"], unique=False)
    op.create_index("ix_calls_receiver_id", "calls", ["receiver_id"], unique=False)
    op.create_index("ix_calls_status", "calls", ["status"], unique=False)
    op.create_index("ix_calls_created_at", "calls", ["created_at"], unique=False)

    op.add_column(
        "call_participants",
        sa.Column(
            "is_screen_sharing",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )

    op.create_table(
        "call_events",
        sa.Column("call_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column(
            "event_type",
            postgresql.ENUM(
                "created",
                "ringing",
                "accepted",
                "rejected",
                "cancelled",
                "missed",
                "ended",
                "failed",
                "sdp_offer",
                "sdp_answer",
                "ice_candidate",
                "media_state",
                "network_quality",
                name="call_event_type",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["call_id"], ["calls.id"], name=op.f("fk_call_events_call_id_calls"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_call_events_user_id_users"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_call_events")),
    )
    op.create_index(op.f("ix_call_events_call_id"), "call_events", ["call_id"], unique=False)
    op.create_index(op.f("ix_call_events_user_id"), "call_events", ["user_id"], unique=False)
    op.create_index("ix_call_events_call_created", "call_events", ["call_id", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_call_events_call_created", table_name="call_events")
    op.drop_index(op.f("ix_call_events_user_id"), table_name="call_events")
    op.drop_index(op.f("ix_call_events_call_id"), table_name="call_events")
    op.drop_table("call_events")

    op.drop_column("call_participants", "is_screen_sharing")

    op.drop_index("ix_calls_created_at", table_name="calls")
    op.drop_index("ix_calls_status", table_name="calls")
    op.drop_index("ix_calls_receiver_id", table_name="calls")
    op.drop_index("ix_calls_caller_id", table_name="calls")

    op.drop_constraint(op.f("fk_calls_ended_by_users"), "calls", type_="foreignkey")
    op.drop_constraint(op.f("fk_calls_receiver_id_users"), "calls", type_="foreignkey")
    op.drop_constraint(op.f("fk_calls_caller_id_users"), "calls", type_="foreignkey")

    op.drop_column("calls", "failure_reason")
    op.drop_column("calls", "ended_by")
    op.drop_column("calls", "answered_at")
    op.drop_column("calls", "receiver_id")
    op.drop_column("calls", "caller_id")

    op.execute(sa.text("DROP TYPE IF EXISTS call_event_type"))
