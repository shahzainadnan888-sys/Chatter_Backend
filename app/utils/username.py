"""Username validation and reserved names."""

import re

from app.core.exceptions import ValidationError

USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9._]{3,30}$")

RESERVED_USERNAMES: frozenset[str] = frozenset(
    {
        "admin",
        "administrator",
        "root",
        "system",
        "support",
        "help",
        "chatter",
        "official",
        "mod",
        "moderator",
        "staff",
        "api",
        "www",
        "null",
        "undefined",
        "me",
        "you",
        "everyone",
        "here",
        "channel",
        "group",
        "bot",
        "security",
        "abuse",
        "noreply",
        "no-reply",
        "info",
        "contact",
        "billing",
        "status",
        "about",
        "terms",
        "privacy",
        "login",
        "signup",
        "register",
        "settings",
        "profile",
        "account",
        "user",
        "users",
        "search",
        "messages",
        "chats",
        "calls",
        "media",
        "notifications",
    }
)


def normalize_username(username: str) -> str:
    return username.lstrip("@").strip().lower()


def validate_username(username: str) -> str:
    normalized = normalize_username(username)
    if not USERNAME_PATTERN.match(normalized):
        raise ValidationError(
            "Username must be 3–30 characters and contain only letters, numbers, underscores, and periods"
        )
    if normalized in RESERVED_USERNAMES:
        raise ValidationError("This username is reserved")
    if normalized.startswith(".") or normalized.endswith("."):
        raise ValidationError("Username cannot start or end with a period")
    if ".." in normalized:
        raise ValidationError("Username cannot contain consecutive periods")
    return normalized


def is_username_format_valid(username: str) -> bool:
    try:
        validate_username(username)
        return True
    except ValidationError:
        return False
