"""Add Status (Stories) tables.

Revision ID: c8d5f02b3a21
Revises: b7c4e91a2f10
Create Date: 2026-07-31 18:40:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c8d5f02b3a21"
down_revision: Union[str, None] = "b7c4e91a2f10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    status_media_type = postgresql.ENUM(
        "text", "image", "video", "voice", name="status_media_type", create_type=False
    )
    status_visibility = postgresql.ENUM(
        "friends", "friends_and_groups", name="status_visibility", create_type=False
    )
    op.execute(
        sa.text(
            """
            DO $$ BEGIN
                CREATE TYPE status_media_type AS ENUM ('text', 'image', 'video', 'voice');
            EXCEPTION WHEN duplicate_object THEN NULL;
            END $$;
            """
        )
    )
    op.execute(
        sa.text(
            """
            DO $$ BEGIN
                CREATE TYPE status_visibility AS ENUM ('friends', 'friends_and_groups');
            EXCEPTION WHEN duplicate_object THEN NULL;
            END $$;
            """
        )
    )

    op.create_table(
        "statuses",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("caption", sa.String(length=500), nullable=True),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("emoji", sa.String(length=32), nullable=True),
        sa.Column("background_color", sa.String(length=32), nullable=True),
        sa.Column("media_type", status_media_type, nullable=False),
        sa.Column("media_url", sa.String(length=1024), nullable=True),
        sa.Column("thumbnail_url", sa.String(length=1024), nullable=True),
        sa.Column("media_id", sa.UUID(), nullable=True),
        sa.Column("visibility", status_visibility, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["media_id"],
            ["media_files.id"],
            name=op.f("fk_statuses_media_id_media_files"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_statuses_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_statuses")),
    )
    op.create_index(op.f("ix_statuses_user_id"), "statuses", ["user_id"], unique=False)
    op.create_index("ix_statuses_expires_at", "statuses", ["expires_at"], unique=False)
    op.create_index(
        "ix_statuses_user_expires", "statuses", ["user_id", "expires_at"], unique=False
    )

    op.create_table(
        "status_media",
        sa.Column("status_id", sa.UUID(), nullable=False),
        sa.Column("media_type", status_media_type, nullable=False),
        sa.Column("url", sa.String(length=1024), nullable=False),
        sa.Column("thumbnail_url", sa.String(length=1024), nullable=True),
        sa.Column("media_file_id", sa.UUID(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["media_file_id"],
            ["media_files.id"],
            name=op.f("fk_status_media_media_file_id_media_files"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["status_id"],
            ["statuses.id"],
            name=op.f("fk_status_media_status_id_statuses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_status_media")),
    )
    op.create_index(op.f("ix_status_media_status_id"), "status_media", ["status_id"], unique=False)

    op.create_table(
        "status_viewers",
        sa.Column("status_id", sa.UUID(), nullable=False),
        sa.Column("viewer_id", sa.UUID(), nullable=False),
        sa.Column("viewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["status_id"],
            ["statuses.id"],
            name=op.f("fk_status_viewers_status_id_statuses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["viewer_id"],
            ["users.id"],
            name=op.f("fk_status_viewers_viewer_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_status_viewers")),
        sa.UniqueConstraint(
            "status_id", "viewer_id", name="uq_status_viewers_status_viewer"
        ),
    )
    op.create_index(
        op.f("ix_status_viewers_status_id"), "status_viewers", ["status_id"], unique=False
    )
    op.create_index(
        op.f("ix_status_viewers_viewer_id"), "status_viewers", ["viewer_id"], unique=False
    )
    op.create_index(
        "ix_status_viewers_status_viewed",
        "status_viewers",
        ["status_id", "viewed_at"],
        unique=False,
    )

    op.create_table(
        "status_reactions",
        sa.Column("status_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("emoji", sa.String(length=32), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["status_id"],
            ["statuses.id"],
            name=op.f("fk_status_reactions_status_id_statuses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_status_reactions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_status_reactions")),
        sa.UniqueConstraint(
            "status_id", "user_id", name="uq_status_reactions_status_user"
        ),
    )
    op.create_index(
        op.f("ix_status_reactions_status_id"), "status_reactions", ["status_id"], unique=False
    )
    op.create_index(
        op.f("ix_status_reactions_user_id"), "status_reactions", ["user_id"], unique=False
    )

    op.create_table(
        "status_replies",
        sa.Column("status_id", sa.UUID(), nullable=False),
        sa.Column("sender_id", sa.UUID(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["sender_id"],
            ["users.id"],
            name=op.f("fk_status_replies_sender_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["status_id"],
            ["statuses.id"],
            name=op.f("fk_status_replies_status_id_statuses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_status_replies")),
    )
    op.create_index(
        op.f("ix_status_replies_status_id"), "status_replies", ["status_id"], unique=False
    )
    op.create_index(
        op.f("ix_status_replies_sender_id"), "status_replies", ["sender_id"], unique=False
    )
    op.create_index(
        "ix_status_replies_status_created",
        "status_replies",
        ["status_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "status_mutes",
        sa.Column("viewer_id", sa.UUID(), nullable=False),
        sa.Column("author_id", sa.UUID(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["users.id"],
            name=op.f("fk_status_mutes_author_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["viewer_id"],
            ["users.id"],
            name=op.f("fk_status_mutes_viewer_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_status_mutes")),
        sa.UniqueConstraint(
            "viewer_id", "author_id", name="uq_status_mutes_viewer_author"
        ),
    )
    op.create_index(
        op.f("ix_status_mutes_viewer_id"), "status_mutes", ["viewer_id"], unique=False
    )
    op.create_index(
        op.f("ix_status_mutes_author_id"), "status_mutes", ["author_id"], unique=False
    )


def downgrade() -> None:
    op.drop_table("status_mutes")
    op.drop_table("status_replies")
    op.drop_table("status_reactions")
    op.drop_table("status_viewers")
    op.drop_table("status_media")
    op.drop_table("statuses")
    op.execute(sa.text("DROP TYPE IF EXISTS status_visibility"))
    op.execute(sa.text("DROP TYPE IF EXISTS status_media_type"))
