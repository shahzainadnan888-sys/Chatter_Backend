"""Server permission checker."""

from __future__ import annotations

from uuid import UUID

from app.servers.models.enums import ALL_PERMISSIONS, ServerPermission


def merge_permissions(role_permission_lists: list[list[str] | set[str]]) -> set[str]:
    merged: set[str] = set()
    for perms in role_permission_lists:
        merged |= set(perms)
    if ServerPermission.ADMINISTRATOR.value in merged:
        return set(ALL_PERMISSIONS)
    return merged


def has_permission(granted: set[str], permission: ServerPermission | str) -> bool:
    need = permission.value if isinstance(permission, ServerPermission) else permission
    if ServerPermission.ADMINISTRATOR.value in granted:
        return True
    return need in granted


def require_permission(granted: set[str], permission: ServerPermission | str) -> bool:
    return has_permission(granted, permission)


def is_owner(owner_id: UUID, user_id: UUID) -> bool:
    return owner_id == user_id
