"""Parse Discord-style mentions from message content."""

from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from app.servers.models import ServerMember, ServerRole

USER_MENTION_RE = re.compile(r"@([A-Za-z0-9_]{2,32})")
EVERYONE_RE = re.compile(r"@everyone\b", re.IGNORECASE)
HERE_RE = re.compile(r"@here\b", re.IGNORECASE)
ROLE_MENTION_RE = re.compile(r"@role:([0-9a-fA-F-]{36})")


def parse_mentions(
    content: str | None,
    *,
    members: list[ServerMember],
    roles: list[ServerRole],
) -> dict[str, Any]:
    if not content:
        return {"users": [], "roles": [], "everyone": False, "here": False}

    username_map = {
        (m.user.username.lower() if m.user else ""): m.user_id for m in members if m.user
    }
    role_name_map = {r.name.lower(): r.id for r in roles if r.is_mentionable}
    role_id_map = {str(r.id): r.id for r in roles if r.is_mentionable}

    user_ids: set[str] = set()
    for match in USER_MENTION_RE.finditer(content):
        name = match.group(1).lower()
        if name in {"everyone", "here"}:
            continue
        uid = username_map.get(name)
        if uid:
            user_ids.add(str(uid))

    role_ids: set[str] = set()
    for match in ROLE_MENTION_RE.finditer(content):
        rid = role_id_map.get(match.group(1).lower())
        if rid:
            role_ids.add(str(rid))
    for role_name, role_id in role_name_map.items():
        if re.search(rf"@{re.escape(role_name)}\b", content, re.IGNORECASE):
            role_ids.add(str(role_id))

    return {
        "users": sorted(user_ids),
        "roles": sorted(role_ids),
        "everyone": bool(EVERYONE_RE.search(content)),
        "here": bool(HERE_RE.search(content)),
    }


def mentioned_user_ids(
    mentions: dict[str, Any],
    *,
    members: list[ServerMember],
    role_member_ids: set[UUID] | None = None,
) -> set[UUID]:
    targets: set[UUID] = set()
    for raw in mentions.get("users") or []:
        try:
            targets.add(UUID(str(raw)))
        except ValueError:
            continue
    if mentions.get("everyone") or mentions.get("here"):
        targets |= {m.user_id for m in members}
    if role_member_ids:
        targets |= role_member_ids
    role_ids = {str(r) for r in (mentions.get("roles") or [])}
    if role_ids:
        for member in members:
            member_roles = {str(r) for r in (member.role_ids or [])}
            if member_roles & role_ids:
                targets.add(member.user_id)
    return targets
