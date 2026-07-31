"""Add Discord-style Servers tables.

Revision ID: d9e6a13c4b52
Revises: c8d5f02b3a21
Create Date: 2026-08-01 02:30:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d9e6a13c4b52"
down_revision: Union[str, None] = "c8d5f02b3a21"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _create_enum(name: str, *values: str) -> None:
    vals = ", ".join(f"'{v}'" for v in values)
    op.execute(
        sa.text(
            f"""
            DO $$ BEGIN
                CREATE TYPE {name} AS ENUM ({vals});
            EXCEPTION WHEN duplicate_object THEN NULL;
            END $$;
            """
        )
    )


def upgrade() -> None:
    _create_enum("server_verification_level", "none", "low", "medium", "high")
    _create_enum("server_default_notification_level", "all", "mentions", "nothing")
    _create_enum(
        "server_channel_type",
        "text",
        "voice",
        "video",
        "announcement",
        "stage",
        "read_only",
    )
    _create_enum(
        "server_member_status", "active", "muted", "timeout", "banned", "left"
    )
    _create_enum("server_invite_type", "permanent", "expiring", "limited_use")

    verification = postgresql.ENUM(
        "none",
        "low",
        "medium",
        "high",
        name="server_verification_level",
        create_type=False,
    )
    notifications = postgresql.ENUM(
        "all",
        "mentions",
        "nothing",
        name="server_default_notification_level",
        create_type=False,
    )
    channel_type = postgresql.ENUM(
        "text",
        "voice",
        "video",
        "announcement",
        "stage",
        "read_only",
        name="server_channel_type",
        create_type=False,
    )
    member_status = postgresql.ENUM(
        "active",
        "muted",
        "timeout",
        "banned",
        "left",
        name="server_member_status",
        create_type=False,
    )
    invite_type = postgresql.ENUM(
        "permanent",
        "expiring",
        "limited_use",
        name="server_invite_type",
        create_type=False,
    )

    op.create_table(
        "servers",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("icon_url", sa.String(length=1024), nullable=True),
        sa.Column("banner_url", sa.String(length=1024), nullable=True),
        sa.Column("owner_id", sa.UUID(), nullable=False),
        sa.Column("invite_code", sa.String(length=32), nullable=False),
        sa.Column("verification_level", verification, nullable=False),
        sa.Column("default_notifications", notifications, nullable=False),
        sa.Column("is_public", sa.Boolean(), nullable=False),
        sa.Column("member_count", sa.Integer(), nullable=False),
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
            ["owner_id"],
            ["users.id"],
            name=op.f("fk_servers_owner_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_servers")),
        sa.UniqueConstraint("invite_code", name=op.f("uq_servers_invite_code")),
    )
    op.create_index(op.f("ix_servers_owner_id"), "servers", ["owner_id"], unique=False)
    op.create_index(op.f("ix_servers_invite_code"), "servers", ["invite_code"], unique=False)

    op.create_table(
        "server_categories",
        sa.Column("server_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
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
            ["server_id"],
            ["servers.id"],
            name=op.f("fk_server_categories_server_id_servers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_server_categories")),
    )
    op.create_index(
        op.f("ix_server_categories_server_id"),
        "server_categories",
        ["server_id"],
        unique=False,
    )
    op.create_index(
        "ix_server_categories_server_position",
        "server_categories",
        ["server_id", "position"],
        unique=False,
    )

    op.create_table(
        "server_roles",
        sa.Column("server_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("color", sa.String(length=16), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("permissions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False),
        sa.Column("is_mentionable", sa.Boolean(), nullable=False),
        sa.Column("hoist", sa.Boolean(), nullable=False),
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
            ["server_id"],
            ["servers.id"],
            name=op.f("fk_server_roles_server_id_servers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_server_roles")),
    )
    op.create_index(
        op.f("ix_server_roles_server_id"), "server_roles", ["server_id"], unique=False
    )
    op.create_index(
        "ix_server_roles_server_position",
        "server_roles",
        ["server_id", "position"],
        unique=False,
    )

    op.create_table(
        "server_channels",
        sa.Column("server_id", sa.UUID(), nullable=False),
        sa.Column("category_id", sa.UUID(), nullable=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("topic", sa.String(length=1024), nullable=True),
        sa.Column("type", channel_type, nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("is_nsfw", sa.Boolean(), nullable=False),
        sa.Column("slowmode_seconds", sa.Integer(), nullable=False),
        sa.Column("bitrate", sa.Integer(), nullable=True),
        sa.Column("user_limit", sa.Integer(), nullable=True),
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
            ["category_id"],
            ["server_categories.id"],
            name=op.f("fk_server_channels_category_id_server_categories"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["server_id"],
            ["servers.id"],
            name=op.f("fk_server_channels_server_id_servers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_server_channels")),
        sa.UniqueConstraint(
            "server_id", "name", name="uq_server_channels_server_name"
        ),
    )
    op.create_index(
        op.f("ix_server_channels_server_id"),
        "server_channels",
        ["server_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_server_channels_category_id"),
        "server_channels",
        ["category_id"],
        unique=False,
    )
    op.create_index(
        "ix_server_channels_server_position",
        "server_channels",
        ["server_id", "position"],
        unique=False,
    )

    op.create_table(
        "server_members",
        sa.Column("server_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("nickname", sa.String(length=100), nullable=True),
        sa.Column("status", member_status, nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("muted_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("timeout_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("role_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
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
            ["server_id"],
            ["servers.id"],
            name=op.f("fk_server_members_server_id_servers"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_server_members_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_server_members")),
        sa.UniqueConstraint(
            "server_id", "user_id", name="uq_server_members_server_user"
        ),
    )
    op.create_index(
        op.f("ix_server_members_server_id"),
        "server_members",
        ["server_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_server_members_user_id"), "server_members", ["user_id"], unique=False
    )
    op.create_index(
        "ix_server_members_server_status",
        "server_members",
        ["server_id", "status"],
        unique=False,
    )

    op.create_table(
        "server_bans",
        sa.Column("server_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("banned_by", sa.UUID(), nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=True),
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
            ["banned_by"],
            ["users.id"],
            name=op.f("fk_server_bans_banned_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["server_id"],
            ["servers.id"],
            name=op.f("fk_server_bans_server_id_servers"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_server_bans_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_server_bans")),
        sa.UniqueConstraint("server_id", "user_id", name="uq_server_bans_server_user"),
    )
    op.create_index(
        op.f("ix_server_bans_server_id"), "server_bans", ["server_id"], unique=False
    )
    op.create_index(
        op.f("ix_server_bans_user_id"), "server_bans", ["user_id"], unique=False
    )

    op.create_table(
        "server_emojis",
        sa.Column("server_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("image_url", sa.String(length=1024), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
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
            ["created_by"],
            ["users.id"],
            name=op.f("fk_server_emojis_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["server_id"],
            ["servers.id"],
            name=op.f("fk_server_emojis_server_id_servers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_server_emojis")),
        sa.UniqueConstraint("server_id", "name", name="uq_server_emojis_server_name"),
    )
    op.create_index(
        op.f("ix_server_emojis_server_id"), "server_emojis", ["server_id"], unique=False
    )

    op.create_table(
        "server_invites",
        sa.Column("server_id", sa.UUID(), nullable=False),
        sa.Column("creator_id", sa.UUID(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("invite_type", invite_type, nullable=False),
        sa.Column("max_uses", sa.Integer(), nullable=True),
        sa.Column("uses", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("channel_id", sa.UUID(), nullable=True),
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
            ["channel_id"],
            ["server_channels.id"],
            name=op.f("fk_server_invites_channel_id_server_channels"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["creator_id"],
            ["users.id"],
            name=op.f("fk_server_invites_creator_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["server_id"],
            ["servers.id"],
            name=op.f("fk_server_invites_server_id_servers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_server_invites")),
        sa.UniqueConstraint("code", name=op.f("uq_server_invites_code")),
    )
    op.create_index(
        op.f("ix_server_invites_server_id"),
        "server_invites",
        ["server_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_server_invites_creator_id"),
        "server_invites",
        ["creator_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_server_invites_code"), "server_invites", ["code"], unique=False
    )

    op.create_table(
        "server_messages",
        sa.Column("channel_id", sa.UUID(), nullable=False),
        sa.Column("author_id", sa.UUID(), nullable=False),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("media_id", sa.UUID(), nullable=True),
        sa.Column("reply_to_id", sa.UUID(), nullable=True),
        sa.Column("is_edited", sa.Boolean(), nullable=False),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=False),
        sa.Column("is_pinned", sa.Boolean(), nullable=False),
        sa.Column("mentions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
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
            name=op.f("fk_server_messages_author_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["channel_id"],
            ["server_channels.id"],
            name=op.f("fk_server_messages_channel_id_server_channels"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["media_id"],
            ["media_files.id"],
            name=op.f("fk_server_messages_media_id_media_files"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["reply_to_id"],
            ["server_messages.id"],
            name=op.f("fk_server_messages_reply_to_id_server_messages"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_server_messages")),
    )
    op.create_index(
        op.f("ix_server_messages_channel_id"),
        "server_messages",
        ["channel_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_server_messages_author_id"),
        "server_messages",
        ["author_id"],
        unique=False,
    )
    op.create_index(
        "ix_server_messages_channel_created",
        "server_messages",
        ["channel_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "server_message_reactions",
        sa.Column("message_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("emoji", sa.String(length=64), nullable=False),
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
            ["message_id"],
            ["server_messages.id"],
            name=op.f("fk_server_message_reactions_message_id_server_messages"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_server_message_reactions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_server_message_reactions")),
        sa.UniqueConstraint(
            "message_id",
            "user_id",
            "emoji",
            name="uq_server_message_reactions_unique",
        ),
    )
    op.create_index(
        op.f("ix_server_message_reactions_message_id"),
        "server_message_reactions",
        ["message_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_server_message_reactions_user_id"),
        "server_message_reactions",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "server_channel_read_states",
        sa.Column("channel_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("last_read_message_id", sa.UUID(), nullable=True),
        sa.Column("last_read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("unread_count", sa.Integer(), nullable=False),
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
            ["channel_id"],
            ["server_channels.id"],
            name=op.f("fk_server_channel_read_states_channel_id_server_channels"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_server_channel_read_states_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_server_channel_read_states")),
        sa.UniqueConstraint(
            "channel_id",
            "user_id",
            name="uq_server_channel_read_states_channel_user",
        ),
    )
    op.create_index(
        op.f("ix_server_channel_read_states_channel_id"),
        "server_channel_read_states",
        ["channel_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_server_channel_read_states_user_id"),
        "server_channel_read_states",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("server_channel_read_states")
    op.drop_table("server_message_reactions")
    op.drop_table("server_messages")
    op.drop_table("server_invites")
    op.drop_table("server_emojis")
    op.drop_table("server_bans")
    op.drop_table("server_members")
    op.drop_table("server_channels")
    op.drop_table("server_roles")
    op.drop_table("server_categories")
    op.drop_table("servers")
    op.execute("DROP TYPE IF EXISTS server_invite_type")
    op.execute("DROP TYPE IF EXISTS server_member_status")
    op.execute("DROP TYPE IF EXISTS server_channel_type")
    op.execute("DROP TYPE IF EXISTS server_default_notification_level")
    op.execute("DROP TYPE IF EXISTS server_verification_level")
